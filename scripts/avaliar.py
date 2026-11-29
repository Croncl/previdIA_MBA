"""Avaliação completa: recuperação (sem LLM) e geração (com cada modelo informado). Grava results/.

Uso:  python scripts/avaliar.py                              (recuperação + modelo do .env)
      python scripts/avaliar.py --modelos gemma4:12b qwen3.5:9b phi3:mini gpt-oss:20b
      python scripts/avaliar.py --so-recuperacao
      python scripts/avaliar.py --modelos qwen3.5:9b --pensar   (raciocínio ligado; grava como "qwen3.5:9b+pensar")
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import avaliacao as av  # noqa: E402
from previdia import pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402
from previdia.llm import LLMLocal  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="*", default=[CFG.llm_modelo])
    ap.add_argument("--so-recuperacao", action="store_true")
    ap.add_argument("--pensar", action="store_true", help="liga o raciocínio (think) dos modelos que têm")
    ap.add_argument("--ampliado", action="store_true",
                    help="gabarito + propostas + reservadas DIRBEN (70 perguntas; escolha de modelo, D-48)")
    ap.add_argument("--saida", help="pasta dos resultados (padrão: results/)")
    a = ap.parse_args()
    res = Path(a.saida) if a.saida else CFG.dir_resultados
    img, prog = res / "img", res / "progresso.json"
    img.mkdir(parents=True, exist_ok=True)
    rag, _ = pipeline.carregar(limiar=0.0)
    itens = (av.carregar_gabarito_ampliado(CFG.arq_gabarito.parent) if a.ampliado
             else av.carregar_gabarito(CFG.arq_gabarito))
    print(f"{len(itens)} perguntas ({sum(i.get('respondivel', True) for i in itens)} respondíveis)", flush=True)
    b = rag.buscador

    configs = []
    for nome, modo, exp in [("BM25", "bm25", False), ("Denso (FAISS)", "denso", False),
                            ("Híbrido RRF", "hibrido", False), ("Híbrido + ontologia", "hibrido", True)]:
        m, linhas = av.avaliar_recuperacao(b, itens, modo, exp, nome)
        configs.append(m)
        av.registrar(f"rec:{b.cod.nome}:{nome}", "recuperacao", m, prog)
        print(f"{nome:22s} hit@1 {m['hit@1']:.2f} hit@5 {m['hit@5']:.2f} MRR {m['mrr@10']:.2f}")
    (res / "recuperacao.json").write_text(json.dumps(configs, ensure_ascii=False, indent=1), encoding="utf-8")
    (res / "recuperacao_por_pergunta.json").write_text(json.dumps(linhas, ensure_ascii=False, indent=1),
                                                        encoding="utf-8")
    av.grafico_recuperacao(configs, img / "recuperacao.png")

    # calibração do limiar de abstenção (só recuperação)
    sr = [b.sim_max(i["pergunta"]) for i in itens if i["respondivel"]]
    sn = [b.sim_max(i["pergunta"]) for i in itens if not i["respondivel"]]
    t, ba = av.calibrar_limiar(sr, sn)
    (res / "limiar.json").write_text(json.dumps({"limiar": t, "acuracia_balanceada": ba}), encoding="utf-8")
    av.grafico_limiar(sr, sn, t, img / "limiar.png")
    print(f"limiar de abstenção = {t:.3f} (acurácia balanceada {ba:.2f})")
    if a.so_recuperacao:
        sys.exit(0)

    resumos = []
    for mod in a.modelos:
        llm = LLMLocal(mod)
        if a.pensar:
            llm.pensar = True                  # o raciocínio conta em num_predict: 400 tokens não bastam
            llm.opcoes["num_predict"] = max(llm.opcoes["num_predict"], 2048)
        if not llm.disponivel():
            sys.exit(f"Ollama fora do ar em {llm.url}")
        if livres := llm.descarregar_todos():  # um modelo por vez na memória
            print(f"(descarregados antes de {mod}: {', '.join(livres)})", flush=True)
        if aviso := llm.proteger_memoria():
            print(f"AVISO: {aviso}", flush=True)
        rag.llm, rag.limiar = llm, t
        rotulo = f"{mod}+pensar" if a.pensar else mod
        m, linhas = av.avaliar_geracao(rag, itens, rotulo)
        llm.descarregar()
        ok, falhas = av.aprovar(m)
        m["aprovado"], m["falhas"] = ok, falhas
        resumos.append(m)
        av.registrar(f"ger:{rotulo}", "geracao", m, prog)
        safe = rotulo.replace(":", "_").replace("/", "_")
        (res / f"geracao_{safe}.json").write_text(json.dumps({"resumo": m, "linhas": linhas}, ensure_ascii=False,
                                                             indent=1), encoding="utf-8")
        av.grafico_matriz(m, img / f"matriz_{safe}.png")
        print(f"{rotulo}: acerto {m['acerto_geral']:.0%} | abstenção {m['abstencao_correta']:.0%} | "
              f"citação {m['citacao_correta']:.0%} | mediana {m['mediana_s']} s | {'APROVADO' if ok else falhas}"
              + (" | (CPU por memória)" if llm.opcoes.get("num_gpu") == 0 else ""), flush=True)
    av.grafico_causas(resumos, img / "causas.png")
    if len(resumos) > 1:
        av.grafico_modelos(resumos, img / "modelos.png")
