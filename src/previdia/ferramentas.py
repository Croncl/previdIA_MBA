"""Lógica das ferramentas, sem dependência de LangChain nem de MCP.

O agente LangGraph (agente.py) e o servidor MCP (mcp_servidor.py) chamam estas mesmas funções, então o
resultado é idêntico nos dois caminhos. Cada consulta devolve (texto para o modelo, artefatos estruturados):
o texto vai para o LLM; os artefatos ficam com o sistema, que anexa a fonte (D-08).
"""
from __future__ import annotations

MAX_CAR = 900


def _marca(c) -> str:
    return "" if getattr(c, "vigente", True) else \
        f" [REVOGADA{' pela ' + c.revogada_por if c.revogada_por else ''}: regra da época]"


def consultar_normas(buscador, consulta: str, k: int = 4, max_car: int = MAX_CAR,
                     historico: bool | None = None) -> tuple[str, list[dict]]:
    """historico: True inclui normas revogadas; None decide pela consulta (vigencia.pede_historico)."""
    res = buscador.buscar(consulta, k, historico=historico)
    if not res:
        return "Nenhum trecho encontrado.", []
    txt = "\n\n".join(f"[{i}] {r.chunk.rotulo()}{_marca(r.chunk)}\n{r.chunk.texto[:max_car]}"
                       for i, r in enumerate(res, 1))
    art = [{"rotulo": r.chunk.rotulo(), "norma_id": r.chunk.norma_id, "artigo": r.chunk.artigo,
            "texto": r.chunk.texto[:max_car], "alterado": bool(r.chunk.notas), "origem": "corpus",
            "vigente": getattr(r.chunk, "vigente", True), "revogada_por": getattr(r.chunk, "revogada_por", ""),
            "vigencia_fim": getattr(r.chunk, "vigencia_fim", "")} for r in res]
    return txt, art


def historico_artigo(grafo, norma_id: str, artigo: str) -> str:
    if grafo is None:
        return "Ontologia não carregada."
    from . import ontologia

    artigo = str(artigo).strip().removeprefix("art.").removeprefix("art").strip()
    h = ontologia.historico_dispositivo(grafo, f"{norma_id.strip()}#art{artigo}")
    if not h:
        return f"Nenhuma alteração registrada para {norma_id}, art. {artigo} (isso não garante vigência)."
    return "\n".join(f"- {x['tipo']} por {x['norma']}: {x['evidencia']}" for x in h[:12])


def relacoes_norma(grafo, norma_id: str) -> str:
    if grafo is None:
        return "Ontologia não carregada."
    from rdflib.namespace import RDFS

    from . import ontologia

    rotulo = str(grafo.value(ontologia.RES[f"norma/{norma_id.strip()}"], RDFS.label) or norma_id)
    rel = [r for r in ontologia.relacoes_entre_normas(grafo) if rotulo in (r["origem"], r["destino"])]
    return "\n".join(f"- {r['origem']} {r['tipo']} {r['destino']} ({r['n']} dispositivos)"
                     for r in rel[:20]) or "Nenhuma relação registrada."
