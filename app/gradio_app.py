"""Interface local (Gradio). Aba principal "Perguntar": um chat só (o agente com o modelo padrão), com um quadro de
detalhes (fontes citadas, ferramentas usadas, trechos e tempo). "Avançado (equipe)": Consulta RAG com parâmetros ·
Agente (teste de modelos) · Ontologia (grafo interativo) · Avaliação · Ingestão · Sobre/Riscos.

Uso:  python app/gradio_app.py      (http://127.0.0.1:7860)   |   no container: http://localhost:7860
"""
from __future__ import annotations

import html
import json
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import gradio as gr  # noqa: E402

from previdia import chats, corpus, ingestao, ontologia, pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402
from previdia.llm import LLMLocal  # noqa: E402

RAG_, GRAFO = pipeline.carregar()
LLM_PADRAO = LLMLocal()
ONLINE = LLM_PADRAO.disponivel()
MODELOS = [m["nome"] for m in LLM_PADRAO.modelos() if not LLMLocal.eh_embedding(m)] if ONLINE else []
MODELOS = MODELOS or [CFG.llm_modelo]
IMG = CFG.dir_resultados / "img"
GR6 = int(gr.__version__.split(".")[0]) >= 6  # Gradio 6: theme vai no launch() e o Chatbot já usa "messages"
TEMA = gr.themes.Soft()

# Acessibilidade (aba "Acessibilidade"): tudo no navegador, guardado no localStorage de quem usa.
A11Y_CSS = """
.gradio-container { zoom: var(--a11y-zoom, 1); }
html.a11y-contraste, html.a11y-contraste body, html.a11y-contraste .gradio-container {
  --body-background-fill: #000; --background-fill-primary: #000; --background-fill-secondary: #111;
  --block-background-fill: #000; --input-background-fill: #000; --body-text-color: #fff;
  --block-label-text-color: #fff; --block-title-text-color: #fff; --body-text-color-subdued: #eee;
  --border-color-primary: #fff; --block-border-color: #fff; --input-border-color: #fff;
  --link-text-color: #ff0; --link-text-color-hover: #ff0; --link-text-color-visited: #ff0;
  --button-primary-background-fill: #ff0; --button-primary-text-color: #000;
  --button-secondary-background-fill: #000; --button-secondary-text-color: #fff;
  --button-secondary-border-color: #fff; --color-accent: #ff0;
  background: #000 !important; color: #fff !important;
}
html.a11y-contraste .message, html.a11y-contraste .prose, html.a11y-contraste .prose * { color: #fff !important; }
html.a11y-contraste .message { background: #111 !important; border: 1px solid #fff !important; }
html.a11y-leitura .gradio-container, html.a11y-leitura .gradio-container * {
  font-family: Verdana, Tahoma, "Segoe UI", sans-serif !important;
  letter-spacing: .04em; word-spacing: .12em; line-height: 1.7 !important;
}
html.a11y-links a { text-decoration: underline !important; text-underline-offset: 3px; }
html.a11y-foco *:focus-visible { outline: 4px solid #ff8c00 !important; outline-offset: 2px !important; }
html.a11y-movimento *, html.a11y-movimento *::before, html.a11y-movimento *::after {
  animation: none !important; transition: none !important; scroll-behavior: auto !important;
}
"""
A11Y_HEAD = """<script>
window.a11yAplicar = function (p) {
  const h = document.documentElement;
  h.style.setProperty('--a11y-zoom', (p.zoom || 100) / 100);
  for (const c of ['contraste', 'leitura', 'links', 'foco', 'movimento']) h.classList.toggle('a11y-' + c, !!p[c]);
  try { localStorage.setItem('previdia-a11y', JSON.stringify(p)); } catch (e) {}
};
window.a11yLer = function () {
  try { return JSON.parse(localStorage.getItem('previdia-a11y')) || {}; } catch (e) { return {}; }
};
window.a11yAplicar(window.a11yLer());
</script>"""
A11Y_PADRAO = {"zoom": 100, "contraste": False, "leitura": False, "links": False, "foco": True, "movimento": False}
# js dos eventos: recebe os valores dos controles na ordem [zoom, contraste, leitura, links, foco, movimento]
A11Y_JS_MUDAR = """(zoom, contraste, leitura, links, foco, movimento) => {
  window.a11yAplicar({zoom, contraste, leitura, links, foco, movimento});
  return [zoom, contraste, leitura, links, foco, movimento];
}"""
A11Y_JS_CARREGAR = f"""() => {{
  const p = Object.assign({json.dumps(A11Y_PADRAO)}, window.a11yLer ? window.a11yLer() : {{}});
  if (window.a11yAplicar) window.a11yAplicar(p);
  return [p.zoom, p.contraste, p.leitura, p.links, p.foco, p.movimento];
}}"""
A11Y_JS_RESTAURAR = f"""() => {{
  const p = {json.dumps(A11Y_PADRAO)};
  window.a11yAplicar(p);
  return [p.zoom, p.contraste, p.leitura, p.links, p.foco, p.movimento];
}}"""
ESTILO = {"css": A11Y_CSS, "head": A11Y_HEAD}  # Gradio 6: vão no launch(); antes, no Blocks()

