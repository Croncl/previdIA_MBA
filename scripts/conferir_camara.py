"""Confere a compilação do acervo (Planalto) com a "norma atualizada" da Câmara (LegIn) e lista a legislação
correlata (normas que alteraram a norma) que ainda não está no acervo.

Uso:
  python scripts/conferir_camara.py LEI-8742-1993 \\
      https://www2.camara.leg.br/legin/fed/lei/1993/lei-8742-7-dezembro-1993-363163-normaatualizada-pl.html

Saída: dispositivos (art./§) só num dos lados, artigos com redação divergente (similaridade < limiar) e as normas
alteradoras citadas pela Câmara que faltam no data/fontes.toml. A Câmara é conferência, não fonte: o texto do acervo
continua vindo do Planalto (oficial); divergência = conferir no Planalto/DOU antes de mudar qualquer coisa.
"""
import argparse
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import corpus, ontologia  # noqa: E402

# notas de alteração nos dois formatos: Planalto "(Redação dada pela Lei nº ...)" e Câmara "(Parágrafo com redação
# dada pela Lei nº ...)", "(Artigo acrescido pela ...)", "(VETADO ...)", "(Revogado pela ...)"
RX_NOTA_GERAL = re.compile(r"\([^()]*?(?:Lei|Medida Provis[óo]ria|Decreto|Emenda|VETADO|Vetado|Revogad|Vide|ADPF|ADI)"
                           r"[^()]*\)")
RX_DISP = re.compile(r"(?m)^\s*(Art\.\s*\d+(?:\.\d{3})?(?:\s*[º°o])?(?:\s*-\s*[A-Z]{1,2})?|§\s*\d+(?:\s*[º°o])?"
                     r"(?:\s*-\s*[A-Z])?|Parágrafo único)")
RX_ALTERADORA = re.compile(r"(Lei Complementar|Lei|Medida Provis[óo]ria|Decreto|Emenda Constitucional)\s+n[º°o]\s*"
                           r"([\d.]+),\s*de\s*\d{1,2}[º°]?/\d{1,2}/(\d{4})")


def normalizar(t: str) -> str:
    t = RX_NOTA_GERAL.sub(" ", t)
    t = t.replace("“", '"').replace("”", '"').replace("º", "o").replace("°", "o")
    return " ".join(t.lower().split())


def rotulo_disp(m: str) -> str:
    """'Art. 2o' / 'Art. 2º' -> 'Art.2'; '§ 3º' -> '§3'; 'Art. 20-A' -> 'Art.20-A'; 'Parágrafo único' -> '§único'."""
    if m.startswith("Parágrafo"):
        return "§único"
    m = re.sub(r"(\d)\s*[ºo°]", r"\1", m)
    return re.sub(r"\s+", "", m).rstrip(".")


def dispositivos(texto: str) -> dict[str, str]:
    """{"Art.20": texto do caput..., "Art.20§3": texto...}: segmenta por artigo e parágrafo."""
    saida, art = {}, None
    marcas = list(RX_DISP.finditer(texto))
    for m, prox in zip(marcas, marcas[1:] + [None]):
        rot = rotulo_disp(m.group(1))
        trecho = texto[m.end(): prox.start() if prox else len(texto)]
        if rot.startswith("Art"):
            art = rot
            chave = art
        else:
            chave = f"{art}{rot}" if art else rot
        if chave not in saida:  # primeira ocorrência (o resto seriam citações/anexos)
            saida[chave] = normalizar(trecho)
    return saida


def texto_camara(url: str) -> tuple[str, list[tuple[str, str, str]]]:
    from bs4 import BeautifulSoup

    r = corpus.com_retry(lambda: corpus.sessao_http().get(url, timeout=corpus.CFG.download_timeout),
                         descricao="Câmara")
    r.raise_for_status()
    sopa = BeautifulSoup(r.content, "lxml")
    for tag in sopa(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    blocos = [" ".join(p.get_text(" ").split()) for p in sopa.find_all(["p", "li"])]
    texto = "\n".join(b for b in blocos if b)
    return texto, RX_ALTERADORA.findall(texto)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("norma_id")
    ap.add_argument("url_camara")
    ap.add_argument("--limiar", type=float, default=0.9, help="similaridade mínima de um artigo (0-1)")
    a = ap.parse_args()

    docs = [d for d in corpus.carregar_documentos() if d["norma_id"] == a.norma_id]
    if not docs:
        sys.exit(f"{a.norma_id} não está extraído (rode scripts/baixar_corpus.py)")
    nosso = dispositivos("\n".join(p["texto"] for d in docs for p in d["paginas"]))
    texto_c, alteradoras = texto_camara(a.url_camara)
    deles = dispositivos(texto_c)

    so_nosso = sorted(set(nosso) - set(deles), key=_ordem)
    so_deles = sorted(set(deles) - set(nosso), key=_ordem)
    divergentes = []
    for k in sorted(set(nosso) & set(deles), key=_ordem):
        sim = difflib.SequenceMatcher(None, nosso[k], deles[k]).ratio()
        if sim < a.limiar:
            divergentes.append((k, sim))
    print(f"# Conferência {a.norma_id}: acervo (Planalto) x Câmara (norma atualizada)")
    print(f"dispositivos: acervo {len(nosso)} · Câmara {len(deles)} · em comum {len(set(nosso) & set(deles))}")
    print(f"\n## Só no acervo ({len(so_nosso)})\n" + (", ".join(so_nosso) or "-"))
    print(f"\n## Só na Câmara ({len(so_deles)})\n" + (", ".join(so_deles) or "-"))
    print(f"\n## Redação divergente (similaridade < {a.limiar}) ({len(divergentes)})")
    for k, sim in divergentes:
        a_, b_ = nosso[k], deles[k]
        i = next((j for j, (x, y) in enumerate(zip(a_, b_)) if x != y), min(len(a_), len(b_)))
        ini = max(0, i - 60)
        print(f"- {k} ({sim:.2f}) — difere a partir de: ...\n    acervo: {a_[ini:i + 140]!r}\n    Câmara: {b_[ini:i + 140]!r}")
    no_acervo = {f.norma_id for f in corpus.carregar_fontes()}
    corr = sorted({ontologia.norma_id_de(t, n, ano) for t, n, ano in alteradoras})
    faltam = [c for c in corr if c not in no_acervo]
    print(f"\n## Legislação correlata (alteradoras citadas pela Câmara): {len(corr)}; fora do acervo: {len(faltam)}")
    print(", ".join(faltam) or "-")


def _ordem(chave: str):
    nums = [int(x) for x in re.findall(r"\d+", chave)]
    return nums + [0] * (3 - len(nums)), chave


if __name__ == "__main__":
    main()
