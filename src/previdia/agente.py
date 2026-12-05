"""Modo agente (herdado do LegIA0ff): LangGraph com ferramentas, skills, memória com resumo e citação pelo sistema.

  START -> entrada (guardrail + máscara de PII)
             ├─ bloqueado ............................................ -> saida
             ├─ "resuma a conversa" ............ -> resumir_conversa -> END
             └─ memoria (compacta o histórico antigo num resumo) -> responder <-> ferramentas -> saida -> END

Ferramentas (lógica em ferramentas.py, a mesma do servidor MCP):
  consultar_normas(consulta)          busca híbrida no índice (FAISS + BM25 + ontologia)
  historico_artigo(norma_id, artigo)  alterações/revogações registradas na ontologia, com evidência literal
  relacoes_norma(norma_id)            quem regulamenta, altera ou cita a norma
  resumir_trecho(texto)               skill: resume um trecho recuperado em até 3 tópicos
  buscar_web / buscar_url             opcionais (web.py): só com SIGILO=publico e AGENTE_WEB=true
Skills fora das ferramentas: filtro de prompt (guardrail_entrada, no nó entrada) e resumo da conversa (nó próprio,
acionado por "resuma a conversa", "o que discutimos"...).

Memória: checkpointer por thread_id. Quando as mensagens anteriores ao turno passam de max_msgs, as mais antigas
são resumidas em `resumo` e removidas do estado; o resumo entra no prompt como contexto (nunca como fonte).
O agente exige modelo com capacidade "tools" (conferir com LLMLocal.info()).
"""
from __future__ import annotations

import re
from typing import Annotated, TypedDict

from . import ferramentas as F
from .indice import tokenizar
from .rag import AVISO_VIGENCIA, NAO_ENCONTREI, guardrail_entrada

try:  # dependências opcionais (modo agente)
    from langchain_core.messages import AnyMessage
    from langgraph.graph.message import add_messages

    class Estado(TypedDict, total=False):
        messages: Annotated[list[AnyMessage], add_messages]
        bloqueado: str
        resumo: str
        truncada: bool
        ferramentas: list
        artefatos: list
except ImportError:  # pragma: no cover
    Estado = None

MAX_CONSULTAS = 3
MAX_MSGS = 10
SEM_RESPOSTA = "⚠️ Não foi possível gerar uma resposta. Tente reformular a pergunta."
AVISO_WEB = "⚠️ Fonte da web, fora do acervo oficial: confira no Planalto/DOU antes de usar."

RX_RESUMO_CHAT = re.compile(r"\bresum\w*\s+(?:(?:a|o|da|do|essa|esta|nossa|toda|toda a)\s+)*(?:conversa|chat)\b|"
                            r"\bo que (?:n[óo]s )?(?:discutimos|conversamos|falamos)\b", re.IGNORECASE)
RX_FONTE_MODELO = re.compile(r"^\s*[*_]*\s*fontes?\s*(?:\(web\))?\s*[*_]*\s*:.*$", re.IGNORECASE | re.MULTILINE)
SAUDACOES = {"oi", "ola", "olá", "bom dia", "boa tarde", "boa noite", "obrigado", "obrigada", "valeu", "tudo bem",
             "tchau", "ate logo", "até logo"}

PROMPT_AGENTE = """Você é o PrevidIA, assistente de normativos do INSS. Responda em português, até 5 frases.
- Para QUALQUER pergunta sobre benefícios, requisitos, prazos ou regras: chame consultar_normas antes de responder.
  Se o resultado não responder, reformule com sinônimos e consulte de novo (no máximo 3 vezes).
- Perguntas sobre vigência, alteração ou revogação de um artigo: use historico_artigo.
- Pergunta sobre a regra de uma época passada (ex.: "em 2016", "antes da IN 128"): consultar_normas com
  historico=true; trecho marcado REVOGADA é regra antiga — diga isso na resposta.
- Perguntas sobre como as normas se relacionam: use relacoes_norma.
- Ao falar de alteração ou revogação, seja específico: diga QUAIS dispositivos (art., §, inciso) foram alterados
  ou revogados e se a revogação é PARCIAL (só esses dispositivos) ou INTEGRAL (a norma toda). Nunca escreva só
  "revoga" sem dizer o alcance, como vier da ferramenta.
- Pedido de resumo de um trecho ou artigo: consultar_normas e depois resumir_trecho com o texto recuperado.
- Use SOMENTE o que as ferramentas devolveram NESTE turno. Nunca invente artigo, número, prazo ou data.
- O resumo da conversa é só contexto: não é fonte; consulte de novo para afirmar algo.
- Se uma ferramenta der erro ou vier vazia, diga que não encontrou; não preencha lacunas.
- Não escreva a fonte: o sistema anexa. Sem evidência, responda exatamente: NAO_ENCONTREI
- Saudações: 1 frase, sem ferramenta."""

