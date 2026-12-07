"""Busca no Diário Oficial da União (pesquisa textual do sistema público da Imprensa Nacional, pesquisa.in.gov.br).

Por que: penalidades (demissão, cassação, destituição), instauração de PAD/PAR, designação de comissão e julgamentos
saem no DOU, quase sempre na Seção 2 (pessoal) ou na Seção 1 (atos normativos, PAR). O www.in.gov.br bloqueia
robôs; o sistema alternativo de pesquisa responde e devolve edição, data, página, link e um trecho.

Privacidade: os TERMOS da busca vão para a Imprensa Nacional (o DOU é público, mas a consulta revela o interesse).
CPF/NIT/e-mail são mascarados antes do envio; DOU_BUSCA=false no .env desliga a ferramenta.

Limites do sistema: o período é dentro de UM ano (dia/mês início e fim + ano); a busca de vários anos faz uma
consulta por ano. Inteiro teor: PDF da página (ler_pagina), que às vezes pede captcha — aí só o link (não contornar).
"""
from __future__ import annotations

import html
import re
import time
from dataclasses import asdict, dataclass

from .config import CFG
from .limpeza import mascarar_pii

PESQUISA = "https://pesquisa.in.gov.br/imprensa"
# códigos de "jornal" do formulário de pesquisa (edição normal + extras + suplementos de cada seção)
JORNAIS = {
    "1": "1,1000,1010,1020,515,521,522,531,535,536,523,532,600,601,602,603,612,613,614,615,616,617,618,619,620,621,"
         "622,623,624,625,626,627,628,629,630,631,632,633,701",
    "2": "2,2000,529,525,604,605,606,607,634,635,636,637,638,639,640,641,642,643,644,645,646,647,648,649,650,651,"
         "652,653,654,655,702",
    "3": "3,3000,3020,1040,526,530,608,609,610,611,656,657,658,659,660,661,662,663,664,665,666,667,668,669,670,671,"
         "672,673,674,675,676,677",
}
JORNAIS["todas"] = ",".join(JORNAIS[s] for s in ("1", "2", "3"))
RX_ITEM = re.compile(
    r"href='\.\./jsp/visualiza/index\.jsp\?jornal=(?P<jornal>\d+)&amp;pagina=(?P<pag>\d+)&amp;data=(?P<data>[\d/]+)'>"
    r"\s*(?P<titulo>[^<]+?)\s*</a>\s*</nav>(?P<trecho>.*?)</td>", re.S)
RX_TOTAL = re.compile(r"(\d[\d.]*)\s+itens?\s+encontrad", re.I)
RX_SECAO = re.compile(r"Se[çc][ãa]o\s+(\d)", re.I)


class DOUDesligado(RuntimeError):
    pass


INTERVALO_MIN = 1.5  # s entre consultas ao sistema da Imprensa Nacional (não há limite publicado: gentileza)
_ULTIMA = [0.0]


def _respeitar_intervalo():
    falta = INTERVALO_MIN - (time.monotonic() - _ULTIMA[0])
    if falta > 0:
        time.sleep(falta)
    _ULTIMA[0] = time.monotonic()


@dataclass
class Publicacao:
    secao: str
    data: str
    pagina: int
    edicao: str
    trecho: str
    link: str
    jornal: int


def _texto(fragmento: str) -> str:
    t = re.sub(r"<[^>]+>", " ", fragmento)
    return " ".join(html.unescape(t).split()).strip(" .")


def interpretar(pagina_html: str) -> tuple[int, list[Publicacao]]:
    """HTML do resultado -> (total de itens, publicações da página)."""
    m = RX_TOTAL.search(pagina_html)
    total = int(m.group(1).replace(".", "")) if m else 0
    pubs = []
    for it in RX_ITEM.finditer(pagina_html):
        titulo = _texto(it.group("titulo"))
        sec = RX_SECAO.search(titulo)
        ed = re.search(r"Edi[çc][ãa]o\s+nr\s+(\S+)", titulo)
        pubs.append(Publicacao(
            secao=sec.group(1) if sec else "?", data=it.group("data"), pagina=int(it.group("pag")),
            edicao=ed.group(1) if ed else "", trecho=_texto(it.group("trecho"))[:600], jornal=int(it.group("jornal")),
            link=f"{PESQUISA}/jsp/visualiza/index.jsp?jornal={it.group('jornal')}&pagina={it.group('pag')}"
                 f"&data={it.group('data')}"))
    return total, pubs


def link_portal(termos: str) -> str:
    """Mesma busca no portal www.in.gov.br, para o usuário abrir no navegador (o portal bloqueia robôs)."""
    from urllib.parse import quote_plus
    return f"https://www.in.gov.br/consulta/-/buscar/dou?q={quote_plus(termos)}&s=todos&exactDate=all&sortType=0"


