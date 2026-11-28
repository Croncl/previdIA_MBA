"""Legislação correlata: normas que alteraram uma norma do acervo, lidas das notas do Planalto ("(Redação dada pela
Lei nº 14.176, de 2021)" com link para o texto oficial). Lista e, com --registrar, acrescenta ao data/fontes.toml com
papel = "alteradora" (entram com peso menor na busca: o texto novo já está na norma consolidada; ver D-36).

Uso:
  python scripts/correlatas.py LEI-8742-1993                 # lista (quantos dispositivos cada uma alterou)
  python scripts/correlatas.py LEI-8742-1993 --registrar     # + acrescenta as que faltam ao fontes.toml
  python scripts/correlatas.py LEI-8742-1993 --registrar --min 1   # inclui as que alteraram 1 dispositivo só
Medidas provisórias ficam de fora por padrão (--incluir-mp): podem ter perdido eficácia ou sido convertidas em lei.
Depois: python scripts/ingerir.py <ids...>  (ou scripts/baixar_corpus.py + construir_indice.py)
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import corpus, ingestao, ontologia  # noqa: E402
from previdia.config import CFG  # noqa: E402

RX_NOTA_LINK = re.compile(r"\((?:Reda[çc][ãa]o\s+dada|Inclu[íi]d[oa]|Acrescid[oa]|Revogad[oa]|Alterad[oa])", re.I)


def correlatas(norma_id: str) -> list[dict]:
    from bs4 import BeautifulSoup

    fonte = {f.norma_id: f for f in corpus.carregar_fontes()}.get(norma_id)
    if fonte is None or not fonte.url:
        sys.exit(f"{norma_id}: precisa estar no fontes.toml com a URL do Planalto")
    arqs = sorted((CFG.dir_normativos / norma_id / "originais").glob("*.htm*"))
    if not arqs:
        sys.exit(f"{norma_id}: original não baixado (rode scripts/baixar_corpus.py {norma_id})")
    sopa = BeautifulSoup(corpus._decodificar_html(arqs[0].read_bytes()), "lxml")
    cont: Counter = Counter()
    dados: dict[str, dict] = {}
    for a in sopa.find_all("a", href=True):
        nota = " ".join(a.get_text(" ").split())
        m = ontologia.RX_NOTA.search(nota if nota.endswith(")") else nota + ")")
        if not RX_NOTA_LINK.search(nota) or not m or not m.group("ano"):
            continue
        nid = ontologia.norma_id_de(m.group("tipo"), m.group("num"), m.group("ano"))
        if nid == norma_id:
            continue
        cont[nid] += 1
        dados.setdefault(nid, {"norma_id": nid, "tipo": ontologia.canon(m.group("tipo")), "numero": m.group("num"),
                               "ano": int(m.group("ano")), "url": urljoin(fonte.url, a["href"].split("#")[0])})
    # mesma URL com anos diferentes nas notas (erro de digitação no Planalto, ex.: "Lei 9.720, de 1991"): unifica
    por_url: dict[str, dict] = {}
    for n, c in cont.most_common():
        x = dados[n] | {"dispositivos": c}
        if x["url"] in por_url:
            por_url[x["url"]]["dispositivos"] += c
        else:
            por_url[x["url"]] = x
    return sorted(por_url.values(), key=lambda x: -x["dispositivos"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("norma_id")
    ap.add_argument("--registrar", action="store_true")
    ap.add_argument("--min", type=int, default=2, help="mínimo de dispositivos alterados para registrar")
    ap.add_argument("--incluir-mp", action="store_true",
                    help="registrar também medidas provisórias (podem ter perdido eficácia ou virado lei)")
    a = ap.parse_args()
    base = {f.norma_id: f for f in corpus.carregar_fontes()}[a.norma_id]
    lista = correlatas(a.norma_id)
    no_acervo = {f.norma_id for f in corpus.carregar_fontes()}
    print(f"# Normas que alteraram {a.norma_id}: {len(lista)} ({sum(x['norma_id'] in no_acervo for x in lista)} no acervo)")
    novos = []
    for x in lista:
        marca = "acervo" if x["norma_id"] in no_acervo else "FALTA "
        print(f"  {marca} {x['norma_id']:18} {x['dispositivos']:3} dispositivo(s)  {x['url']}")
        if x["norma_id"] not in no_acervo and x["dispositivos"] >= a.min and \
                (a.incluir_mp or not x["norma_id"].startswith("MP-")):
            novos.append(x)
    if a.registrar:
        for x in novos:
            f = corpus.Fonte(norma_id=x["norma_id"], tipo=x["tipo"], numero=x["numero"], ano=x["ano"],
                             titulo=f"{x['tipo']} nº {x['numero']}/{x['ano']} - altera {a.norma_id}",
                             url=x["url"], tema=base.tema or [], papel="alteradora",
                             obs=f"alteradora de {a.norma_id} ({x['dispositivos']} dispositivos)")
            ingestao.registrar_no_toml(f)
        print(f"\n{len(novos)} registrada(s) no fontes.toml. Ingerir: python scripts/ingerir.py "
              + " ".join(x["norma_id"] for x in novos))


if __name__ == "__main__":
    main()