PROMPT_WEB = """- Só se consultar_normas não achar nada: buscar_web com 2 a 4 palavras-chave; para ler uma página
  citada (ou URL dada pelo usuário), buscar_url. Snippets da web não são confirmação: diga que é fonte não oficial."""

PROMPT_FORCAR = "\nATENÇÃO: você DEVE chamar consultar_normas agora, antes de responder."

PROMPT_RESUMIR_TRECHO = ("Resuma o trecho abaixo em até 3 tópicos curtos (no máximo 20 palavras cada), começando "
                         "cada um com '- '. Use só o que está no trecho; não acrescente número, prazo ou artigo que "
                         "não esteja nele. Responda SOMENTE com os tópicos.\n\nTRECHO:\n{texto}")

PROMPT_RESUMIR_CONVERSA = ("Resuma em até 5 tópicos curtos (no máximo 20 palavras cada, começando com '- ') o que "
                           "o usuário perguntou e o que foi respondido nesta conversa. Não acrescente informação "
                           "nova. Responda SOMENTE com os tópicos.\n\n{resumo}HISTÓRICO:\n{historico}")

PROMPT_COMPACTAR = ("Atualize o resumo da conversa em até 6 tópicos curtos ('- '), mantendo os temas, as normas e "
                    "os artigos já citados e as perguntas pendentes. Não acrescente informação nova. Responda "
                    "SOMENTE com os tópicos.\n\n{resumo}MENSAGENS A INCORPORAR:\n{historico}")


# ---------------------------------------------------------------- utilitários (sem LangChain no import)
def _texto(resposta) -> str:
    return str(getattr(resposta, "content", resposta)).strip()


def eh_saudacao(texto: str) -> bool:
    t = re.sub(r"[^\w\s]", " ", texto.lower()).strip()
    return len(t.split()) <= 4 and any(re.search(rf"\b{s}\b", t) for s in SAUDACOES)


def pede_resumo_chat(texto: str) -> bool:
    return bool(RX_RESUMO_CHAT.search(texto or ""))


# ---------------------------------------------------------------- ferramentas e skills
def criar_ferramentas(buscador, grafo=None, k: int = 4, modelo=None, web: bool | None = None):
    """Ferramentas do agente. `modelo` habilita a skill resumir_trecho; `web=None` segue CFG.web_liberada."""
    from langchain_core.tools import tool

    @tool(response_format="content_and_artifact")
    def consultar_normas(consulta: str, historico: bool = False):
        """Busca trechos (artigos) nos normativos do INSS e da Previdência: leis, decretos, IN 128, EC 103.
        Use frases curtas com termos técnicos (ex.: 'carência aposentadoria por idade').
        historico=true inclui normas REVOGADAS (ex.: IN 77/2015) para perguntas sobre a regra de uma época passada."""
        return F.consultar_normas(buscador, consulta, k, historico=True if historico else None)

    @tool
    def historico_artigo(norma_id: str, artigo: str) -> str:
        """Alterações, inclusões e revogações registradas para um artigo (ex.: norma_id='LEI-8213-1991', artigo='25').
        Mostra a evidência literal. Sempre recomende confirmar a vigência no texto oficial."""
        return F.historico_artigo(grafo, norma_id, artigo)

    @tool
    def relacoes_norma(norma_id: str) -> str:
        """Relações de uma norma (regulamenta, altera, revoga, inclui, cita) extraídas com evidência literal.
        Cada linha diz o alcance (revogação PARCIAL x INTEGRAL) e quais dispositivos foram afetados."""
        return F.relacoes_norma(grafo, norma_id)

    lista = [consultar_normas, historico_artigo, relacoes_norma]
    if modelo is not None:
        lista.append(criar_skill_resumir_trecho(modelo))
    if web is None:
        from .config import CFG
        web = CFG.web_liberada
    if web:
        lista += criar_ferramentas_web()
    return lista


def criar_skill_resumir_trecho(modelo):
    from langchain_core.tools import tool

    @tool
    def resumir_trecho(texto: str) -> str:
        """Resume um trecho normativo (devolvido por consultar_normas) em até 3 tópicos objetivos.
        Use quando o usuário pedir resumo de um artigo/trecho ou quando o trecho for longo demais."""
        if not texto.strip():
            return "Trecho vazio: consulte a base antes de resumir."
        return _texto(modelo.invoke(PROMPT_RESUMIR_TRECHO.format(texto=texto[:2500])))

    return resumir_trecho


