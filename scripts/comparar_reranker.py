"""Compara a busca com e sem reordenação (cross-encoder) no gabarito: hit@1, hit@5, MRR e tempo por consulta.

Uso:  python scripts/comparar_reranker.py [modelo1 modelo2 ...] [--n 20]
Saída: tabela no terminal e results_corr/reranker.json (registro da medição, base da decisão D-65).
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import avaliacao as av  # noqa: E402
from previdia import pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402
from previdia.rerank import Reordenador  # noqa: E402

PADRAO = ["cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "BAAI/bge-reranker-v2-m3"]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("modelos", nargs="*", default=PADRAO)
    ap.add_argument("--n", type=int, default=20, help="candidatos reordenados")
    a = ap.parse_args()
    rag, _ = pipeline.carregar()
    b = rag.buscador
    b.reordenador = None
    itens = av.carregar_gabarito(CFG.arq_gabarito)
    linhas = []

    def medir(nome):
        b.buscar("aquecimento do modelo", 5)  # carrega o modelo fora da medição
        agg, det = av.avaliar_recuperacao(b, itens, nome=nome)
        linhas.append({**agg, "detalhe": det})
        print(f"{nome:58s} hit@1 {agg['hit@1']:.2f} hit@5 {agg['hit@5']:.2f} MRR {agg['mrr@10']:.2f} "
              f"| {agg['s_por_consulta'] * 1000:.0f} ms/consulta")

    medir("sem reordenação")
    for m in a.modelos:
        for peso in (True, False):
            b.reordenador = Reordenador(m, a.n, peso_tipo=peso)
            medir(f"{m} (n={a.n}, peso da hierarquia={'sim' if peso else 'não'})")
    b.reordenador = None
    destino = CFG.dir_resultados / "reranker.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({"quando": time.strftime("%Y-%m-%dT%H:%M:%S"), "n_perguntas": len(itens),
                                   "resultados": linhas}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {destino}")