SOBRE = f"""
### PrevidIA — consulta fundamentada a normativos do INSS (protótipo acadêmico)
* **Tudo local**: LLM no Ollama (`{CFG.llm_url}`), embeddings `{RAG_.buscador.cod.nome}`, índice FAISS
  ({RAG_.buscador.indice.ntotal} trechos) + BM25 + ontologia RDF. Nenhum dado sai da máquina (`SIGILO={CFG.sigilo}`).
* **Fonte da verdade = acervo indexado.** A citação é anexada pelo sistema; sem evidência o assistente se abstém.
* **Não é parecer jurídico** nem decisão administrativa. Vigência e redação devem ser conferidas no Planalto/DOU.
* **LGPD**: CPF, NIT, NB e e-mail digitados são mascarados antes da busca; não informe dados de segurados.
* Limitações conhecidas: corpus parcial (não inclui todas as portarias e ofícios), gabarito pequeno e revisado por
  amostragem, modelos pequenos podem errar a síntese mesmo com o trecho certo (ver aba Avaliação).
"""


# ---------------------------------------------------------------- RAG
def consultar(pergunta, modelo, k, temperatura, max_tokens, estilo, modo, usar_limiar, revogadas=False):
    RAG_.llm = LLMLocal(modelo) if ONLINE else None
    RAG_.estilo, RAG_.modo_busca = estilo, modo
    limiar_salvo = RAG_.limiar
    if not usar_limiar:
        RAG_.limiar = 0.0
    try:
        hist = True if revogadas else None  # None = automático: só se a pergunta indicar época passada
        r = RAG_.responder(pergunta, k=int(k), historico=hist, temperature=float(temperatura),
                           num_predict=int(max_tokens)) if RAG_.llm else RAG_.responder(pergunta, k=int(k),
                                                                                       historico=hist)
    except Exception as e:
        return f"**Erro ao chamar o LLM:** {e}", "", ""
    finally:
        RAG_.limiar = limiar_salvo
    aviso = "" if ONLINE else "\n\n> Ollama offline: exibindo só o trecho mais relevante (modo recuperação)."
    trechos = "\n\n".join(
        f"**[{t['rank']}] {t['rotulo']}** · {t.get('hierarquia') or ''} · origem {t['origem']}\n\n"
        f"> {t['texto'][:700].replace(chr(10), ' ')}" for t in r.trechos)
    met = (f"modelo **{r.modelo or '-'}** · total **{r.segundos} s** (busca {r.seg_busca} s, LLM {r.seg_llm} s) · "
           f"similaridade máx. {r.sim_max} · limiar {RAG_.limiar if usar_limiar else 0:.3f} · "
           f"JSON válido: {r.json_valido} · tokens {r.tokens_saida}"
           + (f" · PII mascarada: {r.pii_mascarada}" if r.pii_mascarada else "")
           + (f"\n\nAbstenção: {r.motivo_abstencao}" if r.motivo_abstencao else ""))
    return r.texto_final() + aviso, trechos, met


# ---------------------------------------------------------------- agente (conversas salvas em data/historico_chats)
def _grafo_agente(modelo):
    from previdia import agente
    llm = agente.criar_modelo(modelo, CFG.llm_url)
    return agente.criar_grafo(llm, agente.criar_ferramentas(RAG_.buscador, GRAFO, modelo=llm),
                              max_msgs=CFG.agente_max_msgs)


def _opcoes_chats():
    return [(f"{c['titulo']} · {c['atualizado'][:16].replace('T', ' ')}", c["id"]) for c in chats.listar(CFG.dir_chats)]


def _sessao(modelo, hist=None, resumo="", chat_id=None):
    """Grafo + thread nova; se houver histórico, recarrega no checkpointer (as últimas mensagens + o resumo)."""
    from previdia import agente
    e = {"modelo": modelo, "grafo": _grafo_agente(modelo), "thread": uuid.uuid4().hex, "chat_id": chat_id,
         "resumo": resumo}
    if hist:
        agente.restaurar(e["grafo"], e["thread"], hist[-CFG.agente_max_msgs:], resumo)
    return e


def _salvar(hist, estado):
    if hist and estado.get("chat_id"):
        chats.salvar(CFG.dir_chats, estado["chat_id"], hist, estado.get("resumo", ""), estado.get("modelo", ""))


