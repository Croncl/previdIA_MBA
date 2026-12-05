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


def _artefato(c, max_car: int = MAX_CAR) -> dict:
    return {"rotulo": c.rotulo(), "norma_id": c.norma_id, "artigo": c.artigo,
            "texto": c.texto[:max_car], "alterado": bool(c.notas), "origem": "corpus",
            "vigente": getattr(c, "vigente", True), "revogada_por": getattr(c, "revogada_por", ""),
            "vigencia_fim": getattr(c, "vigencia_fim", "")}


def consultar_normas(buscador, consulta: str, k: int = 4, max_car: int = MAX_CAR,
                     historico: bool | None = None) -> tuple[str, list[dict]]:
    """historico: True inclui normas revogadas; None decide pela consulta (vigencia.pede_historico).
    Material orientativo (perguntas e respostas, guias) vai marcado como apoio, com os artigos de norma que ele cita
    no artefato (`normas`): a fonte anexada é sempre a norma (D-50)."""
    from .orientativo import orientativo
    from .rag import ENTENDIMENTOS

    res = buscador.buscar(consulta, k, historico=historico)
    if not res:
        return "Nenhum trecho encontrado.", []
    blocos, art = [], []
    for i, r in enumerate(res, 1):
        c, a = r.chunk, _artefato(r.chunk, max_car)
        marca = _marca(c)
        if c.tipo in ENTENDIMENTOS:  # nota técnica/parecer: guarda os artigos que transcreve (D-67)
            a.update(entendimento=True, normas=[_artefato(n, max_car) for n in buscador.normas_da_orientacao(c, 5)])
        if orientativo(c.tipo):
            normas = buscador.normas_da_orientacao(c)
            a.update(orientativo=True, normas=[_artefato(n, max_car) for n in normas])
            marca += " [ORIENTAÇÃO: apoio, não é norma" + (
                f"; normas citadas: {', '.join(n.rotulo() for n in normas)}]" if normas else "]")
        blocos.append(f"[{i}] {c.rotulo()}{marca}\n{c.texto[:max_car]}")
        art.append(a)
    return "\n\n".join(blocos), art


def historico_artigo(grafo, norma_id: str, artigo: str) -> str:
    if grafo is None:
        return "Ontologia não carregada."
    from . import ontologia

    artigo = str(artigo).strip().removeprefix("art.").removeprefix("art").strip()
    h = ontologia.historico_dispositivo(grafo, f"{norma_id.strip()}#art{artigo}")
    if not h:
        return f"Nenhuma alteração registrada para {norma_id}, art. {artigo} (isso não garante vigência)."
    return "\n".join(f"- {x['dispositivo'] or 'dispositivo não identificado'}: {x['tipo']} por {x['norma']} — "
                     f"{x['evidencia']}" for x in h[:15])


def relacoes_norma(grafo, norma_id: str) -> str:
    if grafo is None:
        return "Ontologia não carregada."
    from rdflib.namespace import RDFS

    from . import ontologia

    rotulo = str(grafo.value(ontologia.RES[f"norma/{norma_id.strip()}"], RDFS.label) or norma_id)
    rel = [r for r in ontologia.relacoes_entre_normas(grafo) if rotulo in (r["origem"], r["destino"])]
    # frase precisa: "revoga PARCIALMENTE ... : art. 3, § 1º" x "revoga INTEGRALMENTE" (nunca só "revoga")
    return "\n".join(f"- {r['descricao']}" for r in rel[:20]) or "Nenhuma relação registrada."
