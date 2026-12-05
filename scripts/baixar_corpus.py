"""Baixa as normas de data/fontes.toml, extrai o texto e grava o JSON canônico + manifesto.

Uso:  python scripts/baixar_corpus.py            (todas)
      python scripts/baixar_corpus.py LEI-8213-1991 EC-103-2019
Se um site bloquear o robô (o in.gov.br bloqueia, até navegador headless), salve a página/PDF manualmente em
data/normativos/<norma_id>/originais/ e rode de novo: o script só processa.
Fontes com navegador = true (Portal IN do INSS, Angular) exigem, uma vez:
  pip install playwright && python -m playwright install firefox
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import corpus  # noqa: E402

if __name__ == "__main__":
    fontes = corpus.carregar_fontes()
    if len(sys.argv) > 1:
        fontes = [f for f in fontes if f.norma_id in sys.argv[1:]]
    man = corpus.ingerir_tudo(fontes)
    ok = [m for m in man if m["status"] in ("processado", "inalterado")]
    faltam = {f.norma_id for f in fontes} - {m["norma_id"] for m in ok}
    print(f"\n{len(ok)} documento(s) prontos; {len(faltam)} norma(s) sem arquivo: {sorted(faltam) or '-'}")
    for f in fontes:
        if f.norma_id in faltam:
            print(f"  {f.norma_id}: {f.obs or 'download falhou'} -> salve em {corpus.CFG.dir_normativos / f.norma_id / 'originais'}/")