def conversar(msg, hist, modelo, estado):
    from previdia import agente
    hist = chats.normalizar(hist)  # Gradio 6: conteúdo em partes
    if not (msg or "").strip():
        return hist, "", estado, gr.update()
    if not ONLINE:
        return hist + [{"role": "user", "content": msg}, {"role": "assistant", "content": "Ollama offline."}], \
            "", estado, gr.update()
    if not estado or estado.get("modelo") != modelo:  # troca de modelo mantém a conversa
        estado = _sessao(modelo, hist, (estado or {}).get("resumo", ""), (estado or {}).get("chat_id"))
    estado["chat_id"] = estado.get("chat_id") or chats.novo_id()
    try:
        resp, trace = agente.conversar(estado["grafo"], msg, estado["thread"])
    except Exception as e:
        return hist + [{"role": "user", "content": msg}, {"role": "assistant", "content": f"Erro no agente: {e}"}], \
            "", estado, gr.update()
    exp = agente.exportar(estado["grafo"], estado["thread"])
    estado["resumo"] = exp["resumo"]
    pergunta = next((m["content"] for m in reversed(exp["mensagens"]) if m["role"] == "user"), msg)  # já mascarada
    hist += [{"role": "user", "content": pergunta}, {"role": "assistant", "content": resp}]
    _salvar(hist, estado)
    return hist, json.dumps(trace, ensure_ascii=False, indent=1), estado, \
        gr.update(choices=_opcoes_chats(), value=estado["chat_id"])


def nova_conversa(modelo):
    return [], "", ({"modelo": None} if not ONLINE else _sessao(modelo)), gr.update(choices=_opcoes_chats(), value=None)


def abrir_conversa(chat_id, modelo):
    if not chat_id:
        return gr.update(), "", gr.update()
    d = chats.carregar(CFG.dir_chats, chat_id)
    estado = _sessao(modelo, d["mensagens"], d.get("resumo", ""), chat_id) if ONLINE else {"chat_id": chat_id}
    return d["mensagens"], json.dumps({"resumo da memória": d.get("resumo", "")}, ensure_ascii=False), estado


def excluir_conversa(chat_id, hist, modelo, estado):
    if not chat_id:
        return hist, estado, gr.update()
    chats.excluir(CFG.dir_chats, chat_id)
    if (estado or {}).get("chat_id") == chat_id:
        hist, _, estado, _ = nova_conversa(modelo)
    return hist, estado, gr.update(choices=_opcoes_chats(), value=None)


def desfazer_turno(hist, modelo, estado):
    hist = chats.sem_ultimo_turno(list(hist or []))
    if ONLINE:
        estado = _sessao(modelo, hist, (estado or {}).get("resumo", ""), (estado or {}).get("chat_id"))
    _salvar(hist, estado or {})
    return hist, estado


# ---------------------------------------------------------------- ontologia
def relacoes(norma):
    if GRAFO is None:
        return []
    rot = norma.split(" | ")[0]
    # uma linha por ARTIGO afetado: norma -> norma daria a impressão de revogação da norma inteira
    return [[r["origem"], r["tipo"], r["alcance"] or "—", r["norma"], r["dispositivo"]]
            for r in ontologia.relacoes_por_dispositivo(GRAFO, rot)][:400]


def grafo_html(norma):
    if GRAFO is None:
        return "<p>Ontologia não gerada: rode <code>scripts/construir_indice.py</code>.</p>"
    try:
        pagina = ontologia.html_interativo(GRAFO, filtro=norma.split(" | ")[0] if norma else "")
    except ImportError:
        return "<p>Instale <code>pyvis</code> para o grafo interativo.</p>"
    if not pagina:
        return "<p>Nenhuma relação para exibir.</p>"
    return (f'<iframe style="width:100%;height:640px;border:1px solid #e5e7eb;border-radius:8px" '
            f'srcdoc="{html.escape(pagina, quote=True)}"></iframe>')


def filtrar_norma(norma):
    return relacoes(norma), grafo_html(norma)


def historico(norma_id, artigo):
    if GRAFO is None:
        return "Ontologia não gerada."
    h = ontologia.historico_dispositivo(GRAFO, f"{norma_id}#art{artigo.strip()}")
    if not h:
        return "Nenhuma alteração registrada (isso **não** garante vigência: confira o texto oficial)."
    return "\n".join(f"- {x['dispositivo'] or 'dispositivo não identificado'}: **{x['tipo']}** por {x['norma']} — "
                     f"_{x['evidencia']}_ (método {x['metodo']}, "
                     f"confiança {x['confianca']})" for x in h)


def sparql(q):
    if GRAFO is None or not q.strip().upper().lstrip().startswith(("SELECT", "PREFIX")):
        return [["só consultas SELECT"]]
    try:
        return [[str(v) for v in linha] for linha in GRAFO.query(q)][:300]
    except Exception as e:
        return [[f"erro: {e}"]]


# ---------------------------------------------------------------- ingestão incremental (sem reiniciar o app)
# normas (hierarquia: nivelHierarquico) e fontes interpretativas (forcaVinculante) — ver docs/ONTOLOGIA.md
TIPOS = ["Lei", "Lei Complementar", "Decreto", "Emenda Constitucional", "Medida Provisória", "Decreto-Lei",
         "Instrução Normativa", "Resolução", "Portaria", "Portaria Conjunta", "Nota Técnica", "Ofício-Circular",
         "Memorando-Circular", "Despacho", "Súmula Vinculante", "Súmula", "Enunciado", "Parecer", "Tema",
         "ADI", "ADC", "ADPF", "ACP", "Guia", "Perguntas e Respostas", "Manual"]
TEMAS = ["beneficios", "assistencial_bpc", "custeio_segurados", "manutencao_beneficios", "processo_administrativo",
         "regras_transicao", "calculo"]
