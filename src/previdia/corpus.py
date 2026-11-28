"""Etapa 4 (ingestão): baixar, extrair e gravar cada documento em JSON canônico.

Fluxo genérico por norma_id (nenhum caminho especial por norma):
  fontes.toml -> data/normativos/<norma_id>/originais/<arquivo>  (download ou cópia manual)
             -> extração (HTML do Planalto/DOU, PDF, DOCX, TXT)
             -> data/normativos/<norma_id>/documentos/<documento_id>.json
             -> data/manifesto.json (origem, hash SHA-256, data, método)

Detalhe importante do Planalto: nas páginas "compiladas", o texto revogado aparece riscado (<strike>/<s>/<del>).
Ele é REMOVIDO do texto indexado (senão o RAG responderia com redação revogada) e contado no relatório.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .config import CFG

UA = "Mozilla/5.0 (X11; Linux x86_64) previdIA-MBA/1.0 (pesquisa academica; contato no README)"
EXTENSOES = (".htm", ".html", ".pdf", ".txt", ".docx", ".md")


@dataclass
class Fonte:
    norma_id: str
    tipo: str
    numero: str
    ano: int
    titulo: str
    url: str = ""
    data: str = ""
    urn: str = ""
    tema: list | None = None
    regulamenta: list | None = None
    disciplina: list | None = None
    navegador: bool = False  # página montada por JavaScript (ex.: portalin.inss.gov.br): renderiza com Playwright
    dou: dict | None = None  # {data="07/08/2025", paginas=[17, 18], ancora="PORTARIA ... Nº 33"} (ver baixar_dou)
    obs: str = ""


def carregar_fontes(caminho: Path | None = None) -> list[Fonte]:
    dados = tomllib.loads(Path(caminho or CFG.arq_fontes).read_text(encoding="utf-8"))
    campos = Fonte.__dataclass_fields__
    return [Fonte(**{k: v for k, v in n.items() if k in campos}) for n in dados.get("norma", [])]


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


# ---------------------------------------------------------------- download
def baixar_renderizado(url: str, espera_ms: int = 3000, timeout_ms: int = 180_000) -> str:
    """HTML depois do JavaScript (Firefox headless via Playwright). Instalação, uma vez:
    pip install playwright && python -m playwright install firefox"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise RuntimeError("página exige navegador: pip install playwright && "
                           "python -m playwright install firefox") from e
    with sync_playwright() as p:
        nav = p.firefox.launch(headless=True)
        try:
            pg = nav.new_page(user_agent=UA)
            pg.goto(url, wait_until="networkidle", timeout=timeout_ms)
            pg.wait_for_timeout(espera_ms)  # o Angular do portal termina de montar depois do networkidle
            return pg.content()
        finally:
            nav.close()


# ---------------------------------------------------------------- DOU (sistema alternativo da Imprensa Nacional)
DOU_PESQUISA = "https://pesquisa.in.gov.br/imprensa"
DOU_SECAO1 = 515  # código do "jornal" DOU Seção 1 (edição normal) no sistema de pesquisa
# cabeçalho/rodapé fixo de cada página do PDF do DOU
RX_DOU_CABECALHO = re.compile(
    r"Documento assinado digitalmente conforme MP n[ºo] 2\.200-2.*?\nSe[çc][ãa]o \d\n", re.S)
# título do PRÓXIMO ato (fim do recorte): linha em caixa alta "PORTARIA ... Nº 12, DE ..."
RX_DOU_TITULO = re.compile(
    r"^(?:PORTARIA|RESOLU[ÇC][ÃA]O|INSTRU[ÇC][ÃA]O NORMATIVA|DESPACHO|DECRETO|DELIBERA[ÇC][ÃA]O|ATO|EDITAL|"
    r"EXTRATO|AVISO|RETIFICA[ÇC][ÃA]O|PORTARIA CONJUNTA)\b[^\n]*\bN[ºO°]\s*[\d.]+[^\n]*$", re.M)
RX_DOU_ORGAO = re.compile(r"^(?:Minist[ée]rio|MINIST[ÉE]RIO|INSTITUTO|SECRETARIA|AG[ÊE]NCIA|DIRETORIA|GABINETE|"
                          r"SUPERINTEND[ÊE]NCIA|Secretaria|Instituto)[^.;:]*$")


def _pdf_pagina_dou(data: str, pagina: int, jornal: int = DOU_SECAO1) -> bytes:
    import requests

    s = requests.Session()
    s.headers["User-Agent"] = UA
    visual = f"{DOU_PESQUISA}/jsp/visualiza/index.jsp?jornal={jornal}&pagina={pagina}&data={data}"
    s.get(visual, timeout=60).raise_for_status()  # abre a sessão como o visualizador faz
    r = s.get(f"{DOU_PESQUISA}/servlet/INPDFViewer?jornal={jornal}&pagina={pagina}&data={data}"
              f"&captchafield=firstAccess", headers={"Referer": visual}, timeout=60)
    r.raise_for_status()
    if "pdf" not in r.headers.get("content-type", "").lower():  # captcha ou indisponível: NÃO contornar
        raise RuntimeError(f"DOU {data} pág. {pagina}: o sistema pediu captcha ou não devolveu PDF")
    return r.content


