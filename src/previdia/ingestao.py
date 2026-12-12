"""Ingestão incremental com o sistema rodando: acrescenta, atualiza ou remove UMA norma sem reindexar o corpus.

  arquivo enviado / URL / navegador / DOU  ->  corpus.ingerir_fonte (extração, manifesto por hash)
  -> chunking só da norma -> embeddings só dos trechos novos (os da mesma norma saem)
  -> FAISS + BM25 remontados com os vetores já calculados (~1 s) -> ontologia refeita (~6 s)
  -> troca "a quente" no Buscador e no grafo em memória (os objetos são os mesmos: agente, RAG e Gradio veem
     a mudança na hora) -> grava índice, chunks, ontologia e a entrada no data/fontes.toml.

Custo típico: uma portaria de ~40 trechos leva ~10 s em CPU, contra ~9 min do construir_indice completo.
O servidor MCP (processo separado) recarrega sozinho quando o índice muda no disco (ver mcp_servidor.py).
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import chunking, corpus, ontologia, vigencia
from .config import CFG

RX_NORMA_ID = re.compile(r"^[A-Z][A-Z0-9]{1,9}(?:-[A-Z0-9]{1,12}){1,3}$")  # LEI-8213-1991, PCONJ-34-2025
_TRAVA = threading.Lock()  # uma ingestão por vez (as consultas continuam funcionando durante a preparação)


@dataclass
class Relatorio:
    norma_id: str
    acao: str                      # "incluida" | "atualizada" | "removida" | "previa"
    trechos: int = 0
    trechos_removidos: int = 0
    artigos: int = 0
    anexos: int = 0
    caracteres: int = 0
    total_trechos: int = 0
    segundos: float = 0.0
    avisos: list = field(default_factory=list)
    amostra: list = field(default_factory=list)  # primeiros trechos (rótulo + início), para conferência

    def markdown(self) -> str:
        if self.acao == "removida":
            linhas = [f"**{self.norma_id}**: removida do índice ({self.trechos_removidos} trecho(s))",
                      f"índice agora com {self.total_trechos} trechos · {self.segundos:.1f} s"]
        else:
            car = f"{self.caracteres:,}".replace(",", ".")
            linhas = [f"**{self.norma_id}**: {self.acao} · {self.trechos} trecho(s) "
                      f"({self.artigos} artigos, {self.anexos} anexos, {car} caracteres)"]
            if self.trechos_removidos:
                linhas.append(f"{self.trechos_removidos} trecho(s) da versão anterior substituídos")
            if self.acao != "previa":
                linhas.append(f"índice agora com {self.total_trechos} trechos · {self.segundos:.1f} s")
        linhas += [f"⚠️ {a}" for a in self.avisos]
        return "  \n".join(linhas)


def validar_id(norma_id: str) -> str:
    nid = (norma_id or "").strip().upper()
    if not RX_NORMA_ID.match(nid):
        raise ValueError(f"norma_id inválido: {norma_id!r} (use o padrão TIPO-NUMERO-ANO, ex.: PORT-1380-2021)")
    return nid


def preparar(fonte: corpus.Fonte, arquivo: Path | None = None, base: Path | None = None,
             baixar: bool = True) -> tuple[list[dict], list[str]]:
    """Coloca o original no lugar (cópia do arquivo enviado ou download) e extrai. Devolve (documentos, avisos)."""
    base = base or CFG.dir_normativos
    validar_id(fonte.norma_id)
    d_orig = base / fonte.norma_id / "originais"
    avisos = []
    if arquivo is not None:
        if Path(arquivo).suffix.lower() not in corpus.EXTENSOES:
            raise ValueError(f"formato não suportado: {Path(arquivo).suffix} (aceitos: {', '.join(corpus.EXTENSOES)})")
        if d_orig.exists():  # substitui o original anterior da norma
            shutil.rmtree(d_orig)
        d_orig.mkdir(parents=True)
        shutil.copy2(arquivo, d_orig / f"{fonte.norma_id}{Path(arquivo).suffix.lower()}")
    elif baixar and d_orig.exists() and (fonte.url or fonte.dou):
        shutil.rmtree(d_orig)  # força baixar a versão atual da URL
    registros = corpus.ingerir_fonte(fonte, baixar_se_faltar=baixar, base=base)
    if not registros:
        raise RuntimeError(f"{fonte.norma_id}: nenhum arquivo (download falhou ou não há original). "
                           f"Envie o arquivo ou salve em {d_orig}")
    docs = [d for d in corpus.carregar_documentos(base) if d["norma_id"] == fonte.norma_id]
    vigencia.aplicar_metadados(docs, [fonte])
    for d in docs:
        if d.get("alerta"):
            avisos.append(d["alerta"])
    return docs, avisos


def _relatorio(nid: str, acao: str, novos: list, removidos: int, total: int, t0: float, avisos) -> Relatorio:
    return Relatorio(nid, acao, len(novos), removidos, len({c.artigo for c in novos if c.artigo}),
                     sum(c.estrategia == "anexo" for c in novos), sum(len(c.texto) for c in novos), total,
                     round(time.time() - t0, 1), list(avisos),
                     [f"{c.rotulo()} — {c.texto[:160]}" for c in novos[:5]])


def previa(fonte: corpus.Fonte, arquivo: Path | None = None, base: Path | None = None) -> Relatorio:
    """Extrai e mostra os trechos, SEM tocar no índice (o original fica salvo para a ingestão)."""
    t0 = time.time()
    docs, avisos = preparar(fonte, arquivo, base)
    novos = chunking.gerar_chunks(docs)
    if not novos:
        avisos.append("nenhum trecho gerado: PDF escaneado (rode OCR) ou página sem texto")
    return _relatorio(fonte.norma_id, "previa", novos, 0, 0, t0, avisos)


def _trocar(buscador, grafo, chunks: list, vetores: np.ndarray) -> None:
    """Remonta FAISS/BM25 com vetores prontos e troca o estado do mesmo objeto de uma vez (dict.update roda sob o
    GIL: uma consulta concorrente vê o índice velho inteiro ou o novo inteiro). Idem para o grafo RDF."""
    from .indice import Buscador

    novo = Buscador(chunks, buscador.cod, vetores, buscador.expansor)
    novo.pesos_tipo, novo.max_por_norma, novo.max_por_artigo = \
        buscador.pesos_tipo, buscador.max_por_norma, buscador.max_por_artigo
    novo.peso_alteradora = buscador.peso_alteradora
    novo.reordenador = getattr(buscador, "reordenador", None)
    novo.t_embed = getattr(buscador, "t_embed", 0.0)
    buscador.__dict__.update(novo.__dict__)
    if grafo is not None:
        try:
            fontes = corpus.carregar_fontes()
        except FileNotFoundError:
            fontes = []
        g2 = ontologia.construir(chunks, fontes)
        grafo.remove((None, None, None))
        grafo += g2


def _salvar(buscador, grafo, pasta_indice: Path | None) -> None:
    buscador.salvar(pasta_indice or CFG.dir_indice)
    chunking.salvar_chunks(buscador.chunks, CFG.arq_chunks)
    if grafo is not None:
        ontologia.salvar(grafo, CFG.arq_ontologia)


def ingerir(buscador, fonte: corpus.Fonte, grafo=None, arquivo: Path | None = None, base: Path | None = None,
            salvar: bool = True, pasta_indice: Path | None = None, registrar_fonte: bool = True) -> Relatorio:
    """Inclui ou atualiza UMA norma no índice em uso. Os trechos antigos da mesma norma_id são substituídos."""
    t0 = time.time()
    docs, avisos = preparar(fonte, arquivo, base)
    novos = chunking.gerar_chunks(docs)
    if not novos:
        raise RuntimeError(f"{fonte.norma_id}: nenhum trecho gerado (PDF escaneado? rode OCR)")
    vet_novos = buscador.cod.passagens([c.texto_indexado for c in novos]).astype("float32")
    if buscador.cod.nome.startswith("lsa"):
        avisos.append("codificador LSA: termos novos ficam fora do vocabulário ajustado; reindexe depois "
                      "(scripts/construir_indice.py) para a busca densa aproveitá-los")
    with _TRAVA:
        manter = [i for i, c in enumerate(buscador.chunks) if c.norma_id != fonte.norma_id]
        removidos = len(buscador.chunks) - len(manter)
        chunks = [buscador.chunks[i] for i in manter] + novos
        vetores = np.vstack([buscador.vetores[manter], vet_novos]) if manter else vet_novos
        if registrar_fonte:
            registrar_no_toml(fonte)
        _trocar(buscador, grafo, chunks, vetores)
        if salvar:
            _salvar(buscador, grafo, pasta_indice)
    return _relatorio(fonte.norma_id, "atualizada" if removidos else "incluida", novos, removidos,
                      len(buscador.chunks), t0, avisos)


def remover(buscador, norma_id: str, grafo=None, salvar: bool = True, pasta_indice: Path | None = None) -> Relatorio:
    """Tira a norma do índice em uso (os arquivos em data/normativos e a entrada no fontes.toml ficam)."""
    t0 = time.time()
    nid = validar_id(norma_id)
    with _TRAVA:
        manter = [i for i, c in enumerate(buscador.chunks) if c.norma_id != nid]
        removidos = len(buscador.chunks) - len(manter)
        if not removidos:
            raise ValueError(f"{nid} não está no índice")
        if not manter:
            raise ValueError("não é possível remover a última norma do índice")
        _trocar(buscador, grafo, [buscador.chunks[i] for i in manter], buscador.vetores[manter])
        if salvar:
            _salvar(buscador, grafo, pasta_indice)
    return Relatorio(nid, "removida", 0, removidos, total_trechos=len(buscador.chunks),
                     segundos=round(time.time() - t0, 1),
                     avisos=["arquivos e entrada no fontes.toml mantidos: o próximo construir_indice a traz de volta"])


def normas_no_indice(buscador) -> list[dict]:
    cont: dict[str, dict] = {}
    for c in buscador.chunks:
        d = cont.setdefault(c.norma_id, {"norma_id": c.norma_id, "rotulo": c.rotulo().split(",")[0], "trechos": 0})
        d["trechos"] += 1
    return sorted(cont.values(), key=lambda d: d["norma_id"])


def recarregar(buscador, grafo=None, pasta_indice: Path | None = None) -> int:
    """Relê o índice do disco no mesmo objeto (após scripts/ingerir.py ou construir_indice em outro processo)."""
    from .indice import Buscador

    novo = Buscador.carregar(pasta_indice or CFG.dir_indice, buscador.cod, buscador.expansor)
    novo.pesos_tipo, novo.max_por_norma, novo.max_por_artigo = \
        buscador.pesos_tipo, buscador.max_por_norma, buscador.max_por_artigo
    novo.peso_alteradora = buscador.peso_alteradora
    novo.reordenador = getattr(buscador, "reordenador", None)
    buscador.__dict__.update(novo.__dict__)
    if grafo is not None and CFG.arq_ontologia.exists():
        g2 = ontologia.carregar(CFG.arq_ontologia)
        grafo.remove((None, None, None))
        grafo += g2
    return len(buscador.chunks)


# ---------------------------------------------------------------- fontes.toml
def _toml(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_toml(x)}" for k, x in v.items()) + " }"
    return json.dumps(str(v), ensure_ascii=False)  # string JSON é string TOML básica válida


def registrar_no_toml(fonte: corpus.Fonte, caminho: Path | None = None) -> bool:
    """Acrescenta a fonte ao fontes.toml se o norma_id ainda não estiver lá (não reescreve entradas existentes:
    edição manual continua mandando). Devolve True se acrescentou."""
    caminho = caminho or CFG.arq_fontes
    existentes = {f.norma_id for f in corpus.carregar_fontes(caminho)} if caminho.exists() else set()
    if fonte.norma_id in existentes:
        return False
    campos = ["norma_id", "tipo", "numero", "ano", "data", "titulo", "urn", "url", "navegador", "dou", "tema",
              "regulamenta", "disciplina", "obs", "vigente", "revogada_por", "vigencia_inicio", "vigencia_fim", "papel"]
    linhas = [f"\n[[norma]]  # incluída pela ingestão incremental em {time.strftime('%Y-%m-%d %H:%M')}"]
    for k in campos:
        v = getattr(fonte, k)
        if v in (None, "", [], {}) or (k == "navegador" and not v) or (k == "vigente" and v) or \
                (k == "papel" and v == "principal"):  # só grava o que difere do padrão
            continue
        linhas.append(f"{k} = {_toml(v)}")
    with open(caminho, "a", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    return True


def fonte_de_formulario(norma_id: str, tipo: str, numero: str, ano, titulo: str, data: str = "", url: str = "",
                        navegador: bool = False, dou_data: str = "", dou_paginas: str = "", dou_ancora: str = "",
                        tema: list | None = None, obs: str = "") -> corpus.Fonte:
    """Monta a Fonte a partir dos campos da interface (Gradio) ou da linha de comando."""
    nid = validar_id(norma_id)
    dou = None
    if dou_data.strip():
        pags = [int(p) for p in re.findall(r"\d+", dou_paginas)]
        if not pags or not dou_ancora.strip():
            raise ValueError("DOU: informe páginas (ex.: 17, 18) e a âncora (título do ato)")
        dou = {"data": dou_data.strip(), "paginas": pags, "ancora": dou_ancora.strip()}
    return corpus.Fonte(norma_id=nid, tipo=tipo.strip(), numero=str(numero).strip(), ano=int(ano),
                        titulo=titulo.strip(), url=url.strip(), data=data.strip(), tema=tema or [],
                        navegador=bool(navegador), dou=dou, obs=obs.strip())