ORIGENS = ["Arquivo (PDF, HTML, DOCX, TXT)", "URL", "URL com navegador (página JavaScript, ex.: Portal IN)",
           "DOU (sistema alternativo da Imprensa Nacional)"]


def _cadastradas():
    try:
        return {f.norma_id: f for f in corpus.carregar_fontes()}
    except FileNotFoundError:
        return {}


def _tabela_normas():
    return [[n["norma_id"], n["rotulo"], n["trechos"]] for n in ingestao.normas_no_indice(RAG_.buscador)]


def preencher(nid):
    f = _cadastradas().get(nid)
    if not f:
        return [gr.update()] * 12
    d = f.dou or {}
    origem = ORIGENS[3] if f.dou else ORIGENS[2] if f.navegador else ORIGENS[1] if f.url else ORIGENS[0]
    return [f.norma_id, f.tipo, f.numero, f.ano, f.titulo, f.data, f.tema or [], origem, f.url, d.get("data", ""),
            ", ".join(map(str, d.get("paginas", []))), d.get("ancora", "")]


def _fonte(nid, tipo, numero, ano, titulo, data, tema, origem, url, dou_data, dou_pags, dou_ancora):
    cad = _cadastradas().get((nid or "").strip().upper())
    f = ingestao.fonte_de_formulario(
        nid, tipo or "", numero or "", int(ano or 0), titulo or "", data or "",
        url=url if origem in ORIGENS[1:3] else "", navegador=origem == ORIGENS[2],
        dou_data=dou_data if origem == ORIGENS[3] else "", dou_paginas=dou_pags or "", dou_ancora=dou_ancora or "",
        tema=tema, obs="enviada pela interface" if origem == ORIGENS[0] else "")
    if cad:  # norma já cadastrada: mantém relações curadas (regulamenta/disciplina) do fontes.toml
        f.regulamenta, f.disciplina, f.urn = cad.regulamenta, cad.disciplina, cad.urn
    return f


def _executar(acao, arquivo, *campos):
    origem = campos[7]
    try:
        if origem == ORIGENS[0] and not arquivo:
            raise ValueError("escolha o arquivo")
        f = _fonte(*campos)
        if not f.tipo or not f.numero or not f.ano or not f.titulo:
            raise ValueError("preencha tipo, número, ano e título")
        arq = Path(arquivo) if origem == ORIGENS[0] and arquivo else None
        r = ingestao.previa(f, arq) if acao == "previa" else ingestao.ingerir(RAG_.buscador, f, GRAFO, arq)
    except Exception as e:
        return f"**Não foi possível:** {e}", "", gr.update()
    amostra = "\n".join(f"- {x}" for x in r.amostra)
    return r.markdown(), amostra, (_tabela_normas() if acao != "previa" else gr.update())


def previa_norma(arquivo, *campos):
    return _executar("previa", arquivo, *campos)


def ingerir_norma(arquivo, *campos):
    return _executar("ingerir", arquivo, *campos)


def remover_norma(nid):
    try:
        return ingestao.remover(RAG_.buscador, nid, GRAFO).markdown(), _tabela_normas()
    except Exception as e:
        return f"**Não foi possível:** {e}", gr.update()


def recarregar_indice():
    n = ingestao.recarregar(RAG_.buscador, GRAFO)
    return f"Índice relido do disco: {n} trechos.", _tabela_normas()


# ---------------------------------------------------------------- interface única (usuário final)
def _detalhes(d: dict, modelo: str) -> str:
    """Quadro "Detalhes": fontes citadas, ferramentas chamadas, trechos usados e tempo."""
    nomes = {"consultar_normas": "busca nos normativos", "historico_artigo": "histórico do artigo",
             "relacoes_norma": "relações entre normas (ontologia)", "resumir_trecho": "resumo de trecho",
             "resumir_conversa": "resumo da conversa", "buscar_web": "busca na web", "buscar_url": "leitura de página"}
    ln = [f"**Tempo:** {d['segundos']} s · **Modelo:** `{modelo}`"]
    if d["citadas"]:
        ln.append("**Fontes citadas:** " + "; ".join(d["citadas"]))
    if d.get("apoio"):  # orientação usada para explicar; a fonte é a norma (D-50)
        ln.append("**Material de apoio (não é norma):** " + "; ".join(d["apoio"]))
    if d["ferramentas"]:
        ln.append("**Ferramentas usadas:**")
        for c in d["ferramentas"]:
            args = ", ".join(f"{k}={v!r}" for k, v in (c.get("args") or {}).items())
            ok = "" if c.get("status") in ("success", "?", None) else f" ⚠️ {c['status']}"
            ln.append(f"- {nomes.get(c['ferramenta'], c['ferramenta'])} (`{c['ferramenta']}`{': ' + args if args else ''}){ok}")
    else:
        ln.append("**Ferramentas usadas:** nenhuma (resposta direta)")
    if d["trechos"]:
        ln.append(f"**Trechos consultados ({len(d['trechos'])}):**")
        for t in d["trechos"][:8]:
            marca = "" if t.get("vigente", True) else " — ⚠️ revogado"
            prev = html.escape(" ".join((t.get("texto") or "").split())[:220])
            ln.append(f"- **{t['rotulo']}**{marca}: {prev}…")
    return "\n".join(ln)