def criar_ferramentas_web(buscar_fn=None, baixar_fn=None):
    from langchain_core.tools import tool

    from . import web

    @tool(response_format="content_and_artifact")
    def buscar_web(consulta: str):
        """Busca na web (DuckDuckGo) quando o acervo não tem a resposta. Use 2 a 4 palavras-chave.
        Devolve só snippets: não são texto oficial."""
        return web.buscar_web(consulta, buscar_fn=buscar_fn)

    @tool(response_format="content_and_artifact")
    def buscar_url(url: str):
        """Lê o texto de uma página pública (ex.: DOU, Planalto). Só http/https para endereço público."""
        return web.buscar_url(url, baixar_fn=baixar_fn)

    return [buscar_web, buscar_url]


def criar_modelo(modelo: str, url: str, temperatura: float = 0.1, max_tokens: int = 400):
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=modelo, base_url=url.rstrip("/").removesuffix("/v1") + "/v1", api_key="ollama",
                      temperature=temperatura, max_tokens=max_tokens, timeout=300)


RX_ART_CITADO = re.compile(r"\barts?\.?\s*(\d+[º°]?(?:-[A-Z])?)(?:\s*(?:a|e|,)\s*(\d+[º°]?(?:-[A-Z])?))?",
                           re.IGNORECASE)


def citadas(resposta: str, artefatos: list[dict], max_n: int = 3) -> list[dict]:
    """Trechos que a resposta cita: artigos mencionados no texto ("art. 25", "arts. 201 a 205"), na ordem da
    busca; sem menção, o de maior sobreposição de palavras. Antes só o de maior sobreposição entrava, e a fonte
    podia divergir do artigo citado na resposta."""
    if not artefatos:
        return []
    # material orientativo não é fonte (D-50): no lugar dele, os artigos de norma que ele cita
    normas = [n for a in artefatos for n in ([a] if not a.get("orientativo") else a.get("normas") or [])]
    if normas:
        artefatos = normas
    nums = set()
    for m in RX_ART_CITADO.finditer(resposta or ""):
        a, b = (x.rstrip("º°").upper() if x else None for x in m.groups())
        nums.add(a)
        if b and a.isdigit() and b.isdigit() and 0 < int(b) - int(a) <= 20 and " a " in m.group(0).lower():
            nums.update(str(n) for n in range(int(a), int(b) + 1))
        elif b:
            nums.add(b)
    escolhidos, vistos = [], set()
    for a in artefatos:
        if str(a.get("artigo") or "").upper() in nums and a["rotulo"] not in vistos:
            vistos.add(a["rotulo"])
            escolhidos.append(a)
    if escolhidos:
        return escolhidos[:max_n]
    alvo = set(tokenizar(resposta))
    return [max(artefatos, key=lambda a: len(alvo & set(tokenizar(a["texto"]))))]


def _fonte(resposta: str, artefatos: list[dict]) -> str:
    if not artefatos:
        return ""
    fontes = citadas(resposta, artefatos)
    melhor = fontes[0]
    if len(fontes) > 1 and all(f.get("origem") != "web" and f.get("vigente", True) for f in fontes):
        aviso = f"\n\n{AVISO_VIGENCIA}" if any(f.get("alterado") for f in fontes) else ""
        return "\n\nFontes: " + "; ".join(f["rotulo"] for f in fontes) + aviso
    if melhor.get("origem") == "web":
        return f"\n\nFonte (web): {melhor['rotulo']}\n\n{AVISO_WEB}"
    if not melhor.get("vigente", True):
        from .vigencia import aviso_revogada
        return f"\n\nFonte: {melhor['rotulo']}\n\n{aviso_revogada(melhor)}"
    aviso = f"\n\n{AVISO_VIGENCIA}" if melhor.get("alterado") else ""
    return f"\n\nFonte: {melhor['rotulo']}{aviso}"


def guardrail_saida(texto: str) -> str:
    """Remove a linha de fonte que o modelo escreveu (só o sistema cita, D-08); vazia/curta demais ou com
    NAO_ENCONTREI vira mensagem padrão."""
    t = RX_FONTE_MODELO.sub("", texto or "").strip()
    if "NAO_ENCONTREI" in t.upper().replace("Ã", "A"):
        return NAO_ENCONTREI
    return t if len(t) >= 10 else SEM_RESPOSTA


