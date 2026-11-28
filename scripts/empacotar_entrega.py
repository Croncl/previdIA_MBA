"""Monta o .zip da entrega com os 7 entregáveis sugeridos pela atividade.

Uso:  python scripts/empacotar_entrega.py   ->  entrega/previdia_entrega_<data>.zip
"""
import sys
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ITENS = {
    "1_notebook": ["notebooks/*.ipynb"],
    "2_documentos": ["data/fontes.toml", "data/manifesto.json", "data/normativos/*/originais/*"],
    "3_indice_faiss": ["index/*"],
    "4_chunks_metadados": ["data/chunks/*", "data/ontologia/*", "data/gabarito/*"],
    "5_interface": ["app/*.py", "src/previdia/*.py", "requirements.txt", "Dockerfile", "docker-compose*.yml",
                    ".env.example", "README.md", "Makefile", "scripts/*.py", "tests/**/*"],
    "6_relatorio_avaliacao": ["results/relatorio_final.md", "results/*.json", "results/img/*"],
    "7_apresentacao": ["docs/*"],
}

if __name__ == "__main__":
    destino = RAIZ / "entrega" / f"previdia_entrega_{time.strftime('%Y%m%d_%H%M')}.zip"
    destino.parent.mkdir(exist_ok=True)
    faltando = []
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for pasta, padroes in ITENS.items():
            achados = [p for pd in padroes for p in RAIZ.glob(pd) if p.is_file() and "__pycache__" not in str(p)]
            if not achados:
                faltando.append(pasta)
            for p in achados:
                z.write(p, f"{pasta}/{p.relative_to(RAIZ)}")
    print(destino, "| sem arquivos em:", faltando or "-")
    sys.exit(1 if faltando else 0)
