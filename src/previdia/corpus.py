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
import random
import re
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .config import CFG

# Sobe quando a extração muda: documento extraído por versão anterior é reprocessado mesmo com o original igual.
# 2 = texto riscado por estilo CSS (text-decoration: line-through) também é removido (DIARIO M12).
# 3 = dispositivo inteiro riscado mantém o rótulo ("Art. 20-A."), para a nota de revogação não grudar no anterior
#     (exceto se o mesmo dispositivo for recriado logo depois, ex.: art. 31 da Lei 8.213).
EXTRATOR_VERSAO = 3
RX_RISCADO_CSS = re.compile(r"line-through", re.IGNORECASE)
# só rótulo de ARTIGO: parágrafo riscado sai inteiro (a nota dele fica no próprio artigo, que é o certo)
RX_ROTULO_RISCADO = re.compile(r"^\s*(Art\.?\s*\d+(?:\.\d{3})?\s*[ºo°]?(?:\s*-\s*[A-Z]{1,2})?\s*\.?)")
RX_DEPOIS_REVOGADO = re.compile(r"^[\s).,;:]*\(?\s*(?:Revogad|Vetad|VETAD|Exclu[íi]d|Suprimid)", re.IGNORECASE)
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
    # camada histórica (vigencia.py): norma revogada fica no acervo como referência, fora da busca normal
    vigente: bool = True
    revogada_por: str = ""
    vigencia_inicio: str = ""  # ISO, ex.: "2015-01-22"
    vigencia_fim: str = ""
    # "principal" (texto consolidado) | "alteradora" (lei/decreto que só altera outra norma: o texto novo já está
    # na consolidada; entra com peso menor na busca para não duplicar resposta — ver D-36)
    papel: str = "principal"


def carregar_fontes(caminho: Path | None = None) -> list[Fonte]:
    """fontes.toml (curado) + fontes_*.toml do mesmo diretório (gerados, ex.: fontes_cgu.toml da Base de
    Conhecimento da CGU). Mesmo norma_id em dois arquivos: vale o curado (fontes.toml), depois a ordem alfabética."""
    principal = Path(caminho or CFG.arq_fontes)
    arquivos = [principal] + ([] if caminho else sorted(principal.parent.glob("fontes_*.toml")))
    campos = Fonte.__dataclass_fields__
    vistas, saida = set(), []
    for arq in arquivos:
        if arq != principal and not arq.exists():
            continue
        for n in tomllib.loads(arq.read_text(encoding="utf-8")).get("norma", []):
            if n.get("norma_id") in vistas:
                continue
            vistas.add(n.get("norma_id"))
            saida.append(Fonte(**{k: v for k, v in n.items() if k in campos}))
    return saida


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


# ---------------------------------------------------------------- download (com retry)
class ErroPermanente(RuntimeError):
    """Falha que repetir não resolve (captcha, âncora inexistente, formato): não há nova tentativa."""


def com_retry(fn, *, descricao: str, tentativas: int | None = None, espera: float | None = None,
              teto: float = 120.0, dormir=None):
    """Executa fn() com espera exponencial e variação aleatória entre tentativas (espera, 2x, 4x..., até `teto`).
    ErroPermanente sobe na hora. Cada nova tentativa é avisada no terminal."""
    n = max(1, tentativas or CFG.download_tentativas)
    base = CFG.download_espera if espera is None else espera
    for i in range(n):
        try:
            return fn()
        except ErroPermanente:
            raise
        except Exception as e:
            if i == n - 1:
                raise
            t = min(teto, base * 2 ** i) * random.uniform(0.8, 1.2)
            print(f"  ↻ {descricao}: tentativa {i + 1}/{n} falhou ({type(e).__name__}: {str(e)[:100]}); "
                  f"nova em {t:.0f} s")
            (dormir or time.sleep)(t)


def sessao_http():
    """requests.Session com retry automático de conexão/leitura e de 429/5xx (respeita Retry-After)."""
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    s = requests.Session()
    s.headers["User-Agent"] = UA
    r = Retry(total=3, connect=3, read=3, status=3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
              allowed_methods=frozenset({"GET", "HEAD"}), respect_retry_after_header=True)
    s.mount("https://", HTTPAdapter(max_retries=r))
    s.mount("http://", HTTPAdapter(max_retries=r))
    return s


def baixar_renderizado(url: str, espera_ms: int = 3000, timeout_ms: int = 180_000) -> str:
    """HTML depois do JavaScript (Firefox headless via Playwright). Instalação, uma vez:
    pip install playwright && python -m playwright install firefox"""
    import asyncio
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _baixar_renderizado(url, espera_ms, timeout_ms)
    # dentro do Jupyter (loop asyncio ativo) a API síncrona do Playwright recusa rodar: usa outra thread
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as ex:
        return ex.submit(_baixar_renderizado, url, espera_ms, timeout_ms).result()


