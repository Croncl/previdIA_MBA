"""Ranking dos LLMs pela nota ponderada (D-48): acerto pesa mais que velocidade.

Uso:  python scripts/ranking_modelos.py [--pasta results/selecao]
Lê geracao_*.json (scripts/avaliar.py --ampliado --saida ...) e agente_*.json (scripts/avaliar_agente.py) da pasta.

  acurácia   = 0,75 x acerto no RAG + 0,25 x cenários do agente que passaram
  velocidade = min(1, 10 s / mediana do RAG)      (10 s ou menos = 1; 20 s = 0,5; 40 s = 0,25)
  nota       = 0,70 x acurácia + 0,30 x velocidade
Sem avaliação do agente, a acurácia usa só o RAG (marcado na tabela).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia.config import CFG  # noqa: E402

P_ACERTO, P_AGENTE, P_ACURACIA, T_REF = 0.75, 0.25, 0.70, 10.0


def nota(rag: dict, agente: dict | None) -> dict:
    ag = agente["passaram"] / agente["cenarios"] if agente and agente.get("verificacoes_ok") != "pulado" else None
    acur = P_ACERTO * rag["acerto_geral"] + P_AGENTE * ag if ag is not None else rag["acerto_geral"]
    vel = min(1.0, T_REF / rag["mediana_s"]) if rag.get("mediana_s") else 0.0
    return {"acuracia": round(acur, 4), "velocidade": round(vel, 4),
            "nota": round(P_ACURACIA * acur + (1 - P_ACURACIA) * vel, 4), "agente": ag}


def ranking(pasta: Path) -> list[dict]:
    ags = {}
    for p in pasta.glob("agente_*.json"):
        a = json.loads(p.read_text(encoding="utf-8"))
        ags[a["modelo"]] = a
    linhas = []
    for p in pasta.glob("geracao_*.json"):
        m = json.loads(p.read_text(encoding="utf-8"))["resumo"]
        linhas.append({"modelo": m["config"], **nota(m, ags.get(m["config"])), "acerto": m["acerto_geral"],
                       "citacao": m["citacao_correta"], "mediana_s": m["mediana_s"], "n": m["n"],
                       "agente_txt": (f"{ags[m['config']]['passaram']}/{ags[m['config']]['cenarios']}"
                                      if m["config"] in ags else "—")})
    return sorted(linhas, key=lambda x: -x["nota"])


def tabela(linhas: list[dict]) -> str:
    out = ["| # | modelo | nota | acerto RAG | citação | agente | mediana | acurácia | velocidade |",
           "|---|---|---|---|---|---|---|---|---|"]
    for i, x in enumerate(linhas, 1):
        out.append(f"| {i} | {x['modelo']} | **{x['nota']:.3f}** | {x['acerto']:.0%} | {x['citacao']:.0%} | "
                   f"{x['agente_txt']} | {x['mediana_s']} s | {x['acuracia']:.3f} | {x['velocidade']:.2f} |")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasta", default=str(CFG.dir_resultados / "selecao"))
    a = ap.parse_args()
    pasta = Path(a.pasta)
    linhas = ranking(pasta)
    t = tabela(linhas)
    n = linhas[0]["n"] if linhas else 0
    (pasta / "ranking.md").write_text(f"# Ranking dos modelos ({n} perguntas)\n\n{t}\n\n{__doc__.split('Lê')[1]}",
                                      encoding="utf-8")
    print(t)
