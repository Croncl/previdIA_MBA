"""Reconstrução do índice EM PARTES, retomável, com o índice sempre utilizável.

Por que: o acervo correicional tem ~140 mil trechos; recalcular todos os embeddings leva horas (bge-m3 na CPU/GPU
local). Aqui cada execução trabalha por um tempo limitado e:
  1. gera os trechos novos de todos os documentos (rápido, sem modelo);
  2. reaproveita vetores já calculados (índice atual + lotes salvos de execuções anteriores) para texto idêntico;
  3. calcula os que faltam em LOTES, gravando cada lote em disco na hora (interromper perde no máximo um lote);
  4. ao fim do tempo, monta o índice: documento com todos os trechos novos calculados entra com a divisão nova;
     documento pendente continua com os trechos e vetores ANTIGOS. O índice está sempre completo;
  5. grava numa pasta temporária e troca de lugar no fim (o app nunca lê índice pela metade).
Ordem: normativos (quase tudo do cache) -> entendimentos (nota técnica, parecer, formulação) -> manuais e estudos.

Uso: python scripts/construir_indice.py --em-partes --minutos 60     (repita até "faltam 0")
"""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

import numpy as np

from . import chunking, corpus, ontologia, vigencia
from .config import CFG
from .embeddings import criar_codificador
from .indice import Buscador

LOTE = 256
PRIORIDADE = {"Lei": 0, "Lei Complementar": 0, "Decreto": 0, "Decreto-Lei": 0, "Constituição": 0,
              "Emenda Constitucional": 0, "Medida Provisória": 0, "Instrução Normativa": 1, "Portaria Normativa": 1,
              "Portaria": 1, "Portaria Conjunta": 1, "Resolução": 1, "Orientação Normativa": 1,
              "Nota Técnica": 2, "Parecer": 2, "Formulação": 2, "Despacho": 2, "Ofício-Circular": 2,
              "Memorando-Circular": 2, "Súmula": 2, "Enunciado": 2, "Decisão Judicial": 3, "Acórdão": 3,
              "Perguntas e Respostas": 3, "Guia": 4, "Estudo Técnico": 4, "Ementário": 4, "Cartilha": 4,
              "Manual": 5}


def _chave(cod_nome: str, texto: str) -> str:
    return hashlib.sha1(f"{cod_nome}\n{texto}".encode("utf-8")).hexdigest()


class CacheLotes:
    """Vetores calculados, gravados por lote: <pasta>/lote_NNNNN.npy + .jsonl (chaves sha1 do texto)."""

    def __init__(self, pasta: Path, cod_nome: str):
        self.pasta, self.cod_nome = pasta, cod_nome
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.mapa: dict[str, tuple[int, int]] = {}
        self.lotes: list[np.ndarray] = []
        for jl in sorted(self.pasta.glob("lote_*.jsonl")):
            npy = jl.with_suffix(".npy")
            if not npy.exists():
                continue  # lote interrompido no meio da gravação: descartado
            chaves = [ln.strip() for ln in jl.read_text(encoding="utf-8").splitlines() if ln.strip()]
            vet = np.load(npy)
            if len(chaves) != len(vet):
                continue
            k = len(self.lotes)
            self.lotes.append(vet)
            for i, c in enumerate(chaves):
                self.mapa[c] = (k, i)

    def get(self, texto: str):
        p = self.mapa.get(_chave(self.cod_nome, texto))
        return None if p is None else self.lotes[p[0]][p[1]]

    def adicionar(self, textos: list[str], vetores: np.ndarray) -> None:
        n = len(self.lotes)
        base = self.pasta / f"lote_{n:05d}"
        chaves = [_chave(self.cod_nome, t) for t in textos]
        np.save(base.with_suffix(".npy"), vetores)            # vetores primeiro: as chaves só valem com eles
        base.with_suffix(".jsonl").write_text("\n".join(chaves) + "\n", encoding="utf-8")
        self.lotes.append(vetores)
        for i, c in enumerate(chaves):
            self.mapa[c] = (n, i)


def _indice_atual(pasta: Path, cod_nome: str):
    """(chunks antigos por documento_id, matriz, {texto: linha}) do índice em uso, ou vazios."""
    try:
        meta = json.loads((pasta / "indice_meta.json").read_text(encoding="utf-8"))
        if meta.get("codificador") != cod_nome:
            return {}, None, {}
        matriz = np.load(pasta / "vetores.npy", mmap_mode="r")
        por_doc, por_texto = {}, {}
        with open(pasta / "chunks_indexados.jsonl", encoding="utf-8") as f:
            for i, ln in enumerate(f):
                if not ln.strip():
                    continue
                d = json.loads(ln)
                por_doc.setdefault(d["documento_id"], []).append((i, d))
                por_texto.setdefault(d["texto_indexado"], i)
        return por_doc, matriz, por_texto
    except (OSError, ValueError, KeyError):
        return {}, None, {}