def perguntar(msg, hist, estado):
    """Chat único: o agente com o modelo padrão (a busca nos normativos é uma das ferramentas dele)."""
    from previdia import agente
    hist = chats.normalizar(hist)
    if not (msg or "").strip():
        return hist, gr.update(), estado, gr.update()
    if not ONLINE:
        return hist + [{"role": "user", "content": msg},
                       {"role": "assistant", "content": "O servidor de modelos (Ollama) está fora do ar."}], \
            gr.update(), estado, gr.update()
    if not estado or not estado.get("grafo"):
        estado = _sessao(CFG.llm_modelo, hist, (estado or {}).get("resumo", ""), (estado or {}).get("chat_id"))
    estado["chat_id"] = estado.get("chat_id") or chats.novo_id()
    try:
        d = agente.conversar_detalhado(estado["grafo"], msg, estado["thread"])
    except Exception as e:
        return hist + [{"role": "user", "content": msg},
                       {"role": "assistant", "content": f"Não consegui responder agora ({type(e).__name__}). "
                                                        "Tente de novo em instantes."}], \
            f"Erro: `{e}`", estado, gr.update()
    exp = agente.exportar(estado["grafo"], estado["thread"])
    estado["resumo"] = exp["resumo"]
    pergunta = next((m["content"] for m in reversed(exp["mensagens"]) if m["role"] == "user"), msg)  # mascarada
    hist += [{"role": "user", "content": pergunta}, {"role": "assistant", "content": d["resposta"]}]
    _salvar(hist, estado)
    return hist, _detalhes(d, estado.get("modelo", CFG.llm_modelo)), estado, \
        gr.update(choices=_opcoes_chats(), value=estado["chat_id"])


# ---------------------------------------------------------------- avaliação pela interface
AVAL_TRAVA = threading.Lock()


def _imagens_avaliacao():
    nomes = ["recuperacao.png", "limiar.png", "causas.png", "modelos.png", "zipf.png", "topicos_taxonomia.png"]
    imgs = [IMG / n for n in nomes if (IMG / n).exists()]
    imgs += sorted(IMG.glob("matriz_*.png")) if IMG.exists() else []
    return [(str(p), p.name) for p in imgs]


def _tabela_recuperacao():
    arq = CFG.dir_resultados / "recuperacao.json"
    if not arq.exists():
        return []
    rec = json.loads(arq.read_text(encoding="utf-8"))
    return [[r["config"], r["hit@1"], r["hit@5"], r["mrr@10"], r["ndcg@5"]] for r in rec]