# ---------------------------------------------------------------- grafo
def criar_grafo(modelo, ferramentas: list, checkpointer=None, max_msgs: int = MAX_MSGS,
                max_consultas: int = MAX_CONSULTAS):
    from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.prebuilt import ToolNode

    nomes = {f.name for f in ferramentas}
    com_tools = modelo.bind_tools(ferramentas) if ferramentas else modelo
    prompt = PROMPT_AGENTE + ("\n" + PROMPT_WEB if "buscar_web" in nomes else "")

    def inicio_turno(msgs) -> int:
        return max((j for j, m in enumerate(msgs) if isinstance(m, HumanMessage)), default=0)

    def conversacional(m) -> bool:
        return isinstance(m, HumanMessage) or (isinstance(m, AIMessage) and not m.tool_calls)

    def formatar(msgs, max_car: int = 400) -> str:
        return "\n".join(f"{'Usuário' if isinstance(m, HumanMessage) else 'Assistente'}: {_texto(m)[:max_car]}"
                         for m in msgs if conversacional(m) and _texto(m))

    def bloco_resumo(e) -> str:
        return f"RESUMO ANTERIOR:\n{e['resumo']}\n\n" if e.get("resumo") else ""

    def entrada(e):
        msg = e["messages"][-1]
        p, bloqueio, pii = guardrail_entrada(str(msg.content))
        out = {"bloqueado": bloqueio, "truncada": False, "ferramentas": []}
        if pii and not bloqueio:  # a mensagem guardada (e o chat salvo) fica sem o dado pessoal
            out["messages"] = [HumanMessage(content=p, id=msg.id)]
        return out

    def rota_entrada(e):
        if e.get("bloqueado"):
            return "saida"
        return "resumir_conversa" if pede_resumo_chat(str(e["messages"][-1].content)) else "memoria"

    def memoria(e):
        msgs = e["messages"]
        i = inicio_turno(msgs)
        anteriores = [m for m in msgs[:i] if conversacional(m)]
        if len(anteriores) <= max_msgs:
            return {}
        manter = anteriores[-max(max_msgs // 2, 2):]
        corte = next(j for j, m in enumerate(msgs) if m is manter[0])
        velhas = msgs[:corte]
        try:
            resumo = _texto(modelo.invoke(PROMPT_COMPACTAR.format(resumo=bloco_resumo(e), historico=formatar(velhas))))
        except Exception:  # sem resumo novo, mantém o anterior e corta mesmo assim (o contexto não pode crescer)
            resumo = e.get("resumo", "")
        return {"resumo": resumo, "messages": [RemoveMessage(id=m.id) for m in velhas if m.id]}

    def resumir_conversa(e):
        msgs = e["messages"]
        hist = formatar(msgs[:inicio_turno(msgs)])
        if not hist and not e.get("resumo"):
            return {"messages": [AIMessage("Ainda não há conversa para resumir.")], "artefatos": []}
        r = _texto(modelo.invoke(PROMPT_RESUMIR_CONVERSA.format(resumo=bloco_resumo(e), historico=hist)))
        return {"messages": [AIMessage(guardrail_saida(r))], "ferramentas": [{"ferramenta": "resumir_conversa"}],
                "artefatos": []}

    def responder(e):
        msgs = e["messages"]
        i = inicio_turno(msgs)
        turno = msgs[i:]
        n = sum(isinstance(m, ToolMessage) for m in turno)
        usar = com_tools if n < max_consultas else modelo
        historico = [m for m in msgs[:i] if conversacional(m)][-max_msgs:]
        contexto = [SystemMessage(f"Resumo da conversa anterior (contexto, não é fonte):\n{e['resumo']}")] \
            if e.get("resumo") else []
        base = contexto + historico + turno
        r = usar.invoke([SystemMessage(prompt)] + base)
        # mínimo de 1 consulta: pergunta de conteúdo respondida "de memória" é refeita com a ordem explícita
        if (n == 0 and not getattr(r, "tool_calls", None) and "consultar_normas" in nomes
                and not eh_saudacao(_texto(msgs[i]))):
            r2 = com_tools.invoke([SystemMessage(prompt + PROMPT_FORCAR)] + base)
            if getattr(r2, "tool_calls", None):
                r = r2
        return {"messages": [r]}

    def saida(e):
        msgs = e["messages"]
        turno = msgs[inicio_turno(msgs):]
        status = {m.tool_call_id: getattr(m, "status", "success") for m in turno if isinstance(m, ToolMessage)}
        chamadas = [{"ferramenta": c["name"], "args": c["args"], "status": status.get(c["id"], "?")}
                    for m in turno if isinstance(m, AIMessage) for c in m.tool_calls]
        if e.get("bloqueado"):
            return {"messages": [AIMessage(f"Não posso processar: {e['bloqueado']}.")], "ferramentas": chamadas,
                    "artefatos": []}
        ult = msgs[-1]
        meta = getattr(ult, "response_metadata", None) or {}
        truncada = meta.get("finish_reason") == "length"
        texto = guardrail_saida(_texto(ult))
        artef = [a for m in turno if isinstance(m, ToolMessage) and m.status != "error" for a in (m.artifact or [])]
        if texto not in (NAO_ENCONTREI, SEM_RESPOSTA) and artef:
            texto += _fonte(texto, artef)
        if truncada:
            texto += "\n\n⚠️ Resposta cortada pelo limite de tokens (aumente num_predict)."
        return {"messages": [AIMessage(content=texto, id=ult.id, response_metadata=meta)],
                "ferramentas": chamadas, "truncada": truncada, "artefatos": artef}

    g = StateGraph(Estado)
    g.add_node("entrada", entrada)
    g.add_node("memoria", memoria)
    g.add_node("resumir_conversa", resumir_conversa)
    g.add_node("responder", responder)
    g.add_node("saida", saida)
    g.add_edge(START, "entrada")
    g.add_conditional_edges("entrada", rota_entrada, ["saida", "resumir_conversa", "memoria"])
    g.add_edge("memoria", "responder")
    g.add_edge("resumir_conversa", END)
    if ferramentas:
        g.add_node("ferramentas", ToolNode(ferramentas, handle_tool_errors=True))
        g.add_conditional_edges("responder",
                                lambda e: "ferramentas" if getattr(e["messages"][-1], "tool_calls", None) else "saida",
                                ["ferramentas", "saida"])
        g.add_edge("ferramentas", "responder")
    else:
        g.add_edge("responder", "saida")
    g.add_edge("saida", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


# ---------------------------------------------------------------- uso
def _cfg(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def conversar(grafo, texto: str, thread_id: str) -> tuple[str, list[dict]]:
    """Devolve (resposta, trace do turno: chamadas com status + prévia dos resultados)."""
    from langchain_core.messages import HumanMessage, ToolMessage

    out = grafo.invoke({"messages": [HumanMessage(texto)]}, _cfg(thread_id))
    msgs = out["messages"]
    i = max(j for j, m in enumerate(msgs) if isinstance(m, HumanMessage))
    trace = list(out.get("ferramentas") or [])
    trace += [{"resultado": str(m.content)[:300], "status": m.status} for m in msgs[i:] if isinstance(m, ToolMessage)]
    if out.get("resumo"):
        trace.append({"memoria": "histórico antigo resumido", "resumo": out["resumo"][:300]})
    return str(msgs[-1].content), trace


def conversar_detalhado(grafo, texto: str, thread_id: str) -> dict:
    """Para a interface única: resposta + detalhes do turno (ferramentas chamadas, trechos usados, fontes citadas,
    tempo)."""
    import time

    t0 = time.time()
    resposta, trace = conversar(grafo, texto, thread_id)
    st = grafo.get_state(_cfg(thread_id)).values
    artef = st.get("artefatos") or []
    return {"resposta": resposta, "segundos": round(time.time() - t0, 1), "trace": trace,
            "ferramentas": [c for c in trace if "ferramenta" in c], "trechos": artef,
            "citadas": [a["rotulo"] for a in citadas(resposta, artef)] if artef else [],
            "apoio": [a["rotulo"] for a in artef if a.get("orientativo")]}


def exportar(grafo, thread_id: str) -> dict:
    """Estado salvável da conversa: mensagens visíveis (usuário + resposta final) e o resumo da memória."""
    from langchain_core.messages import AIMessage, HumanMessage

    v = grafo.get_state(_cfg(thread_id)).values
    msgs = [{"role": "user" if isinstance(m, HumanMessage) else "assistant", "content": str(m.content)}
            for m in v.get("messages", [])
            if isinstance(m, HumanMessage) or (isinstance(m, AIMessage) and not m.tool_calls)]
    return {"mensagens": msgs, "resumo": v.get("resumo", "")}


def restaurar(grafo, thread_id: str, mensagens: list[dict], resumo: str = "") -> None:
    """Recarrega uma conversa salva numa thread nova (o checkpointer em memória some ao reiniciar o app)."""
    from langchain_core.messages import AIMessage, HumanMessage

    from previdia.chats import normalizar
    msgs = [HumanMessage(m["content"]) if m["role"] == "user" else AIMessage(m["content"])
            for m in normalizar(mensagens)]
    if msgs or resumo:
        grafo.update_state(_cfg(thread_id), {"messages": msgs, "resumo": resumo}, as_node="saida")