def recortar_ato_dou(texto: str, ancora: str) -> str:
    """Do título do ato (âncora) até o título do próximo ato; tira cabeçalhos de página e o órgão do ato seguinte."""
    texto = RX_DOU_CABECALHO.sub("", texto)
    i = texto.upper().find(ancora.upper())
    if i < 0:
        raise ValueError(f"âncora não encontrada nas páginas do DOU: {ancora!r}")
    prox = RX_DOU_TITULO.search(texto, i + len(ancora))
    ato = texto[i: prox.start() if prox else len(texto)].rstrip().split("\n")
    while ato and (RX_DOU_ORGAO.match(ato[-1].strip()) or not ato[-1].strip()):
        ato.pop()  # "Ministério do Desenvolvimento,\nSECRETARIA ..." = cabeçalho do PRÓXIMO ato
    return "\n".join(ato).strip()


def baixar_dou(fonte: Fonte, pausa: float = 1.0) -> str:
    """Texto ORIGINAL publicado (sem alterações posteriores) de um ato do DOU, pelo sistema alternativo de pesquisa
    da Imprensa Nacional (pesquisa.in.gov.br): baixa o PDF de cada página, extrai e recorta o ato."""
    import fitz  # PyMuPDF

    d = fonte.dou or {}
    paginas = d["paginas"] if isinstance(d["paginas"], list) else [d["paginas"]]
    partes = []
    for i, pag in enumerate(paginas):
        if i:
            time.sleep(pausa)  # educado com o servidor
        with fitz.open(stream=_pdf_pagina_dou(d["data"], int(pag), int(d.get("jornal", DOU_SECAO1))),
                       filetype="pdf") as doc:
            partes.append("\n".join(p.get_text("text") for p in doc))
    return recortar_ato_dou("\n".join(partes), d["ancora"])


def baixar(fonte: Fonte, destino_dir: Path, tentativas: int = 2) -> Path | None:
    """Baixa a URL da fonte para originais/. Devolve o caminho ou None (e o motivo vai para o log)."""
    import requests

    if not fonte.url and not fonte.dou:
        return None
    destino_dir.mkdir(parents=True, exist_ok=True)
    ultimo_erro = ""
    for i in range(tentativas):
        try:
            if fonte.dou:
                destino = destino_dir / f"{fonte.norma_id}.txt"
                destino.write_text(baixar_dou(fonte), encoding="utf-8")
                return destino
            if fonte.navegador:
                destino = destino_dir / f"{fonte.norma_id}.htm"
                destino.write_text(baixar_renderizado(fonte.url), encoding="utf-8")
                return destino
            r = requests.get(fonte.url, headers={"User-Agent": UA}, timeout=60)
            r.raise_for_status()
            pdf = fonte.url.lower().split("?")[0].removesuffix("/view").endswith(".pdf") or \
                "pdf" in r.headers.get("content-type", "").lower()
            destino = destino_dir / f"{fonte.norma_id}{'.pdf' if pdf else '.htm'}"
            destino.write_bytes(r.content)
            return destino
        except Exception as e:  # rede, 403/404 anti-robô do in.gov.br, timeout, Playwright ausente
            ultimo_erro = str(e)
            time.sleep(2 * (i + 1))
    print(f"  ! {fonte.norma_id}: download falhou ({ultimo_erro[:160]}). Salve o arquivo manualmente em {destino_dir}")
    return None


def _decodificar_html(bruto: bytes) -> str:
    """Planalto usa windows-1252 em muitas páginas; o DOU usa UTF-8."""
    m = re.search(rb'charset=["\']?([\w-]+)', bruto[:3000], re.IGNORECASE)
    candidatos = [m.group(1).decode() if m else "utf-8", "utf-8", "cp1252", "latin-1"]
    for enc in candidatos:
        try:
            return bruto.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return bruto.decode("latin-1", errors="replace")


def extrair_html(caminho: Path) -> tuple[list[dict], dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(_decodificar_html(caminho.read_bytes()), "lxml")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    riscados = soup.find_all(["strike", "s", "del"])
    n_riscados = len(riscados)
    for tag in riscados:  # texto revogado
        tag.decompose()
    # DOU: o ato fica em div.texto-dou; Planalto: corpo inteiro
    alvo = soup.select_one("div.texto-dou") or soup.body or soup
    for br in alvo.find_all("br"):
        br.replace_with("\n")
    # 1 bloco (<p>, título, item) = 1 linha. get_text("\n") no documento inteiro quebraria "Art. <a>25</a>"
    # em duas linhas por causa das tags internas (<a>, <font>, <b>) que o Planalto usa.
    blocos = alvo.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "li"])
    if blocos:
        linhas = []
        for b in blocos:
            if b.find_parent(["p", "li"]):  # bloco aninhado já coberto pelo pai
                continue
            linhas += [" ".join(x.split()) for x in b.get_text(" ").split("\n")]
    else:
        linhas = [ln.strip() for ln in alvo.get_text("\n").splitlines()]
    texto = "\n".join(ln for ln in linhas if ln)
    texto = re.sub(r"\s+([.,;:)])", r"\1", texto)  # "Art. 25 ." -> "Art. 25."
    return [{"pagina": 1, "texto": texto}], {"metodo": "html", "trechos_revogados_removidos": n_riscados}