def _baixar_renderizado(url: str, espera_ms: int, timeout_ms: int) -> str:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise ErroPermanente("página exige navegador: pip install playwright && "
                             "python -m playwright install firefox") from e
    try:
        cm = sync_playwright()
        p = cm.__enter__()
    except Exception as e:  # driver do Playwright não sobe (ex.: falta libatomic1): repetir não resolve
        raise ErroPermanente(f"navegador indisponível (driver do Playwright não iniciou: {str(e)[:80]}); "
                             "no Docker, reconstrua com: docker compose build --build-arg NAVEGADOR=1 app") from e
    try:
        try:
            nav = p.firefox.launch(headless=True)
        except Exception as e:
            if "Executable doesn't exist" in str(e) or "install" in str(e).lower():
                raise ErroPermanente("Firefox do Playwright não instalado: python -m playwright install firefox "
                                     "(no Docker: docker compose build --build-arg NAVEGADOR=1 app)") from e
            raise
        try:
            pg = nav.new_page(user_agent=UA)
            pg.goto(url, wait_until="networkidle", timeout=timeout_ms)
            pg.wait_for_timeout(espera_ms)  # o Angular do portal termina de montar depois do networkidle
            return pg.content()
        finally:
            nav.close()
    finally:
        cm.__exit__(None, None, None)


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
    s = sessao_http()
    visual = f"{DOU_PESQUISA}/jsp/visualiza/index.jsp?jornal={jornal}&pagina={pagina}&data={data}"
    s.get(visual, timeout=CFG.download_timeout).raise_for_status()  # abre a sessão como o visualizador faz
    r = s.get(f"{DOU_PESQUISA}/servlet/INPDFViewer?jornal={jornal}&pagina={pagina}&data={data}"
              f"&captchafield=firstAccess", headers={"Referer": visual}, timeout=CFG.download_timeout)
    r.raise_for_status()
    if "pdf" not in r.headers.get("content-type", "").lower():  # captcha ou indisponível: NÃO contornar
        raise ErroPermanente(f"DOU {data} pág. {pagina}: o sistema pediu captcha ou não devolveu PDF; "
                             "baixe o PDF à mão")
    return r.content


def recortar_ato_dou(texto: str, ancora: str) -> str:
    """Do título do ato (âncora) até o título do próximo ato; tira cabeçalhos de página e o órgão do ato seguinte."""
    texto = RX_DOU_CABECALHO.sub("", texto)
    i = texto.upper().find(ancora.upper())
    if i < 0:
        raise ErroPermanente(f"âncora não encontrada nas páginas do DOU: {ancora!r} (confira data e páginas)")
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
        pdf = com_retry(lambda: _pdf_pagina_dou(d["data"], int(pag), int(d.get("jornal", DOU_SECAO1))),
                        descricao=f"{fonte.norma_id} DOU {d['data']} pág. {pag}")
        with fitz.open(stream=pdf, filetype="pdf") as doc:
            partes.append("\n".join(p.get_text("text") for p in doc))
    return recortar_ato_dou("\n".join(partes), d["ancora"])


def baixar(fonte: Fonte, destino_dir: Path, tentativas: int | None = None) -> Path | None:
    """Baixa a fonte para originais/ com retry (CFG.download_tentativas, espera exponencial). Devolve o caminho ou
    None (o motivo vai para o terminal)."""
    if not fonte.url and not fonte.dou:
        return None
    destino_dir.mkdir(parents=True, exist_ok=True)

    def uma_vez() -> Path:
        if fonte.dou:  # o retry é por página, dentro de baixar_dou
            destino = destino_dir / f"{fonte.norma_id}.txt"
            destino.write_text(baixar_dou(fonte), encoding="utf-8")
            return destino
        if fonte.navegador:
            destino = destino_dir / f"{fonte.norma_id}.htm"
            destino.write_text(baixar_renderizado(fonte.url), encoding="utf-8")
            return destino
        r = sessao_http().get(fonte.url, timeout=CFG.download_timeout)
        r.raise_for_status()
        pdf = fonte.url.lower().split("?")[0].removesuffix("/view").endswith(".pdf") or \
            "pdf" in r.headers.get("content-type", "").lower()
        destino = destino_dir / f"{fonte.norma_id}{'.pdf' if pdf else '.htm'}"
        destino.write_bytes(r.content)
        return destino

    try:
        return uma_vez() if fonte.dou else com_retry(uma_vez, descricao=fonte.norma_id, tentativas=tentativas)
    except Exception as e:  # rede fora, 404 em manutenção, captcha, Playwright ausente
        print(f"  ! {fonte.norma_id}: download falhou ({type(e).__name__}: {str(e)[:160]}). "
              f"Salve o arquivo manualmente em {destino_dir}")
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


