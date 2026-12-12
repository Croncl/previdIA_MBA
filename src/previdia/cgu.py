"""Base de Conhecimento da CGU (DSpace 7, API REST pública) -> acervo correicional.

https://basedeconhecimento.cgu.gov.br/server/api : comunidades -> coleções -> itens -> bundles -> bitstreams (PDF).
Licença dos itens: domínio público (metadado dc.rights.license).

Para cada item:
  * tipo canônico (Manual, Guia, Instrução Normativa, Portaria Normativa, Nota Técnica, Parecer, Formulação,
    Decisão Judicial...), número e ano lidos do título ("Instrução Normativa n. 2, de 30 de maio de 2017 [revogada]");
  * norma_id no mesmo padrão da ontologia (IN-2-2017), para casar com as notas "(Revogado pela IN nº ...)"; material
    sem número vira <SIGLA>-H<handle> (handle = id estável da Base);
  * vigente = false quando o título traz "[Revogada]" (camada histórica: fora da busca normal);
  * lei/decreto com link do Planalto: baixa o texto COMPILADO do Planalto (com as notas de alteração), não o PDF.
Saída: data_corr/fontes_cgu.toml (gerado; o fontes.toml curado prevalece) + PDFs em <norma_id>/originais/.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import CFG
from .corpus import sessao_http

BASE = "https://basedeconhecimento.cgu.gov.br/server/api"

# grupo -> [(nome, uuid da coleção, tema)]
COLECOES = {
    "manuais": [
        ("Manuais da CGU – Correição", "7aa67690-6b69-4a3f-b55d-b76686a0582f", "sistema_correicao"),
        ("Manuais de órgãos externos – Correição", "10e91bc2-a7e3-4b9c-9ddc-af95404dda21", "sistema_correicao"),
        ("Guias Rápidos – Correição", "f8fc4bad-6dfb-4cd8-89b3-f787aec438cb", "sistema_correicao"),
        ("Estudos Temáticos Correição", "88af407c-0ce8-4e5a-a6a5-a1b86906aebf", "disciplinar_servidor"),
    ],
    "normativos": [
        ("Leis e Medidas Provisórias - Correição", "0df232ed-97d9-48b5-bc15-26ac7525d1cc", "disciplinar_servidor"),
        ("Decretos - Correição", "e5979174-5b75-424a-9252-e9f3a378547e", "sistema_correicao"),
        ("Instruções e Orientações Normativas - Correição", "17ea0723-6378-41ea-840c-3a48925bad9e",
         "sistema_correicao"),
        ("Portarias Normativas - Correição", "3b4d9eb5-26dc-4a71-8ec8-fab603efa54c", "sistema_correicao"),
        ("Leis e Medidas Provisórias - Combate à Corrupção", "b785e30d-557d-4ec0-a491-63558d2b5ae6",
         "responsabilizacao_pj"),
        ("Decretos - Combate à Corrupção", "0087dbfb-db73-4b06-8971-3186b0bf8c94", "responsabilizacao_pj"),
        ("Instruções e Orientações Normativas - Combate à Corrupção", "f4a55ebd-9e47-451a-bdf8-3792624a4f36",
         "responsabilizacao_pj"),
        ("Portarias Normativas - Combate à Corrupção", "c6e0912b-9f37-406a-a33e-42fe2799d09b",
         "responsabilizacao_pj"),
    ],
    "entendimentos": [
        ("Entendimentos CGU", "0e5fd3db-d1df-460d-b98a-01ca97eac6ee", "disciplinar_servidor"),
        ("Entendimentos AGU", "91c00c79-a8a3-4b20-a906-7443b06bf277", "disciplinar_servidor"),
        ("Entendimentos DASP", "0772fd57-277c-4ecb-a2c9-11def72117e6", "disciplinar_servidor"),
    ],
    # 627 decisões (STF/STJ/TRF): volume grande para o índice; fora do padrão, ligue com --grupos ...,jurisprudencia
    "jurisprudencia": [
        ("Jurisprudências - Correição", "5efb188d-9ac9-446a-a120-e5affad0b9fd", "disciplinar_servidor"),
    ],
}
GRUPOS_PADRAO = ("manuais", "normativos", "entendimentos")

# dc.type da Base -> tipo canônico do sistema (ontologia.CANON). None = decidir pelo título.
TIPO_DC = {
    "Manual": "Manual", "Ementário": "Ementário", "Coletânea": "Coletânea", "Cartilha": "Manual",
    "Estudo Técnico": "Estudo Técnico", "Procedimento": "Manual", "Relatório": "Guia", "Guia Rápido": "Guia",
    "Memorando de Entendimento": "Guia", "Perguntas e Respostas (FAQ)": "Perguntas e Respostas",
    "Decreto": None, "Lei / Medida Provisória": None, "Código": None, "Instrução Normativa": None,
    "Portaria": None, "Portaria Normativa": "Portaria Normativa", "Resolução": "Resolução",
    "Nota Técnica": "Nota Técnica", "Nota Informativa": "Nota Técnica", "Nota de Instrução": "Nota Técnica",
    "Entendimento": "Nota Técnica", "Parecer": "Parecer", "Despacho": "Despacho",
    "Decisão Judicial": "Decisão Judicial", "Mandado de Segurança": "Decisão Judicial",
    "Jurisprudência Externa": "Decisão Judicial", "Acórdão": "Acórdão", "Súmula": "Súmula",
}
IGNORAR_DC = {"Formulário"}
# título -> tipo (ordem importa: o mais específico primeiro)
TIPO_TITULO = [
    (r"^Constitui[çc][ãa]o", "Constituição"), (r"^Emenda Constitucional", "Emenda Constitucional"),
    (r"^Lei Complementar", "Lei Complementar"), (r"^Decreto[- ]Lei", "Decreto-Lei"),
    (r"^Decreto Legislativo", "Decreto Legislativo"), (r"^Decreto", "Decreto"),
    (r"^Medida Provis[óo]ria", "Medida Provisória"), (r"^Lei\b", "Lei"),
    (r"^Instru[çc][ãa]o Normativa", "Instrução Normativa"), (r"^Orienta[çc][ãa]o Normativa", "Orientação Normativa"),
    (r"^Portaria Normativa", "Portaria Normativa"), (r"^Portaria Conjunta", "Portaria Conjunta"),
    (r"^Portaria", "Portaria"), (r"^Formula[çc][ãa]o", "Formulação"), (r"^Enunciado", "Enunciado"),
    (r"^Resolu[çc][ãa]o", "Resolução"), (r"^C[óo]digo", "Resolução"),
]
RX_NUMERO = re.compile(r"\bn[º°o.]*\s*(\d[\d.]*)(?:\s*/\s*(\d{4}))?", re.IGNORECASE)
RX_ANO = re.compile(r"\b(1[89]\d{2}|20\d{2})\b")
RX_REVOGADA = re.compile(r"\[\s*(?:[^\]]*/\s*)?revogad[ao]\s*\]", re.IGNORECASE)
RX_PLANALTO = re.compile(r"https?://(?:www\.)?planalto\.gov\.br/\S+\.html?", re.IGNORECASE)
NORMATIVOS = {"Lei", "Lei Complementar", "Decreto", "Decreto-Lei", "Decreto Legislativo", "Medida Provisória",
              "Constituição", "Emenda Constitucional"}


@dataclass
class ItemCGU:
    uuid: str
    handle: str
    titulo: str
    tipo_dc: str
    data: str
    uri: str
    resumo: str = ""
    palavras: list = field(default_factory=list)
    assunto: str = ""
    referencias: list = field(default_factory=list)
    colecao: str = ""
    tema: str = ""


def _get(sessao, url: str) -> dict:
    r = sessao.get(url, timeout=CFG.download_timeout)
    r.raise_for_status()
    return r.json()


def _md(md: dict, chave: str) -> list[str]:
    return [x["value"] for x in md.get(chave, [])]


def listar_colecao(sessao, uuid: str, nome: str = "", tema: str = "") -> list[ItemCGU]:
    itens, pagina = [], 0
    while True:
        d = _get(sessao, f"{BASE}/discover/search/objects?scope={uuid}&dsoType=ITEM&size=100&page={pagina}")
        res = d["_embedded"]["searchResult"]
        for o in res["_embedded"]["objects"]:
            it = o["_embedded"]["indexableObject"]
            md = it["metadata"]
            uri = (_md(md, "dc.identifier.uri") or [""])[0]
            itens.append(ItemCGU(
                uuid=it["uuid"], handle=(it.get("handle") or uri).rsplit("/", 1)[-1], titulo=it["name"].strip(),
                tipo_dc=(_md(md, "dc.type") or ["?"])[0], data=(_md(md, "dc.date.issued") or [""])[0], uri=uri,
                resumo=(_md(md, "dc.description.abstract") or [""])[0][:600],
                palavras=_md(md, "dc.subject.keyword"), assunto=(_md(md, "dc.subject.vccgu") or [""])[0],
                referencias=_md(md, "dc.relation.references"), colecao=nome, tema=tema))
        pagina += 1
        if pagina >= res["page"]["totalPages"]:
            return itens


def bitstreams(sessao, item_uuid: str) -> list[dict]:
    """PDFs/arquivos do bundle ORIGINAL: [{nome, tamanho, url}]."""
    saida = []
    for b in _get(sessao, f"{BASE}/core/items/{item_uuid}/bundles")["_embedded"]["bundles"]:
        if b["name"] != "ORIGINAL":
            continue
        for bs in _get(sessao, b["_links"]["bitstreams"]["href"])["_embedded"]["bitstreams"]:
            saida.append({"nome": bs["name"], "tamanho": bs.get("sizeBytes") or 0,
                          "url": bs["_links"]["content"]["href"]})
    return saida


def tipo_canonico(item: ItemCGU) -> str | None:
    if item.tipo_dc in IGNORAR_DC:
        return None
    t0 = item.titulo.lower()
    if t0.startswith("ementário") or t0.startswith("ementario"):  # o catálogo às vezes chama de "Manual"
        return "Ementário"
    if t0.startswith("coletânea") or t0.startswith("coletanea"):
        return "Coletânea"
    t = TIPO_DC.get(item.tipo_dc, "?")
    if t not in (None, "?"):
        return t
    for rx, tipo in TIPO_TITULO:
        if re.search(rx, item.titulo, re.IGNORECASE):
            return tipo
    if item.colecao.startswith("Entendimentos DASP"):
        return "Formulação"
    return "Manual" if t == "?" else "Portaria"


def numero_ano(item: ItemCGU) -> tuple[str, int | None]:
    m = RX_NUMERO.search(item.titulo)
    numero = m.group(1).rstrip(".") if m else ""
    if re.fullmatch(r"0+\d+", numero):  # "Parecer n. 00153/2024" -> 153
        numero = numero.lstrip("0")
    ano = int(m.group(2)) if m and m.group(2) else None
    if ano is None:  # "..., de 30 de maio de 2017" -> 2017 (o último ano do título antes de colchetes)
        anos = RX_ANO.findall(item.titulo.split("[")[0])
        ano = int(anos[-1]) if anos else None
    if ano is None and item.data[:4].isdigit():
        ano = int(item.data[:4])
    if not numero and item.tipo_dc in ("Decisão Judicial", "Mandado de Segurança", "Acórdão"):
        numero = item.titulo.split(":")[0].strip()[:40]  # "MS 16.927 / DF"
    return numero, ano


def para_fonte(item: ItemCGU, usados: set[str]) -> dict | None:
    """Item da Base -> dict de [[norma]] (mesmos campos de corpus.Fonte)."""
    from .ontologia import SIGLA_TIPO, canon, norma_id_de

    item.handle = item.handle.rsplit("/", 1)[-1]  # "1/13220" -> "13220" (vira nome de pasta)
    tipo = tipo_canonico(item)
    if not tipo:
        return None
    numero, ano = numero_ano(item)
    sigla = SIGLA_TIPO.get(canon(tipo).lower(), re.sub(r"\W", "", tipo)[:4].upper())
    articulado = re.fullmatch(r"\d[\d.]*", numero or "") is not None
    nid = norma_id_de(tipo, numero, ano) if articulado and ano else f"{sigla}-H{item.handle}"
    if nid in usados:
        nid = f"{nid}-H{item.handle}"
    usados.add(nid)
    planalto = next((u for u in item.referencias if RX_PLANALTO.match(u)), "")
    f = {"norma_id": nid, "tipo": tipo, "numero": numero or f"H{item.handle}", "ano": ano or 0,
         "data": item.data[:10], "titulo": re.sub(r"\s+", " ", item.titulo)[:300],
         "tema": [item.tema] if item.tema else [],
         "obs": f"Base de Conhecimento CGU ({item.colecao}): {item.uri}",
         "url": planalto if tipo in NORMATIVOS and planalto else ""}
    if RX_REVOGADA.search(item.titulo):
        f["vigente"] = False
    if tipo == "Coletânea":  # cópia compilada (e datada) de leis que já estão no acervo pelo Planalto: fora da busca
        f["vigente"] = False
        f["obs"] += " · coletânea: o texto vigente vem da própria norma (Planalto), não desta compilação"
    if "responsabiliza" in item.assunto.lower() and "pessoa jur" in item.assunto.lower():
        f["tema"] = ["responsabilizacao_pj"]
    return f


def _obra(titulo: str) -> str:
    """Título sem a edição: "Manual de PAD [versão atualizada até 2022]" -> "manual de pad"."""
    return re.sub(r"\s+", " ", titulo.split("[")[0]).strip().lower()


def marcar_edicoes_anteriores(pares: list[tuple]) -> int:
    """Mesmo manual/guia em várias edições: só a mais recente fica vigente; as anteriores viram referência
    histórica (fora da busca normal), senão a busca devolve a regra de uma edição desatualizada."""
    por_obra = {}
    for it, f in pares:
        if f["tipo"] in ("Manual", "Guia", "Perguntas e Respostas", "Ementário", "Estudo Técnico"):
            por_obra.setdefault(_obra(it.titulo), []).append((it.data or "", it, f))
    n = 0
    for edicoes in por_obra.values():
        if len(edicoes) < 2:
            continue
        edicoes.sort(key=lambda x: x[0], reverse=True)
        atual = edicoes[0][2]
        for _, _, f in edicoes[1:]:
            f["vigente"] = False
            f["revogada_por"] = atual["norma_id"]
            n += 1
    return n


def migrar_ids(fontes: list[dict], base: Path) -> list[tuple[str, str]]:
    """O id de item sem número é <SIGLA>-H<handle>; se o tipo muda (Manual -> Ementário), a sigla muda. Renomeia a
    pasta já baixada e o norma_id/documento_id dos documentos extraídos, em vez de baixar e extrair de novo."""
    feitos = []
    for f in fontes:
        m = re.search(r"-H(\d+)$", f["norma_id"])
        if not m:
            continue
        novo = base / f["norma_id"]
        if novo.exists():
            continue
        antigos = [d for d in base.glob(f"*-H{m.group(1)}") if d.is_dir() and d.name != f["norma_id"]]
        if len(antigos) != 1:
            continue
        antigo = antigos[0]
        antigo.rename(novo)
        for js in (novo / "documentos").glob("*.json"):
            doc = json.loads(js.read_text(encoding="utf-8"))
            doc["norma_id"] = f["norma_id"]
            doc["documento_id"] = doc["documento_id"].replace(antigo.name, f["norma_id"], 1)
            (js.parent / f"{doc['documento_id']}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                                                    encoding="utf-8")
            if js.name != f"{doc['documento_id']}.json":
                js.unlink()
        feitos.append((antigo.name, f["norma_id"]))
    return feitos


def _toml_valor(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_valor(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)  # string TOML básica = string JSON (aspas e escapes)


def gravar_fontes(fontes: list[dict], destino: Path) -> Path:
    linhas = ["# GERADO por scripts/baixar_cgu.py a partir da Base de Conhecimento da CGU. Não edite à mão:",
              "# para corrigir uma entrada, copie o bloco para fontes.toml (o curado prevalece) e ajuste lá.", ""]
    for f in fontes:
        linhas.append("[[norma]]")
        linhas += [f"{k} = {_toml_valor(v)}" for k, v in f.items() if v not in ("", None, [])]
        linhas.append("")
    destino.write_text("\n".join(linhas), encoding="utf-8")
    return destino


def uuids_em_cache(cache: Path | None = None) -> set[str]:
    """Itens já conhecidos (da última listagem gravada): o que não estiver aqui é novo na Base."""
    cache = cache or CFG.dir_dados / "cgu_cache" / "itens.json"
    try:
        return {d["uuid"] for d in json.loads(cache.read_text(encoding="utf-8"))["itens"]}
    except (OSError, ValueError, KeyError):
        return set()


def coletar(grupos=GRUPOS_PADRAO, cache: Path | None = None, atualizar: bool = False) -> list[ItemCGU]:
    """Lista os itens das coleções dos grupos (cache em data_corr/cgu_cache/itens.json)."""
    cache = cache or CFG.dir_dados / "cgu_cache" / "itens.json"
    if cache.exists() and not atualizar:
        dados = json.loads(cache.read_text(encoding="utf-8"))
        if set(grupos) <= set(dados.get("grupos", [])):
            nomes = {n for g in grupos for n, _, _ in COLECOES[g]}
            return [ItemCGU(**d) for d in dados["itens"] if d["colecao"] in nomes]
    s = sessao_http()
    itens = []
    for g in grupos:
        for nome, uuid, tema in COLECOES[g]:
            lote = listar_colecao(s, uuid, nome, tema)
            print(f"  {nome}: {len(lote)} itens")
            itens += lote
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"grupos": list(grupos), "itens": [i.__dict__ for i in itens]}, ensure_ascii=False),
                     encoding="utf-8")
    return itens


def baixar_pdfs(item: ItemCGU, destino: Path, sessao=None, max_mb: float = 80) -> list[Path]:
    """Baixa os arquivos ORIGINAL do item para destino/ (pula os que já existem). PDF/DOCX/HTML/TXT."""
    from .corpus import EXTENSOES

    s = sessao or sessao_http()
    destino.mkdir(parents=True, exist_ok=True)
    salvos = []
    for i, b in enumerate(bitstreams(s, item.uuid), 1):
        ext = Path(b["nome"]).suffix.lower() or ".pdf"
        if ext not in EXTENSOES or b["tamanho"] > max_mb * 1e6:
            continue
        p = destino / f"H{item.handle}_{i}{ext}"
        if not p.exists():
            r = s.get(b["url"], timeout=max(CFG.download_timeout, 180))
            r.raise_for_status()
            p.write_bytes(r.content)
            time.sleep(0.3)  # gentileza com o servidor da CGU
        salvos.append(p)
    return salvos