def buscar(termos: str, secao: str = "todas", ano: int | None = None, inicio: str = "01/01", fim: str = "31/12",
           pagina: int = 1, exata: bool = True, sessao=None) -> dict:
    """Pesquisa textual no DOU. termos: palavras (aspas são removidas: o sistema recusa frase exata); secao: "1", "2", "3" ou "todas";
    ano: padrão = ano corrente; inicio/fim: "DD/MM" dentro do ano. Devolve {total, pagina, publicacoes, ...}."""
    if not CFG.dou_busca:
        raise DOUDesligado("Busca no DOU desligada (DOU_BUSCA=false no .env).")
    termos, pii = mascarar_pii((termos or "").strip())
    # aspas (frase exata) são recusadas pela barreira do servidor (HTTP 400): busca pelas palavras
    sem_aspas = " ".join(re.sub(r"[\"“”'‘’]", " ", termos).split())
    aviso = "aspas removidas: o sistema não aceita frase exata; a busca é pelas palavras" if sem_aspas != termos else ""
    termos = sem_aspas
    if not termos:
        raise ValueError("informe os termos da busca")
    if secao not in JORNAIS:
        raise ValueError(f"seção inválida: {secao!r} (use 1, 2, 3 ou todas)")
    ano = int(ano or time.strftime("%Y"))
    from .corpus import sessao_http

    s = sessao or sessao_http()
    s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
    _respeitar_intervalo()
    s.get(f"{PESQUISA}/core/start.action", timeout=CFG.download_timeout).raise_for_status()  # abre a sessão
    j = JORNAIS[secao]
    dados = {"edicao.txtPesquisa": termos, "edicao.jornal_hidden": j, "edicao.jornal": j,
             "__checkbox_edicao.jornal": j, "edicao.fonetica": "N" if exata else "S",
             "edicao.dtInicio": inicio, "edicao.dtFim": fim, "edicao.ano": str(ano),
             "edicao.paginaAtual": str(pagina)}
    r = s.post(f"{PESQUISA}/core/consulta.action", data=dados, timeout=CFG.download_timeout,
               headers={"Referer": f"{PESQUISA}/core/start.action"})
    r.raise_for_status()
    r.encoding = r.encoding or "utf-8"
    if "Default error page" in r.text:
        raise RuntimeError("o sistema da Imprensa Nacional recusou a consulta (tente termos mais simples)")
    total, pubs = interpretar(r.text)
    return {"termos": termos, "secao": secao, "ano": ano, "periodo": f"{inicio} a {fim}", "pagina": pagina,
            "total": total, "publicacoes": [asdict(p) for p in pubs], "pii_mascarada": pii, "aviso": aviso,
            "portal": link_portal(termos)}


MAX_ANOS = 10  # cada ano é uma consulta ao sistema da Imprensa Nacional (com intervalo entre elas)


def buscar_anos(termos: str, anos: list[int], secao: str = "todas", max_por_ano: int = 10,
                inicio: str = "01/01", fim: str = "31/12") -> list[dict]:
    """Uma consulta por ano (o sistema não cruza anos). Devolve a lista de resultados por ano (1ª página de cada)."""
    anos = sorted({int(a) for a in anos}, reverse=True)
    if not anos:
        raise ValueError("informe ao menos um ano")
    if len(anos) > MAX_ANOS:
        raise ValueError(f"no máximo {MAX_ANOS} anos por busca ({len(anos)} pedidos)")
    from .corpus import sessao_http

    s = sessao_http()
    saida = []
    for a in anos:
        r = buscar(termos, secao, a, inicio, fim, sessao=s)
        r["publicacoes"] = r["publicacoes"][:max_por_ano]
        saida.append(r)
    return saida


def ler_pagina(data: str, pagina: int, jornal: int, foco: str = "", janela: int = 5000) -> str:
    """Texto da página do DOU (PDF). Se o sistema pedir captcha, levanta erro (não contornar: abrir o link).
    foco = trecho do resultado da busca: devolve a janela do texto em volta dele (a página tem vários atos)."""
    import fitz  # PyMuPDF

    from .corpus import RX_DOU_CABECALHO, _pdf_pagina_dou

    if not CFG.dou_busca:
        raise DOUDesligado("Busca no DOU desligada (DOU_BUSCA=false no .env).")
    _respeitar_intervalo()
    pdf = _pdf_pagina_dou(data, int(pagina), int(jornal))
    with fitz.open(stream=pdf, filetype="pdf") as doc:
        texto = "\n".join(p.get_text("text") for p in doc)
    texto = RX_DOU_CABECALHO.sub("", texto)
    texto = re.sub(r"[ \t]*\n(?!\n)[ \t]*", " ", texto)  # PDF do DOU quebra quase toda palavra em uma linha
    texto = re.sub(r" {2,}", " ", texto).strip()
    if foco:
        chave = " ".join(foco.split()[:8])
        i = texto.find(chave) if chave else -1
        if i < 0 and len(foco.split()) > 3:
            i = texto.find(" ".join(foco.split()[1:5]))
        if i >= 0:
            ini = max(0, i - 800)
            return ("…" if ini else "") + texto[ini: ini + janela] + ("…" if ini + janela < len(texto) else "")
    return texto[:janela * 3]


def formatar(r: dict, maximo: int = 8) -> str:
    """Resultado em texto para o agente (cada item com data, seção, página e link)."""
    if not r["publicacoes"]:
        return (f"Nenhuma publicação no DOU para {r['termos']!r} (seção {r['secao']}, {r['ano']}, {r['periodo']}). "
                f"Tente outro ano, outra seção ou termos mais curtos. Busca no portal: {r['portal']}")
    ln = [f"DOU — {r['total']} publicação(ões) para {r['termos']!r} (seção {r['secao']}, {r['ano']}); "
          f"mostrando {min(maximo, len(r['publicacoes']))}:"]
    for i, p in enumerate(r["publicacoes"][:maximo], 1):
        ln.append(f"[{i}] DOU Seção {p['secao']}, {p['data']}, pág. {p['pagina']} — {p['trecho'][:300]} "
                  f"(link: {p['link']})")
    return "\n".join(ln)