def _texto_depois(tag, n: int = 80) -> str:
    """Primeiros caracteres de texto DEPOIS do elemento (fora dele), para ver se vem uma nota "(Revogado ...)"."""
    partes = []
    for el in tag.next_elements:
        if not isinstance(el, str) or any(p is tag for p in el.parents) or _riscado(el):
            continue  # pula o próprio elemento e outros pedaços riscados (o Planalto risca em várias tags)
        partes.append(el)
        if sum(map(len, partes)) > n:
            break
    return " ".join("".join(partes).split())


def _so_rotulo(r: str) -> str:
    return re.sub(r"[\s.ºo°]", "", r)


def _recriado(rotulo: str, depois: str) -> bool:
    """Depois da nota "(Revogado ...)" vem de novo o mesmo rótulo? Então o dispositivo foi recriado com outro texto
    (ex.: art. 31 da Lei 8.213, revogado em 1994 e reinserido em 1997): o pedaço riscado sai inteiro."""
    resto = re.sub(r"^[\s).,;:]*\([^()]*\)", "", depois, count=1).strip()
    m = RX_ROTULO_RISCADO.match(resto)
    return bool(m) and _so_rotulo(m.group(1)) == _so_rotulo(rotulo)


def _riscado(el) -> bool:
    return any(p.name in ("strike", "s", "del") or RX_RISCADO_CSS.search(p.get("style") or "")
               for p in el.parents if getattr(p, "name", None))


def extrair_html(caminho: Path) -> tuple[list[dict], dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(_decodificar_html(caminho.read_bytes()), "lxml")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    # texto revogado: <strike>/<s>/<del> e também <span style="text-decoration: line-through"> (o Planalto usa os dois)
    riscados = soup.find_all(["strike", "s", "del"]) + soup.find_all(style=RX_RISCADO_CSS)
    n_riscados = 0
    for tag in riscados:
        if tag.decomposed:  # um riscado pode estar dentro de outro já removido
            continue
        n_riscados += 1
        m = RX_ROTULO_RISCADO.match(" ".join(tag.get_text(" ").split()))
        # dispositivo inteiro REVOGADO (vem seguido da nota "(Revogado pela ...)"): fica o rótulo, para a nota se
        # ligar a ele e não ao dispositivo anterior. Redação antiga seguida da nova (mesmo rótulo): sai tudo.
        depois = _texto_depois(tag, 300)
        if m and RX_DEPOIS_REVOGADO.match(depois) and not _recriado(m.group(1), depois):
            tag.replace_with(m.group(1).strip() + " ")
        else:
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

    paginas, vazias, ocr = [], 0, 0
    tessdata = _tessdata()
    with fitz.open(caminho) as doc:
        for i, pag in enumerate(doc, 1):
            t = pag.get_text("text")
            if not t.strip() and tessdata:  # página escaneada: OCR em português (Tesseract local, nada sai da máquina)
                try:
                    t = pag.get_textpage_ocr(language="por", dpi=300, full=True, tessdata=tessdata).extractText()
                    ocr += bool(t.strip())
                except Exception:  # Tesseract sem o idioma, PDF protegido...: segue sem texto
                    t = ""
            vazias += not t.strip()
            paginas.append({"pagina": i, "texto": t})
    meta = {"metodo": "pdf-pymupdf" + ("+ocr" if ocr else ""), "paginas_sem_texto": vazias, "paginas_ocr": ocr}
    if paginas and vazias / len(paginas) > 0.5:
        meta["alerta"] = ("PDF provavelmente escaneado: instale o Tesseract com o idioma português "
                          "(tesseract-ocr-por) ou rode ocrmypdf antes da ingestão")
    return paginas, meta


def _tessdata() -> str | None:
    """Pasta tessdata com o português (por.traineddata), ou None (sem OCR). OCR_PDF=false desliga."""
    import os
    if os.getenv("OCR_PDF", "true").lower() == "false":
        return None
    candidatos = [os.getenv("TESSDATA_PREFIX", "")] + sorted(
        str(p) for p in Path("/usr/share").glob("tesseract-ocr/*/tessdata")) + ["/usr/share/tessdata",
                                                                                "/usr/local/share/tessdata"]
    return next((c for c in candidatos if c and (Path(c) / "por.traineddata").exists()), None)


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
        anterior = json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}
        if anterior.get("sha256") == h and anterior.get("extrator_versao", 1) == EXTRATOR_VERSAO:
            registros.append({"norma_id": fonte.norma_id, "documento_id": did, "sha256": h, "status": "inalterado"})
            continue
        paginas, meta = extrair(p)
        doc = {
            "norma_id": fonte.norma_id, "documento_id": did, "tipo": fonte.tipo, "numero": fonte.numero,
            "ano": fonte.ano, "data": fonte.data, "titulo": fonte.titulo, "urn": fonte.urn, "url": fonte.url,
            "tema": fonte.tema or [], "arquivo": p.name, "sha256": h,
            "extraido_em": time.strftime("%Y-%m-%dT%H:%M:%S"), "extrator_versao": EXTRATOR_VERSAO, **meta,
            "paginas": paginas,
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
