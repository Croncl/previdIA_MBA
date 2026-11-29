"""Compara modelos de embedding na recuperação (sem LLM), com o mesmo corpus, chunks e configuração de busca.

Uso:  python scripts/comparar_embeddings.py                       (candidatos padrão)
      python scripts/comparar_embeddings.py --modelos BAAI/bge-m3 intfloat/multilingual-e5-base
Vetores de cada modelo ficam em index/embeddings/<modelo>.npy (reaproveitados na execução seguinte).
Mede: denso puro (isola o embedding) e híbrido + ontologia (configuração do sistema), em três conjuntos:
gabarito (data/gabarito/perguntas.jsonl), propostas p01-p12 e reservadas DIRBEN (d01...).
Saída: results/embeddings.json e a tabela no terminal. Não troca o índice do sistema: para adotar um modelo,
RAG_EMB_MODEL no .env + scripts/construir_indice.py.
"""
import argparse
import gc
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import avaliacao as av  # noqa: E402
from previdia import ontologia, pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402
from previdia.embeddings import CodificadorST  # noqa: E402
from previdia.indice import Buscador  # noqa: E402

CANDIDATOS = ["intfloat/multilingual-e5-small", "intfloat/multilingual-e5-base",
              "intfloat/multilingual-e5-large-instruct", "BAAI/bge-m3", "Qwen/Qwen3-Embedding-0.6B",
              "google/embeddinggemma-300m"]
CONJUNTOS = {"gabarito": "perguntas.jsonl", "propostas": "perguntas_propostas.jsonl",
             "dirben": "perguntas_propostas_dirben.jsonl"}


def vetores(cod, chunks, cache: Path):
    if cache.exists():
        v = np.load(cache)
        if v.shape[0] == len(chunks):
            return v, None
    t0 = time.time()
    v = cod.passagens([c.texto_indexado for c in chunks], lote=16)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, v)
    return v, round(time.time() - t0, 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="*", default=CANDIDATOS)
    a = ap.parse_args()
    rag, _ = pipeline.carregar(limiar=0.0)
    chunks = rag.buscador.chunks
    conjuntos = {}
    for nome, arq in CONJUNTOS.items():
        itens = [i for i in av.carregar_gabarito(CFG.dir_dados / "gabarito" / arq) if i.get("respondivel", True)]
        vistos, unicos = set(), []
        for i in itens:  # reservadas DIRBEN têm uma pergunta repetida
            if i["pergunta"] not in vistos:
                vistos.add(i["pergunta"]); unicos.append(i)
        conjuntos[nome] = unicos
    saida = CFG.dir_resultados / "embeddings.json"
    resultados = json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}
    for mod in a.modelos:
        print(f"== {mod} {time.strftime('%H:%M')}", flush=True)
        try:
            cod = CodificadorST(mod)
        except Exception as e:  # modelo restrito (aceite de licença no HF), sem rede...
            print(f"   não carregou: {e.__class__.__name__}: {str(e)[:200]}", flush=True)
            continue
        v, t_idx = vetores(cod, chunks, CFG.dir_indice / "embeddings" / (mod.replace("/", "__") + ".npy"))
        b = Buscador(chunks, cod, v, expansor=ontologia.Expansor())
        b.pesos_tipo, b.max_por_norma, b.max_por_artigo = CFG.pesos_tipo, CFG.max_por_norma, CFG.max_por_artigo
        b.peso_alteradora = CFG.peso_alteradora
        t0 = time.time()
        for _ in range(20):
            cod.consulta("Qual a carência da aposentadoria por idade?")
        r = {"dim": cod.dim, "indexacao_s": t_idx or resultados.get(mod, {}).get("indexacao_s"),
             "ms_por_consulta": round((time.time() - t0) / 20 * 1000, 1), "metricas": {}}
        for cj, itens in conjuntos.items():
            for modo, exp, rot in [("denso", False, "denso"), ("hibrido", True, "hibrido+ont")]:
                m, _ = av.avaliar_recuperacao(b, itens, modo, exp, rot)
                r["metricas"][f"{cj}/{rot}"] = {k: m[k] for k in ("n", "hit@1", "hit@5", "mrr@10")}
        resultados[mod] = r
        saida.write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
        del b, cod, v
        gc.collect()
    print(f"\n{'modelo':42s} {'dim':>5s} {'idx s':>7s} {'ms/q':>6s}  " +
          "  ".join(f"{k:>22s}" for k in next(iter(resultados.values()))["metricas"]))
    for mod, r in resultados.items():
        cel = "  ".join(f"{m['hit@1']:.2f}/{m['hit@5']:.2f}/{m['mrr@10']:.2f}".rjust(22)
                        for m in r["metricas"].values())
        print(f"{mod:42s} {r['dim']:5d} {str(r['indexacao_s']):>7s} {r['ms_por_consulta']:6.1f}  {cel}")
    print("(células: hit@1 / hit@5 / MRR@10)")
