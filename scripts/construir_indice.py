"""Chunks + embeddings + FAISS + BM25 + ontologia, a partir dos documentos já ingeridos.

Uso:  python scripts/construir_indice.py [--estrategia artigo|janela] [--emb intfloat/multilingual-e5-small|lsa]
      python scripts/construir_indice.py --so-ontologia   (regenera só data/ontologia/normas.ttl, sem embeddings)
Saídas: data/chunks/chunks.jsonl + chunks_meta.csv, index/faiss.index + vetores.npy + indice_meta.json,
        data/ontologia/normas.ttl, results/img/ontologia.png
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import ontologia, pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--estrategia", default="artigo", choices=["artigo", "janela"])
    ap.add_argument("--emb", default=CFG.emb_modelo)
    ap.add_argument("--so-ontologia", action="store_true", help="regenera só a ontologia (rápido)")
    a = ap.parse_args()
    if a.so_ontologia:
        grafo = pipeline.construir_ontologia(a.estrategia)
        ontologia.desenhar(grafo, CFG.dir_resultados / "img" / "ontologia.png", so_corpus=True)
        print(f"ontologia {len(grafo)} triplas -> {CFG.arq_ontologia}")
        sys.exit(0)
    chunks, buscador, grafo = pipeline.construir(a.estrategia, a.emb)
    ontologia.desenhar(grafo, CFG.dir_resultados / "img" / "ontologia.png", so_corpus=True)
    print(f"{len(chunks)} chunks | dim {buscador.vetores.shape[1]} | embeddings em {buscador.t_embed:.1f} s | "
          f"ontologia {len(grafo)} triplas")
