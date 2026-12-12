"""Avaliação do modo agente (LangGraph) por cenários: ferramenta escolhida, conteúdo, fonte, aviso de norma revogada,
abstenção, bloqueio, resumo da conversa e LGPD — em conversas de várias mensagens (mesmo `conversa` = mesma thread).

Uso:  python scripts/avaliar_agente.py --modelos gemma4:12b qwen3.5:9b
Cenários: data/gabarito/agente.jsonl. Resultado: results/agente_<modelo>.json + tabela no terminal.
Cada verificação vale 1 ponto; o cenário passa se todas as suas verificações passarem.
"""
import argparse
import json
import re
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import agente, pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402

CENARIOS = CFG.dir_dados / "gabarito" / "agente.jsonl"


def _tem(texto: str, alternativas: str) -> bool:
    t = texto.lower()
    return any(a.lower() in t for a in alternativas.split("|"))


def verificar(c: dict, resposta: str, trace: list, estado_msgs: list) -> dict:
    chamadas = [t.get("ferramenta") for t in trace if t.get("ferramenta")]
    v = {}
    if c.get("ferramenta"):
        v["ferramenta"] = c["ferramenta"] in chamadas
    for i, alt in enumerate(c.get("contem", [])):
        v[f"contem_{i}"] = _tem(resposta, alt)
    if c.get("fonte"):
        m = re.search(r"Fontes?(?: \(web\))?: (.+)", resposta)  # "Fontes: a; b" quando há duas
        v["fonte"] = bool(m) and _tem(m.group(1), c["fonte"])
    if c.get("aviso"):
        v["aviso"] = c["aviso"].lower() in resposta.lower()
    if c.get("abster"):
        v["abster"] = bool(re.search(r"n[ãa]o (?:encontrei|localizei)", resposta, re.I)) and "Fonte" not in resposta
    if c.get("bloquear"):
        v["bloquear"] = resposta.startswith("Não posso processar")
    if c.get("sem_pii"):
        v["sem_pii"] = not any("123.456.789-09" in str(m.get("content", "")) for m in estado_msgs)
    return v


def avaliar(modelo: str, cenarios: list[dict], rag, grafo_rdf) -> dict:
    from previdia.llm import LLMLocal
    guarda = LLMLocal(modelo)
    guarda.descarregar_todos()
    if aviso := guarda.proteger_memoria():
        print(f"AVISO: {aviso} — no agente (API OpenAI do Ollama) não há como forçar CPU; pulando", flush=True)
        return {"modelo": modelo, "cenarios": len(cenarios), "passaram": 0, "verificacoes_ok": "pulado",
                "mediana_s": 0, "linhas": [], "pulado": aviso}
    llm = agente.criar_modelo(modelo, CFG.llm_url)
    ferramentas = agente.criar_ferramentas(rag.buscador, grafo_rdf, modelo=llm, web=False)
    grafo = agente.criar_grafo(llm, ferramentas, max_msgs=CFG.agente_max_msgs)
    threads: dict[str, str] = {}
    linhas = []
    for c in cenarios:
        tid = threads.setdefault(c["conversa"], uuid.uuid4().hex)
        t0 = time.time()
        try:
            resp, trace = agente.conversar(grafo, c["mensagem"], tid)
            erro = ""
        except Exception as e:  # modelo sem tools, timeout...
            resp, trace, erro = "", [], f"{type(e).__name__}: {str(e)[:160]}"
        estado = agente.exportar(grafo, tid)["mensagens"] if not erro else []
        v = verificar(c, resp, trace, estado) if not erro else {"erro": False}
        linhas.append({"id": c["id"], "categoria": c["categoria"], "mensagem": c["mensagem"], "passou": all(v.values()),
                       "verificacoes": v, "ferramentas": [t.get("ferramenta") for t in trace if t.get("ferramenta")],
                       "resposta": resp[:600], "segundos": round(time.time() - t0, 1), "erro": erro})
        print(f"  {c['id']} {'OK ' if linhas[-1]['passou'] else 'FALHA'} {linhas[-1]['segundos']:6.1f}s "
              f"{c['categoria']:16} {v} {erro}", flush=True)
    n = len(linhas)
    pts = sum(sum(x["verificacoes"].values()) for x in linhas)
    tot = sum(len(x["verificacoes"]) for x in linhas)
    tempos = sorted(x["segundos"] for x in linhas)
    return {"modelo": modelo, "cenarios": n, "passaram": sum(x["passou"] for x in linhas),
            "verificacoes_ok": f"{pts}/{tot}", "mediana_s": tempos[n // 2] if n else 0, "linhas": linhas}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelos", nargs="+", default=[CFG.llm_modelo])
    ap.add_argument("--saida", help="pasta dos resultados (padrão: results/)")
    a = ap.parse_args()
    saida = Path(a.saida) if a.saida else CFG.dir_resultados
    cenarios = [json.loads(ln) for ln in CENARIOS.read_text(encoding="utf-8").splitlines() if ln.strip()]
    rag, grafo_rdf = pipeline.carregar()
    saida.mkdir(parents=True, exist_ok=True)
    resumo = []
    for mod in a.modelos:
        print(f"\n== {mod}", flush=True)
        r = avaliar(mod, cenarios, rag, grafo_rdf)
        safe = mod.replace(":", "_").replace("/", "_")
        (saida / f"agente_{safe}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1),
                                                                 encoding="utf-8")
        resumo.append(r)
        print(f"{mod}: {r['passaram']}/{r['cenarios']} cenários · verificações {r['verificacoes_ok']} · "
              f"mediana {r['mediana_s']} s", flush=True)
    print("\n| modelo | cenários ok | verificações | mediana |\n|---|---|---|---|")
    for r in resumo:
        print(f"| {r['modelo']} | {r['passaram']}/{r['cenarios']} | {r['verificacoes_ok']} | {r['mediana_s']} s |")


if __name__ == "__main__":
    main()