def extrair_pdf(caminho: Path) -> tuple[list[dict], dict]:
    import fitz  # PyMuPDF

    paginas, vazias = [], 0
    with fitz.open(caminho) as doc:
        for i, pag in enumerate(doc, 1):
            t = pag.get_text("text")
            vazias += not t.strip()
            paginas.append({"pagina": i, "texto": t})
    meta = {"metodo": "pdf-pymupdf", "paginas_sem_texto": vazias}
    if paginas and vazias / len(paginas) > 0.5:
        meta["alerta"] = "PDF provavelmente escaneado: rode OCR (ocrmypdf) antes da ingestão"
    return paginas, meta


def extrair_docx(caminho: Path) -> tuple[list[dict], dict]:
    import docx  # python-docx (opcional)

    d = docx.Document(caminho)
    return [{"pagina": 1, "texto": "\n".join(p.text for p in d.paragraphs)}], {"metodo": "docx"}


def extrair(caminho: Path) -> tuple[list[dict], dict]:
    ext = caminho.suffix.lower()
    if ext in (".htm", ".html"):
        return extrair_html(caminho)
    if ext == ".pdf":
        return extrair_pdf(caminho)
    if ext == ".docx":
        return extrair_docx(caminho)
    return [{"pagina": 1, "texto": caminho.read_text(encoding="utf-8", errors="replace")}], {"metodo": "texto"}


# ---------------------------------------------------------------- gravação
def documento_id(fonte: Fonte, caminho: Path) -> str:
    return f"{fonte.norma_id}__{caminho.stem}"[:120]


def ingerir_fonte(fonte: Fonte, baixar_se_faltar: bool = True, base: Path | None = None) -> list[dict]:
    """Processa todos os originais de uma norma. Idempotente: pula arquivo com o mesmo hash."""
    base = base or CFG.dir_normativos
    d_orig = base / fonte.norma_id / "originais"
    d_docs = base / fonte.norma_id / "documentos"
    d_orig.mkdir(parents=True, exist_ok=True)
    d_docs.mkdir(parents=True, exist_ok=True)
    originais = [p for p in sorted(d_orig.iterdir()) if p.suffix.lower() in EXTENSOES]
    if not originais and baixar_se_faltar:
        p = baixar(fonte, d_orig)
        originais = [p] if p else []
    registros = []
    for p in originais:
        h = sha256(p)
        did = documento_id(fonte, p)
        saida = d_docs / f"{did}.json"
        if saida.exists() and json.loads(saida.read_text(encoding="utf-8")).get("sha256") == h:
            registros.append({"norma_id": fonte.norma_id, "documento_id": did, "sha256": h, "status": "inalterado"})
            continue
        paginas, meta = extrair(p)
        doc = {
            "norma_id": fonte.norma_id, "documento_id": did, "tipo": fonte.tipo, "numero": fonte.numero,
            "ano": fonte.ano, "data": fonte.data, "titulo": fonte.titulo, "urn": fonte.urn, "url": fonte.url,
            "tema": fonte.tema or [], "arquivo": p.name, "sha256": h,
            "extraido_em": time.strftime("%Y-%m-%dT%H:%M:%S"), **meta, "paginas": paginas,
        }
        saida.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        registros.append({k: doc[k] for k in ("norma_id", "documento_id", "sha256", "url", "metodo")}
                         | {"status": "processado", "caracteres": sum(len(x["texto"]) for x in paginas)})
    return registros


def ingerir_tudo(fontes: list[Fonte] | None = None, baixar_se_faltar: bool = True) -> list[dict]:
    fontes = fontes or carregar_fontes()
    manifesto = []
    for f in fontes:
        print(f"- {f.norma_id}" + (f"  ({f.obs})" if f.obs else "") + ("  [navegador]" if f.navegador else ""))
        manifesto += ingerir_fonte(f, baixar_se_faltar)
    CFG.arq_manifesto.parent.mkdir(parents=True, exist_ok=True)
    CFG.arq_manifesto.write_text(json.dumps({"gerado_em": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                             "documentos": manifesto}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    return manifesto


def carregar_documentos(base: Path | None = None) -> list[dict]:
    base = base or CFG.dir_normativos
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(base.glob("*/documentos/*.json"))]
