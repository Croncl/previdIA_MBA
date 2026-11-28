"""Ingestão incremental: inclui, atualiza ou remove normas no índice existente, sem reindexar tudo.

Uso:
  python scripts/ingerir.py PCONJ-33-2025 PORT-1919-2026      normas já cadastradas no data/fontes.toml
  python scripts/ingerir.py --arquivo portaria.pdf --id PORT-1380-2021 --tipo Portaria --numero 1.380 \\
         --ano 2021 --titulo "Portaria PRES/INSS nº 1.380/2021 - dedução de gastos no BPC"
  python scripts/ingerir.py --remover PORT-1380-2021
  python scripts/ingerir.py --previa PCONJ-33-2025            só mostra os trechos, sem mexer no índice
O app Gradio aberto em outro processo vê a mudança pelo botão "Recarregar do disco" (aba Ingestão); o servidor
MCP recarrega sozinho. Uma portaria de ~40 trechos leva ~10 s em CPU.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import corpus, ingestao, pipeline  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("normas", nargs="*", help="norma_id já cadastrados no fontes.toml")
    ap.add_argument("--remover", metavar="NORMA_ID")
    ap.add_argument("--previa", action="store_true", help="não altera o índice")
    ap.add_argument("--arquivo", type=Path, help="PDF/HTML/DOCX/TXT local (norma nova ou nova versão)")
    for campo in ("id", "tipo", "numero", "titulo", "data", "url", "obs"):
        ap.add_argument(f"--{campo}", default="")
    ap.add_argument("--ano", type=int, default=0)
    ap.add_argument("--tema", nargs="*", default=[])
    a = ap.parse_args()

    rag, grafo = pipeline.carregar()
    b = rag.buscador
    if a.remover:
        print(ingestao.remover(b, a.remover, grafo).markdown())
        sys.exit(0)
    fontes = {f.norma_id: f for f in corpus.carregar_fontes()}
    alvo = []
    if a.arquivo or a.id:
        f = fontes.get(a.id.upper()) or ingestao.fonte_de_formulario(a.id, a.tipo, a.numero, a.ano, a.titulo, a.data,
                                                                     a.url, tema=a.tema, obs=a.obs)
        alvo.append((f, a.arquivo))
    for nid in a.normas:
        if nid not in fontes:
            sys.exit(f"{nid} não está no fontes.toml (use --arquivo/--id para uma norma nova)")
        alvo.append((fontes[nid], None))
    if not alvo:
        ap.print_help()
        sys.exit(1)
    for f, arq in alvo:
        r = ingestao.previa(f, arq) if a.previa else ingestao.ingerir(b, f, grafo, arq)
        print(r.markdown().replace("  \n", "\n"))
        for linha in r.amostra if a.previa else []:
            print("   ·", linha)