def rodar_avaliacao(modelos, so_rec, pensar, ampliado):
    if not AVAL_TRAVA.acquire(blocking=False):
        yield "Já há uma avaliação em andamento; aguarde ela terminar.", gr.update(), gr.update()
        return
    try:
        cmd = [sys.executable, "-u", str(RAIZ / "scripts" / "avaliar.py")]
        if so_rec:
            cmd.append("--so-recuperacao")
        elif modelos:
            cmd += ["--modelos", *modelos]
        cmd += ["--pensar"] * bool(pensar) + ["--ampliado"] * bool(ampliado)
        linhas = ["$ " + " ".join(cmd[1:])]
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.Popen(cmd, cwd=RAIZ, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        for linha in proc.stdout:
            linhas.append(linha.rstrip())
            yield "\n".join(linhas[-300:]), gr.update(), gr.update()
        cod = proc.wait()
        linhas.append("== concluído ==" if cod == 0 else f"!! terminou com erro (código {cod})")
        yield "\n".join(linhas[-300:]), _imagens_avaliacao(), _tabela_recuperacao()
    finally:
        AVAL_TRAVA.release()


NORMAS = sorted({f"{c.rotulo().split(',')[0]} | {c.norma_id}" for c in RAG_.buscador.chunks})
CONSULTA_EXEMPLO = ontologia.PREFIXOS + """SELECT ?artigo ?conceito WHERE {
  ?d prev:dispoeSobre ?c ; rdfs:label ?artigo . ?c skos:prefLabel ?conceito .
} LIMIT 25"""

with gr.Blocks(title="PrevidIA — normativos do INSS", **({} if GR6 else {"theme": TEMA, **ESTILO})) as demo:
    gr.Markdown("# PrevidIA · normativos do INSS com IA local\nRespostas fundamentadas, com citação e abstenção.")
    with gr.Tab("Perguntar"):
        gr.Markdown("Pergunte sobre benefícios e regras do INSS. As respostas vêm só dos normativos indexados, "
                    "com a fonte citada; quando a base não tem a resposta, o assistente avisa. "
                    "**Não substitui parecer técnico.**")
        est_s = gr.State({})
        chat_s = gr.Chatbot(height=460, label="PrevidIA", **({} if GR6 else {"type": "messages"}))
        msg_s = gr.Textbox(label="Sua pergunta", placeholder="Ex.: Qual a carência da aposentadoria por idade?",
                           lines=2)
        with gr.Row():
            b_env_s = gr.Button("Enviar", variant="primary")
            b_nova_s = gr.Button("Nova conversa")
        gr.Examples(["Qual a carência da aposentadoria por idade?", "Quem são os dependentes do segurado?",
                     "Quem tem direito ao auxílio-doença?", "O art. 38 da LOAS ainda está em vigor?"], msg_s)
        with gr.Accordion("Detalhes da última resposta (fontes, ferramentas, tempo)", open=False):
            det_s = gr.Markdown("_Faça uma pergunta para ver de onde veio a resposta._")
        with gr.Accordion("Conversas salvas", open=False):
            lista_s = gr.Dropdown(_opcoes_chats(), value=None, label="Abrir conversa")
            b_abrir_s = gr.Button("Abrir", size="sm")
        saidas_s = [chat_s, det_s, est_s, lista_s]
        msg_s.submit(perguntar, [msg_s, chat_s, est_s], saidas_s).then(lambda: "", None, msg_s)
        b_env_s.click(perguntar, [msg_s, chat_s, est_s], saidas_s).then(lambda: "", None, msg_s)
        b_nova_s.click(lambda: ([], "_Nova conversa._", {}, gr.update(choices=_opcoes_chats(), value=None)),
                       None, saidas_s)
        b_abrir_s.click(lambda cid: (lambda r: (r[0], "_Conversa reaberta._" if cid else gr.update(), r[2]))(
            abrir_conversa(cid, CFG.llm_modelo)), lista_s, [chat_s, det_s, est_s])

    with gr.Tab("Avançado (equipe)"):
        gr.Markdown("Ferramentas para a equipe: parâmetros do RAG, teste de modelos no agente, ontologia, métricas "
                    "e inclusão de normas.")
        with gr.Tabs():
            with gr.Tab("Consulta (RAG)"):
                with gr.Row():
                    with gr.Column(scale=3):
                        pergunta = gr.Textbox(label="Pergunta", lines=2,
                                              placeholder="Ex.: Qual a carência do auxílio por incapacidade temporária?")
                        gr.Examples(["Quantas contribuições de carência a aposentadoria por idade exige?",
                                     "Quem são os dependentes do segurado?",
                                     "Como funciona a regra de transição por pontos da EC 103?",
                                     "O art. 25 da Lei 8.213 foi alterado?",
                                     "Qual o horário da agência do INSS de Campinas?"], pergunta)
                        bt = gr.Button("Consultar", variant="primary")
                        saida = gr.Markdown()
                        metr = gr.Markdown()
                    with gr.Column(scale=2):
                        modelo = gr.Dropdown(MODELOS, value=CFG.llm_modelo if CFG.llm_modelo in MODELOS else MODELOS[0],
                                             label="Modelo (Ollama)")
                        k = gr.Slider(1, 10, CFG.k, step=1, label="k (trechos recuperados)")
                        temp = gr.Slider(0, 1, CFG.llm_temperatura, step=0.05, label="temperature")
                        maxt = gr.Slider(64, 1024, CFG.llm_max_tokens, step=32, label="num_predict (máx. tokens)")
                        estilo = gr.Radio(["json", "texto"], value="json", label="Formato de saída do LLM")
                        modo = gr.Radio(["hibrido", "denso", "bm25"], value="hibrido", label="Recuperação")
                        lim = gr.Checkbox(True, label="Abstenção antecipada pelo limiar calibrado")
                        revog = gr.Checkbox(False, label="Incluir normas revogadas (referência histórica)",
                                            info="Desligado: entram só se a pergunta indicar época passada (ex.: 'em 2016').")
                with gr.Accordion("Trechos recuperados (evidência)", open=False):
                    trechos = gr.Markdown()
                entradas = [pergunta, modelo, k, temp, maxt, estilo, modo, lim, revog]
                bt.click(consultar, entradas, [saida, trechos, metr])
                pergunta.submit(consultar, entradas, [saida, trechos, metr])

            with gr.Tab("Agente (ferramentas)"):
                gr.Markdown("LangGraph: o modelo decide consultar a base, o histórico de um artigo, as relações de uma "
                            "norma ou resumir um trecho. Exige modelo com capacidade *tools*. Conversas longas viram um "
                            "resumo automático; as conversas ficam salvas em `data/historico_chats/`. "
                            f"Ferramentas web: **{("ligadas" if CFG.web_liberada else "desligadas (SIGILO=sigiloso ou AGENTE_WEB=false)")}**.")
                estado = gr.State({})
                with gr.Row():
                    with gr.Column(scale=1, min_width=220):
                        lista_chats = gr.Dropdown(_opcoes_chats(), value=None, label="Conversas salvas")
                        with gr.Row():
                            b_nova = gr.Button("Nova", size="sm")
                            b_abrir = gr.Button("Abrir", size="sm")
                            b_excluir = gr.Button("Excluir", size="sm", variant="stop")
                        modelo_ag = gr.Dropdown(MODELOS, value=modelo.value, label="Modelo")
                    with gr.Column(scale=3):
                        chat = gr.Chatbot(height=440, label="PrevidIA", **({} if GR6 else {"type": "messages"}))
                        msg = gr.Textbox(label="Mensagem", placeholder="Ex.: Resuma o art. 25 da Lei 8.213")
                        with gr.Row():
                            b_enviar = gr.Button("Enviar", variant="primary")
                            b_resumo = gr.Button("Resumir conversa")
                            b_desfazer = gr.Button("Desfazer último turno")
                trace = gr.Code(label="Trace das ferramentas (status, memória)", language="json")
                saidas = [chat, trace, estado, lista_chats]
                msg.submit(conversar, [msg, chat, modelo_ag, estado], saidas).then(lambda: "", None, msg)
                b_enviar.click(conversar, [msg, chat, modelo_ag, estado], saidas).then(lambda: "", None, msg)
                b_resumo.click(lambda h, m, e: conversar("Resuma a conversa", h, m, e), [chat, modelo_ag, estado], saidas)
                b_nova.click(nova_conversa, modelo_ag, saidas)
                b_abrir.click(abrir_conversa, [lista_chats, modelo_ag], [chat, trace, estado])
                b_excluir.click(excluir_conversa, [lista_chats, chat, modelo_ag, estado], [chat, estado, lista_chats])
                b_desfazer.click(desfazer_turno, [chat, modelo_ag, estado], [chat, estado])

            with gr.Tab("Ontologia"):
                norma = gr.Dropdown([""] + NORMAS, value="", label="Filtrar por norma (grafo e tabela)")
                grafo_int = gr.HTML(grafo_html(""), label="Relações entre normas (arraste, aproxime, passe o mouse)")
                tab = gr.Dataframe(relacoes(""), headers=["norma que altera", "relação", "alcance", "norma afetada", "dispositivo afetado"], wrap=True)
                if (IMG / "ontologia.png").exists():
                    with gr.Accordion("Imagem estática (para slides)", open=False):
                        gr.Image(str(IMG / "ontologia.png"), label="Relações entre normas", height=520)
                norma.change(filtrar_norma, norma, [tab, grafo_int])
                with gr.Row():
                    nid = gr.Textbox("LEI-8213-1991", label="norma_id")
                    art = gr.Textbox("25", label="artigo")
                    bh = gr.Button("Histórico do artigo")
                hist_md = gr.Markdown()
                bh.click(historico, [nid, art], hist_md)
                q = gr.Code(CONSULTA_EXEMPLO, language="sql", label="SPARQL (somente SELECT)")
                bq = gr.Button("Executar SPARQL")
                tq = gr.Dataframe(wrap=True)
                bq.click(sparql, q, tq)

            with gr.Tab("Avaliação"):
                gr.Markdown("Roda `scripts/avaliar.py` aqui mesmo: recuperação (rápida, sem LLM) e, se marcada, a "
                            "geração com cada modelo escolhido (pode levar de minutos a horas). Os resultados vão "
                            "para `results/` e os gráficos abaixo são atualizados ao final.")
                with gr.Row():
                    av_modelos = gr.Dropdown(MODELOS, value=[modelo.value], multiselect=True, label="Modelos",
                                             scale=3)
                    with gr.Column(scale=2):
                        av_so_rec = gr.Checkbox(False, label="Só recuperação (sem LLM, rápido)")
                        av_pensar = gr.Checkbox(False, label="Raciocínio ligado (think)")
                        av_ampliado = gr.Checkbox(False, label="Gabarito ampliado")
                with gr.Row():
                    b_av = gr.Button("Rodar avaliação", variant="primary")
                    b_av_atual = gr.Button("Atualizar gráficos")
                av_log = gr.Code(label="Andamento", language=None, lines=14, interactive=False)
                av_gal = gr.Gallery(_imagens_avaliacao(), label="Gráficos", columns=2, height="auto",
                                    object_fit="contain")
                av_tab = gr.Dataframe(_tabela_recuperacao(), headers=["configuração", "hit@1", "hit@5", "MRR@10",
                                                                      "nDCG@5"], label="Recuperação")
                b_av.click(rodar_avaliacao, [av_modelos, av_so_rec, av_pensar, av_ampliado],
                           [av_log, av_gal, av_tab])
                b_av_atual.click(lambda: (_imagens_avaliacao(), _tabela_recuperacao()), None, [av_gal, av_tab])

            with gr.Tab("Ingestão"):
                gr.Markdown("Inclua ou atualize **uma norma por vez** sem reiniciar: só os trechos dela são processados "
                            "(~10 s para uma portaria). Uma norma com o mesmo `norma_id` é substituída. Use **Pré-visualizar** "
                            "para conferir os trechos antes de mudar o índice. Fontes não oficiais (ex.: JusBrasil) devem ser "
                            "marcadas no título; vigência sempre a confirmar no texto oficial.")
                with gr.Row():
                    cad = gr.Dropdown([""] + sorted(_cadastradas()), value="", label="Já cadastrada no fontes.toml (preenche)")
                    origem = gr.Radio(ORIGENS, value=ORIGENS[0], label="Origem")
                with gr.Row():
                    nid = gr.Textbox(label="norma_id", placeholder="PORT-1380-2021")
                    tipo = gr.Dropdown(TIPOS, value="Portaria", label="Tipo", allow_custom_value=True)
                    numero = gr.Textbox(label="Número", placeholder="1.380")
                    ano = gr.Number(label="Ano", precision=0, value=None)
                    data_n = gr.Textbox(label="Data (AAAA-MM-DD)", placeholder="2021-11-16")
                titulo = gr.Textbox(label="Título", placeholder="Portaria PRES/INSS nº 1.380/2021 - dedução de gastos no BPC")
                tema = gr.Dropdown(TEMAS, multiselect=True, label="Tema(s)")
                arquivo = gr.File(label="Arquivo", file_types=list(corpus.EXTENSOES), type="filepath")
                url = gr.Textbox(label="URL (para as origens URL)")
                with gr.Row():
                    dou_data = gr.Textbox(label="DOU: data (DD/MM/AAAA)")
                    dou_pags = gr.Textbox(label="DOU: páginas", placeholder="17, 18")
                    dou_ancora = gr.Textbox(label="DOU: âncora (título do ato)", placeholder="PORTARIA PRES/INSS Nº 1.380")
                with gr.Row():
                    b_previa = gr.Button("Pré-visualizar")
                    b_ingerir = gr.Button("Ingerir no índice", variant="primary")
                res_ing = gr.Markdown()
                with gr.Accordion("Primeiros trechos", open=False):
                    amostra_ing = gr.Markdown()
                gr.Markdown("#### Normas no índice")
                tab_normas = gr.Dataframe(_tabela_normas(), headers=["norma_id", "norma", "trechos"], wrap=True)
                with gr.Row():
                    rem_id = gr.Textbox(label="norma_id a remover do índice")
                    b_rem = gr.Button("Remover", variant="stop")
                    b_rec = gr.Button("Recarregar do disco (após scripts/ingerir.py)")
                campos = [nid, tipo, numero, ano, titulo, data_n, tema, origem, url, dou_data, dou_pags, dou_ancora]
                cad.change(preencher, cad, campos)
                b_previa.click(previa_norma, [arquivo] + campos, [res_ing, amostra_ing, tab_normas])
                b_ingerir.click(ingerir_norma, [arquivo] + campos, [res_ing, amostra_ing, tab_normas])
                b_rem.click(remover_norma, rem_id, [res_ing, tab_normas])
                b_rec.click(recarregar_indice, None, [res_ing, tab_normas])

            with gr.Tab("Sobre e riscos"):
                gr.Markdown(SOBRE)

    with gr.Tab("Acessibilidade"):
        gr.Markdown("### Acessibilidade\nAs preferências ficam salvas neste navegador e valem para todas as abas. "
                    "Tema claro/escuro e idioma ficam em **Configurações**, no rodapé da página.")
        a_zoom = gr.Slider(80, 200, 100, step=10, label="Tamanho do texto e da interface (%)")
        with gr.Row():
            a_contraste = gr.Checkbox(False, label="Alto contraste (fundo preto, texto branco, destaques amarelos)")
            a_leitura = gr.Checkbox(False, label="Fonte de leitura fácil, com mais espaçamento")
        with gr.Row():
            a_links = gr.Checkbox(False, label="Sublinhar links")
            a_foco = gr.Checkbox(True, label="Destacar o elemento em foco (navegação pelo teclado)")
            a_movimento = gr.Checkbox(False, label="Reduzir animações")
        with gr.Row():
            b_menos = gr.Button("A−", size="sm")
            b_mais = gr.Button("A+", size="sm")
            b_restaurar = gr.Button("Restaurar padrão", size="sm")
        gr.Markdown("Dica: **Ctrl +** / **Ctrl −** também amplia a página inteira; o **Narrador** do Windows "
                    "(Ctrl + Win + Enter) lê a interface em voz alta.")
        a_ctrls = [a_zoom, a_contraste, a_leitura, a_links, a_foco, a_movimento]
        for c in a_ctrls:
            c.change(None, a_ctrls, None, js=A11Y_JS_MUDAR)
        b_mais.click(None, a_zoom, a_zoom, js="(z) => Math.min(200, z + 10)")
        b_menos.click(None, a_zoom, a_zoom, js="(z) => Math.max(80, z - 10)")
        b_restaurar.click(None, None, a_ctrls, js=A11Y_JS_RESTAURAR)
    demo.load(None, None, a_ctrls, js=A11Y_JS_CARREGAR)


def _ao_encerrar() -> None:
    """Ao fechar o app (Ctrl+C, docker stop, fim do processo), tira os modelos da RAM/VRAM do Ollama."""
    nomes = LLMLocal().descarregar_todos()
    if nomes:
        print(f"Modelos descarregados do Ollama: {', '.join(nomes)}", flush=True)


if __name__ == "__main__":
    import atexit
    import signal

    atexit.register(_ao_encerrar)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # docker stop manda SIGTERM: sai pelo atexit
    demo.launch(server_name=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"), server_port=7860,
                **({"theme": TEMA, **ESTILO} if GR6 else {}))