def construir_em_partes(minutos: float | None = 60, max_novos: int | None = None, emb: str | None = None,
                        pasta_indice: Path | None = None, log=print) -> dict:
    pasta = pasta_indice or CFG.dir_indice
    docs = corpus.carregar_documentos()
    try:
        fontes = corpus.carregar_fontes()
    except FileNotFoundError:
        fontes = []
    vigencia.aplicar_metadados(docs, fontes)
    cod = criar_codificador(emb or CFG.emb_modelo)
    if hasattr(cod, "ajustar"):
        raise ValueError("em partes exige codificador fixo (bge-m3/e5); LSA: use a construção normal")
    novos = chunking.gerar_chunks(docs, "artigo")
    por_doc_novo: dict[str, list] = {}
    for c in novos:
        por_doc_novo.setdefault(c.documento_id, []).append(c)
    antigo_doc, antiga, antigo_texto = _indice_atual(pasta, cod.nome)
    cache = CacheLotes(pasta.parent / f"{pasta.name}_cache_emb", cod.nome)
    log(f"{len(novos)} trechos novos em {len(por_doc_novo)} documentos · índice atual: "
        f"{sum(len(v) for v in antigo_doc.values())} trechos · lotes em cache: {len(cache.mapa)} vetores")

    def vetor(texto):
        v = cache.get(texto)
        if v is None and texto in antigo_texto:
            v = antiga[antigo_texto[texto]]
        return v

    tipo_doc = {d["documento_id"]: d.get("tipo", "") for d in docs}
    faltam_doc = {did: [c for c in cs if vetor(c.texto_indexado) is None] for did, cs in por_doc_novo.items()}
    ordem = sorted(por_doc_novo, key=lambda did: (PRIORIDADE.get(tipo_doc.get(did, ""), 3), len(faltam_doc[did]), did))
    total_faltam = sum(len(v) for v in faltam_doc.values())
    log(f"a calcular: {total_faltam} trechos (o resto vem do cache)")

    t0, calculados = time.time(), 0
    limite_t = t0 + minutos * 60 if minutos else None
    fila: list[str] = []

    def esvaziar():
        nonlocal fila, calculados
        if fila:
            v = cod.passagens(fila)
            cache.adicionar(fila, np.asarray(v, dtype="float32"))
            calculados += len(fila)
            fila = []

    parou = False
    try:
        for did in ordem:
            pend = [c.texto_indexado for c in faltam_doc[did] if vetor(c.texto_indexado) is None]
            for t in dict.fromkeys(pend):
                if (limite_t and time.time() > limite_t) or (max_novos and calculados + len(fila) >= max_novos):
                    parou = True
                    break
                fila.append(t)
                if len(fila) >= LOTE:
                    esvaziar()
                    ritmo = calculados / max(1e-6, time.time() - t0)
                    log(f"  {calculados}/{total_faltam} calculados ({ritmo:.1f}/s)")
            if parou:
                break
        esvaziar()
    except KeyboardInterrupt:
        log("interrompido: os lotes já gravados ficam no cache; montando o índice com o que está pronto")

    # monta o índice: documento pronto -> trechos novos; pendente -> trechos antigos (se houver)
    final, vets, prontos, pendentes = [], [], 0, 0
    for did, cs in por_doc_novo.items():
        vs = [vetor(c.texto_indexado) for c in cs]
        if all(v is not None for v in vs):
            final += cs
            vets += vs
            prontos += 1
        elif did in antigo_doc:
            pendentes += 1
            for i, d in antigo_doc[did]:
                final.append(chunking.Chunk(**d))
                vets.append(antiga[i])
        else:
            pendentes += 1  # documento novo ainda sem vetor: entra na próxima parte
    matriz = np.vstack(vets).astype("float32") if vets else np.zeros((0, 1), dtype="float32")
    from .pipeline import configurar_buscador
    buscador = configurar_buscador(Buscador(final, cod, vetores=matriz, expansor=ontologia.Expansor()))
    tmp = pasta.parent / f"{pasta.name}.novo"
    if tmp.exists():
        shutil.rmtree(tmp)
    buscador.salvar(tmp)
    velho = pasta.parent / f"{pasta.name}.anterior"
    if velho.exists():
        shutil.rmtree(velho)
    if pasta.exists():
        pasta.rename(velho)
    tmp.rename(pasta)
    shutil.rmtree(velho, ignore_errors=True)
    grafo = ontologia.construir(novos, fontes)  # a ontologia não depende de embeddings: sempre com a divisão nova
    ontologia.salvar(grafo, CFG.arq_ontologia)
    chunking.salvar_chunks(final, CFG.arq_chunks)
    restantes = sum(1 for cs in por_doc_novo.values() for c in cs if vetor(c.texto_indexado) is None)
    ritmo = calculados / max(1e-6, time.time() - t0)
    r = {"calculados": calculados, "faltam": restantes, "docs_prontos": prontos, "docs_pendentes": pendentes,
         "trechos_no_indice": len(final), "minutos": round((time.time() - t0) / 60, 1),
         "estimativa_restante_h": round(restantes / ritmo / 3600, 1) if ritmo and restantes else 0}
    log(json.dumps(r, ensure_ascii=False))
    return r
