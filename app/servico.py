"""Lógica da interface, sem framework de UI (antes estava dentro do app Gradio). Usada por app/web_app.py.

Estado do servidor: índice + ontologia carregados uma vez; conversas do agente em memória por chat_id (e salvas em
<DIR_DADOS>/historico_chats/). Aplicação local de um usuário: sem autenticação, escuta em 127.0.0.1 por padrão.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from contextlib import contextmanager
import sys
import threading
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from previdia import chats, corpus, dominio, dou, ingestao, ontologia, pipeline, transparencia  # noqa: E402
from previdia.config import CFG  # noqa: E402
from previdia.llm import LLMLocal  # noqa: E402

NOMES_FERRAMENTAS = {
    "consultar_normas": "busca na legislação e entendimentos", "historico_artigo": "histórico do artigo",
    "relacoes_norma": "relações entre normas (ontologia)", "quadro_procedimentos": "quadro dos procedimentos",
    "buscar_dou": "busca no Diário Oficial", "ler_pagina_dou": "leitura de página do DOU",
    "consultar_sancoes": "cadastros de sanções (Portal da Transparência)",
    "consultar_servidor": "servidores (Portal da Transparência)",
    "remuneracao_servidor": "remuneração de servidor (Portal da Transparência)", "resumir_trecho": "resumo de trecho",
    "resumir_conversa": "resumo da conversa", "buscar_web": "busca na web", "buscar_url": "leitura de página",
}
# normas (hierarquia) e fontes interpretativas — ver docs/ONTOLOGIA.md
TIPOS = ["Lei", "Lei Complementar", "Decreto", "Decreto-Lei", "Medida Provisória", "Instrução Normativa",
         "Portaria Normativa", "Portaria", "Portaria Conjunta", "Orientação Normativa", "Resolução", "Nota Técnica",
         "Parecer", "Formulação", "Enunciado", "Súmula Vinculante", "Súmula", "Decisão Judicial", "Acórdão",
         "Ofício-Circular", "Memorando-Circular", "Despacho", "Manual", "Estudo Técnico", "Guia", "Perguntas e Respostas"]
ORIGENS = ["arquivo", "url", "navegador", "dou"]


class Ocupado(RuntimeError):
    """Já há um pedido pesado em andamento (outra aba, outro botão)."""


class Cancelado(RuntimeError):
    """O usuário cancelou o pedido: o resultado é descartado."""


class Servico:
    def __init__(self):
        self.trava_indice = threading.Lock()
        self.trava_aval = threading.Lock()
        self.sessoes: dict[str, dict] = {}
        self.pedido_atual: dict | None = None  # {"id", "rotulo", "t0", "cancelado"}
        self._trava_pedido = threading.Lock()
        self.carregar()

    # ------------------------------------------------------------ um pedido pesado por vez (LLM, embeddings)
    @contextmanager
    def pedido(self, pid: str | None, rotulo: str):
        """Bloqueia um 2º pedido pesado (mesma aba, outra aba, outro navegador) enquanto o 1º roda. Pedido
        cancelado não bloqueia: o Ollama ainda pode estar terminando, mas o resultado será descartado."""
        pid = pid or uuid.uuid4().hex
        with self._trava_pedido:
            p = self.pedido_atual
            if p and not p["cancelado"]:
                raise Ocupado(f"Já há um pedido em andamento: {p['rotulo']} (há {int(time.time() - p['t0'])} s). "
                              "Aguarde ou cancele-o.")
            self.pedido_atual = {"id": pid, "rotulo": rotulo, "t0": time.time(), "cancelado": False}
            atual = self.pedido_atual
        try:
            yield atual
        finally:
            with self._trava_pedido:
                if self.pedido_atual is atual:
                    self.pedido_atual = None

    def cancelar(self, pid: str) -> dict:
        with self._trava_pedido:
            p = self.pedido_atual
            if not p or p["id"] != pid:
                return {"cancelado": False, "motivo": "nenhum pedido com esse id em andamento"}
            p["cancelado"] = True
        return {"cancelado": True, "rotulo": p["rotulo"],
                "aviso": "Pedido cancelado. O modelo pode levar alguns segundos para ficar livre."}

    def estado_pedido(self) -> dict | None:
        p = self.pedido_atual
        return None if not p else {"id": p["id"], "rotulo": p["rotulo"], "segundos": int(time.time() - p["t0"]),
                                   "cancelado": p["cancelado"]}

    # ------------------------------------------------------------ carga
    def carregar(self):
        try:
            self.rag, self.grafo = pipeline.carregar()
            self.erro_indice = ""
        except (FileNotFoundError, OSError) as e:  # índice ainda não construído: a interface abre e explica
            self.rag, self.grafo = None, None
            self.erro_indice = (f"Índice não encontrado em {CFG.dir_indice} ({type(e).__name__}). Rode "
                                "scripts/baixar_cgu.py, scripts/baixar_corpus.py e scripts/construir_indice.py.")
        self.llm = LLMLocal()
        self.online = self.llm.disponivel()
        self._catalogo = self._ler_catalogo() if self.online else []
        # o agente precisa de modelo com suporte a ferramentas (tools); os demais ficam fora da escolha
        self.modelos = [m["nome"] for m in self._catalogo if m["tools"]] or [CFG.llm_modelo]
        atual = os.environ.get("LLM_MODEL") or CFG.llm_modelo
        self.modelo_atual = atual if atual in self.modelos else self.modelos[0]
        self.carregando = ""
        if self.online:
            self.aquecer(self.modelo_atual)

    def _ler_catalogo(self) -> list[dict]:
        saida = []
        for m in self.llm.modelos():
            if LLMLocal.eh_embedding(m):
                continue
            try:
                caps = self.llm.info(m["nome"]).get("capacidades", [])
            except Exception:
                caps = []
            saida.append({"nome": m["nome"], "gb": m["gb"], "parametros": m.get("parametros") or "",
                          "tools": "tools" in caps, "thinking": "thinking" in caps})
        return saida

    # ------------------------------------------------------------ modelo de linguagem (um só, em Configurações)
    def aquecer(self, modelo: str) -> None:
        """Carrega o modelo no Ollama em segundo plano (keep_alive 30 min): a 1ª pergunta não espera o carregamento."""
        import requests

        def tarefa():
            self.carregando = modelo
            try:
                requests.post(f"{CFG.llm_url}/api/generate", json={"model": modelo, "prompt": "", "keep_alive": "30m"},
                              timeout=600)
            except requests.RequestException:
                pass
            finally:
                if self.carregando == modelo:
                    self.carregando = ""

        threading.Thread(target=tarefa, daemon=True).start()

    def _gb(self, nome: str) -> float:
        return next((m["gb"] for m in self._catalogo if m["nome"] == nome), 0.0)

    def info_modelos(self, avisos: list[str] | None = None) -> dict:
        from previdia.llm import memoria_disponivel_gb

        carregados = self.llm.carregados() if self.online else []
        de_conversa = {m["nome"] for m in self._catalogo}
        outros = [{"nome": n, "gb": self._gb(n)} for n in carregados if n in de_conversa and n != self.modelo_atual]
        return {"atual": self.modelo_atual, "carregando": self.carregando, "carregados": carregados,
                "outros_carregados": outros, "memoria_disponivel_gb": round(memoria_disponivel_gb(), 1),
                "modelos": self._catalogo, "avisos": avisos or []}

    def definir_modelo(self, modelo: str) -> dict:
        """Troca o modelo: descarrega TODOS os outros modelos de conversa da memória (o de embeddings fica: a
        reconstrução do índice usa), confere a memória e carrega o novo em segundo plano. Devolve avisos."""
        from previdia.config import gravar_env
        from previdia.llm import memoria_disponivel_gb

        if modelo not in self.modelos:
            raise ValueError(f"modelo indisponível ou sem suporte a ferramentas: {modelo!r}")
        gravar_env("LLM_MODEL", modelo)
        self.modelo_atual = modelo
        avisos = []
        de_conversa = {m["nome"] for m in self._catalogo}
        for n in self.llm.carregados():
            if n in de_conversa and n != modelo:
                self.llm.descarregar(n)  # GPU integrada: a memória do modelo é RAM do sistema
                avisos.append(f"{n} descarregado da memória (liberou ~{self._gb(n)} GB).")
        disp, tam = memoria_disponivel_gb(), self._gb(modelo)
        if tam and disp and tam + CFG.margem_memoria_gb > disp:
            avisos.append(f"Pouca memória: {modelo} precisa de ~{tam} GB e há {disp:.1f} GB livres "
                          f"(folga mínima {CFG.margem_memoria_gb:.0f} GB). Ele pode rodar mais devagar; feche "
                          "outros programas ou escolha um modelo menor.")
        if modelo not in self.llm.carregados():
            avisos.append(f"Carregando {modelo} em segundo plano (de 10 s a 1 min).")
            self.aquecer(modelo)
        return self.info_modelos(avisos)

    def descarregar_modelo(self, modelo: str) -> dict:
        if modelo not in {m["nome"] for m in self._catalogo}:
            raise ValueError(f"modelo desconhecido: {modelo!r}")
        self.llm.descarregar(modelo)
        return self.info_modelos([f"{modelo} descarregado da memória."])

    def estado(self) -> dict:
        return {"online": self.online, "modelos": self.modelos,
                "modelo_padrao": self.modelo_atual, "modelo_carregando": self.carregando,
                "trechos": self.rag.buscador.indice.ntotal if self.rag else 0, "erro_indice": self.erro_indice,
                "dou": CFG.dou_busca, "transparencia": transparencia.disponivel(),
                "transparencia_chave": transparencia.chave_mascarada(), "web": CFG.web_liberada,
                "sigilo": CFG.sigilo, "llm_url": CFG.llm_url, "dir_dados": str(CFG.dir_dados.name),
                "embeddings": self.rag.buscador.cod.nome if self.rag else "", "k": CFG.k,
                "temperatura": CFG.llm_temperatura, "max_tokens": CFG.llm_max_tokens, "tipos": TIPOS,
                "temas": dominio.TEMAS}

    def _exigir_indice(self):
        if not self.rag:
            raise RuntimeError(self.erro_indice)

    # ------------------------------------------------------------ agente e conversas
    def _sessao(self, modelo: str, hist=None, resumo: str = "", chat_id: str | None = None) -> dict:
        from previdia import agente
        llm = agente.criar_modelo(modelo, CFG.llm_url)
        grafo = agente.criar_grafo(llm, agente.criar_ferramentas(self.rag.buscador, self.grafo, modelo=llm),
                                   max_msgs=CFG.agente_max_msgs)
        e = {"modelo": modelo, "grafo": grafo, "thread": uuid.uuid4().hex, "chat_id": chat_id or chats.novo_id(),
             "resumo": resumo, "hist": list(hist or []), "trava": threading.Lock()}
        if hist:
            agente.restaurar(grafo, e["thread"], hist[-CFG.agente_max_msgs:], resumo)
        return e

    def _obter(self, chat_id: str | None, modelo: str) -> dict:
        e = self.sessoes.get(chat_id or "")
        if e and e["modelo"] == modelo:
            return e
        hist, resumo = (e["hist"], e["resumo"]) if e else ([], "")
        if not e and chat_id:
            try:
                d = chats.carregar(CFG.dir_chats, chat_id)
                hist, resumo = d["mensagens"], d.get("resumo", "")
            except FileNotFoundError:
                chat_id = None
        e = self._sessao(modelo, hist, resumo, chat_id)
        self.sessoes[e["chat_id"]] = e
        return e

    def conversar(self, msg: str, chat_id: str | None = None, modelo: str | None = None,
                  pid: str | None = None) -> dict:
        """Turno do agente: resposta + detalhes (fontes, ferramentas, trechos, tempo) + trace."""
        from previdia import agente
        self._exigir_indice()
        if not (msg or "").strip():
            raise ValueError("mensagem vazia")
        if not self.online:
            raise RuntimeError("O servidor de modelos (Ollama) está fora do ar.")
        with self.pedido(pid, "resposta à pergunta") as ped:
            e = self._obter(chat_id, modelo or self.modelo_atual)
            with e["trava"]:
                d = agente.conversar_detalhado(e["grafo"], msg, e["thread"])
                if ped["cancelado"]:  # a memória do agente já tem o turno: descarta a sessão (recria do salvo)
                    self.sessoes.pop(e["chat_id"], None)
                    raise Cancelado("pedido cancelado")
                return self._fechar_turno(e, d, msg)

    def _fechar_turno(self, e: dict, d: dict, msg: str) -> dict:
        from previdia import agente
        exp = agente.exportar(e["grafo"], e["thread"])
        e["resumo"] = exp["resumo"]
        pergunta = next((m["content"] for m in reversed(exp["mensagens"]) if m["role"] == "user"), msg)
        e["hist"] += [{"role": "user", "content": pergunta}, {"role": "assistant", "content": d["resposta"]}]
        chats.salvar(CFG.dir_chats, e["chat_id"], e["hist"], e["resumo"], e["modelo"])
        return {"chat_id": e["chat_id"], "mensagens": e["hist"], "resposta": d["resposta"],
                "detalhes": self._detalhes(d, e["modelo"]), "resumo": e["resumo"]}

    @staticmethod
    def _detalhes(d: dict, modelo: str) -> dict:
        ferr = [{"nome": NOMES_FERRAMENTAS.get(c["ferramenta"], c["ferramenta"]), "ferramenta": c["ferramenta"],
                 "args": c.get("args") or {}, "ok": c.get("status") in ("success", "?", None),
                 "status": c.get("status")} for c in d.get("ferramentas", [])]
        trechos = [{"rotulo": t["rotulo"], "vigente": t.get("vigente", True),
                    "texto": " ".join((t.get("texto") or "").split())[:400]} for t in d.get("trechos", [])[:10]]
        return {"segundos": d.get("segundos"), "modelo": modelo, "citadas": d.get("citadas", []),
                "apoio": d.get("apoio", []), "ferramentas": ferr, "trechos": trechos}

    def listar_chats(self) -> list[dict]:
        return chats.listar(CFG.dir_chats)

    def abrir_chat(self, chat_id: str) -> dict:
        d = chats.carregar(CFG.dir_chats, chat_id)
        return {"chat_id": chat_id, "mensagens": d["mensagens"], "resumo": d.get("resumo", ""),
                "modelo": d.get("modelo", "")}

    def excluir_chat(self, chat_id: str) -> None:
        chats.excluir(CFG.dir_chats, chat_id)
        self.sessoes.pop(chat_id, None)

    def desfazer(self, chat_id: str, modelo: str | None = None) -> dict:
        d = self.abrir_chat(chat_id)
        hist = chats.sem_ultimo_turno(d["mensagens"])
        chats.salvar(CFG.dir_chats, chat_id, hist, d["resumo"], d["modelo"])
        self.sessoes.pop(chat_id, None)  # a próxima mensagem recria a sessão a partir do histórico salvo
        return {"chat_id": chat_id, "mensagens": hist}

    # ------------------------------------------------------------ consulta RAG (parâmetros)
    def consultar(self, pergunta: str, modelo: str | None = None, k: int = 5, temperatura: float = 0.1,
                  max_tokens: int = 400, estilo: str = "json", modo: str = "hibrido", usar_limiar: bool = True,
                  revogadas: bool = False, pid: str | None = None) -> dict:
        self._exigir_indice()
        with self.pedido(pid, "consulta (RAG)") as ped, self.trava_indice:
            rag = self.rag
            rag.llm = LLMLocal(modelo or self.modelo_atual) if self.online else None
            rag.estilo, rag.modo_busca = estilo, modo
            limiar_salvo = rag.limiar
            if not usar_limiar:
                rag.limiar = 0.0
            try:
                hist = True if revogadas else None
                kw = {"temperature": float(temperatura), "num_predict": int(max_tokens)} if rag.llm else {}
                r = rag.responder(pergunta, k=int(k), historico=hist, **kw)
            finally:
                limiar_usado, rag.limiar = rag.limiar, limiar_salvo
            if ped["cancelado"]:
                raise Cancelado("pedido cancelado")
        return {"resposta": r.texto_final(), "offline": not self.online,
                "trechos": [{"rank": t["rank"], "rotulo": t["rotulo"], "hierarquia": t.get("hierarquia") or "",
                             "origem": t["origem"], "texto": t["texto"][:900]} for t in r.trechos],
                "metricas": {"modelo": r.modelo or "-", "total_s": r.segundos, "busca_s": r.seg_busca,
                             "llm_s": r.seg_llm, "sim_max": r.sim_max, "limiar": round(limiar_usado, 3),
                             "json_valido": r.json_valido, "tokens": r.tokens_saida,
                             "pii_mascarada": r.pii_mascarada, "abstencao": r.motivo_abstencao}}

    # ------------------------------------------------------------ DOU, procedimentos, sanções
    @staticmethod
    def buscar_dou(termos: str, secao: str = "2", ano: int | None = None, inicio: str = "01/01",
                   fim: str = "31/12", pagina: int = 1) -> dict:
        return dou.buscar(termos, secao, ano, inicio or "01/01", fim or "31/12", int(pagina or 1))

    @staticmethod
    def ler_dou(data: str, pagina: int, jornal: int, foco: str = "") -> str:
        return dou.ler_pagina(data, pagina, jornal, foco)

    @staticmethod
    def procedimentos() -> list[dict]:
        return dominio.procedimentos()

    @staticmethod
    def transparencia(consulta: str, params: dict, pagina: int = 1) -> dict:
        """Consulta direta à API oficial (CPF permitido aqui: não passa pelo modelo de IA e não é gravado)."""
        return transparencia.para_json(consulta, transparencia.consultar(consulta, pagina, **params))

    @staticmethod
    def buscar_orgaos(texto: str) -> list[dict]:
        return transparencia.buscar_orgaos(texto)

    @staticmethod
    def consultas_transparencia() -> dict:
        return {k: {"rotulo": v["rotulo"], "params": v["params"]} for k, v in transparencia.CONSULTAS.items()}

    @staticmethod
    def salvar_chave_transparencia(valor: str) -> dict:
        transparencia.salvar_chave(valor)
        return {"definida": transparencia.disponivel(), "mascarada": transparencia.chave_mascarada()}

    @staticmethod
    def testar_chave_transparencia() -> str:
        return transparencia.testar_chave()

    # ------------------------------------------------------------ ontologia
    def normas(self) -> list[dict]:
        if not self.rag:
            return []
        return [{"norma_id": n["norma_id"], "rotulo": n["rotulo"], "trechos": n["trechos"]}
                for n in ingestao.normas_no_indice(self.rag.buscador)]

    def relacoes(self, rotulo: str = "", limite: int = 300) -> list[dict]:
        if self.grafo is None:
            return []
        # uma linha por ARTIGO afetado (não norma -> norma: daria a impressão de revogação da norma inteira)
        return ontologia.relacoes_por_dispositivo(self.grafo, rotulo)[:limite]

    def grafo_html(self, rotulo: str = "") -> str:
        if self.grafo is None:
            return "<p>Ontologia não gerada: rode scripts/construir_indice.py.</p>"
        try:
            pagina = ontologia.html_interativo(self.grafo, filtro=rotulo, altura="100vh")
        except ImportError:
            return "<p>Instale pyvis para o grafo interativo.</p>"
        return pagina or "<p>Nenhuma relação para exibir.</p>"

    def historico(self, norma_id: str, artigo: str) -> list[dict]:
        if self.grafo is None:
            return []
        artigo = str(artigo).strip().lower().removeprefix("art.").removeprefix("art").strip()
        return ontologia.historico_dispositivo(self.grafo, f"{norma_id.strip().upper()}#art{artigo}")

    def sparql(self, consulta: str) -> dict:
        if self.grafo is None:
            raise RuntimeError("ontologia não carregada")
        if not consulta.strip().upper().lstrip().startswith(("SELECT", "PREFIX")):
            raise ValueError("só consultas SELECT")
        res = self.grafo.query(consulta)
        return {"colunas": [str(v) for v in res.vars or []],
                "linhas": [[str(v) if v is not None else "" for v in linha] for linha in res][:500]}

    # ------------------------------------------------------------ avaliação
    def imagens_avaliacao(self) -> list[str]:
        img = CFG.dir_resultados / "img"
        nomes = ["recuperacao.png", "limiar.png", "causas.png", "modelos.png", "zipf.png", "topicos_taxonomia.png",
                 "ontologia.png"]
        lista = [n for n in nomes if (img / n).exists()]
        return lista + ([p.name for p in sorted(img.glob("matriz_*.png"))] if img.exists() else [])

    def tabela_recuperacao(self) -> list[dict]:
        arq = CFG.dir_resultados / "recuperacao.json"
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []

    def rodar_avaliacao(self, modelos: list[str], so_rec: bool, pensar: bool, ampliado: bool, pid: str | None = None):
        """Gerador de linhas do log (streaming para a interface). Cancelar (ou fechar a aba) encerra o processo."""
        if not self.trava_aval.acquire(blocking=False):
            yield "Já há uma avaliação em andamento; aguarde ela terminar.\n"
            return
        proc = None
        try:
            ctx = self.pedido(pid, "avaliação")
            try:
                ped = ctx.__enter__()
            except Ocupado as e:
                yield f"{e}\n"
                return
            try:
                cmd = [sys.executable, "-u", str(RAIZ / "scripts" / "avaliar.py")]
                if so_rec:
                    cmd.append("--so-recuperacao")
                elif modelos:
                    cmd += ["--modelos", *modelos]
                cmd += ["--pensar"] * bool(pensar) + ["--ampliado"] * bool(ampliado)
                yield "$ " + " ".join(cmd[1:]) + "\n"
                env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
                proc = subprocess.Popen(cmd, cwd=RAIZ, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace")
                for linha in proc.stdout:
                    if ped["cancelado"]:
                        proc.terminate()
                        yield "!! avaliação cancelada\n"
                        break
                    yield linha
                cod = proc.wait()
                if not ped["cancelado"]:
                    yield "== concluído ==\n" if cod == 0 else f"!! terminou com erro (código {cod})\n"
            finally:
                ctx.__exit__(None, None, None)
        finally:
            if proc and proc.poll() is None:  # aba fechada ou cancelado: não deixa o processo órfão
                proc.terminate()
            self.trava_aval.release()

    # ------------------------------------------------------------ ingestão
    @staticmethod
    def cadastradas() -> dict:
        try:
            return {f.norma_id: f for f in corpus.carregar_fontes()}
        except FileNotFoundError:
            return {}

    def cadastrada(self, nid: str) -> dict:
        f = self.cadastradas().get(nid.upper())
        if not f:
            raise KeyError(nid)
        d = f.dou or {}
        origem = "dou" if f.dou else "navegador" if f.navegador else "url" if f.url else "arquivo"
        return {"norma_id": f.norma_id, "tipo": f.tipo, "numero": f.numero, "ano": f.ano, "titulo": f.titulo,
                "data": f.data, "tema": f.tema or [], "origem": origem, "url": f.url, "dou_data": d.get("data", ""),
                "dou_paginas": ", ".join(map(str, d.get("paginas", []))), "dou_ancora": d.get("ancora", "")}

    def _fonte(self, c: dict):
        origem = c.get("origem", "arquivo")
        cad = self.cadastradas().get((c.get("norma_id") or "").strip().upper())
        f = ingestao.fonte_de_formulario(
            c.get("norma_id", ""), c.get("tipo", ""), c.get("numero", ""), int(c.get("ano") or 0),
            c.get("titulo", ""), c.get("data", ""), url=c.get("url", "") if origem in ("url", "navegador") else "",
            navegador=origem == "navegador", dou_data=c.get("dou_data", "") if origem == "dou" else "",
            dou_paginas=c.get("dou_paginas", ""), dou_ancora=c.get("dou_ancora", ""), tema=c.get("tema") or [],
            obs="enviada pela interface" if origem == "arquivo" else "")
        if cad:  # mantém relações curadas (regulamenta/disciplina)
            f.regulamenta, f.disciplina, f.urn = cad.regulamenta, cad.disciplina, cad.urn
        if not f.tipo or not f.numero or not f.ano or not f.titulo:
            raise ValueError("preencha tipo, número, ano e título")
        return f

    def ingerir(self, acao: str, campos: dict, arquivo: Path | None, pid: str | None = None) -> dict:
        self._exigir_indice()
        with self.pedido(pid, "pré-visualização" if acao == "previa" else "ingestão de documento"):
            return self._ingerir(acao, campos, arquivo)

    def _ingerir(self, acao: str, campos: dict, arquivo: Path | None) -> dict:
        if campos.get("origem", "arquivo") == "arquivo" and not arquivo:
            raise ValueError("escolha o arquivo")
        f = self._fonte(campos)
        with self.trava_indice:
            r = ingestao.previa(f, arquivo) if acao == "previa" else \
                ingestao.ingerir(self.rag.buscador, f, self.grafo, arquivo)
        return {"relatorio": r.markdown(), "amostra": list(r.amostra)}

    def remover(self, nid: str) -> str:
        self._exigir_indice()
        with self.trava_indice:
            return ingestao.remover(self.rag.buscador, nid, self.grafo).markdown()

    def recarregar(self) -> str:
        if not self.rag:
            self.carregar()
            return "Índice carregado." if self.rag else self.erro_indice
        with self.trava_indice:
            n = ingestao.recarregar(self.rag.buscador, self.grafo)
        return f"Índice relido do disco: {n} trechos."

    def sobre(self) -> str:
        e = self.estado()
        return f"""### CorregIA — legislação e entendimentos correcionais com IA local (protótipo)
* **Tudo local**: LLM no Ollama (`{e['llm_url']}`), embeddings `{e['embeddings'] or '-'}`, índice FAISS
  ({e['trechos']} trechos) + BM25 + ontologia RDF. `SIGILO={e['sigilo']}`.
* **Saem da máquina só** as buscas no DOU (termos para a Imprensa Nacional; `DOU_BUSCA={str(e['dou']).lower()}`) e,
  se houver chave, as consultas aos cadastros de sanções (Portal da Transparência). Evite dados pessoais nas buscas.
* **Fonte da verdade = acervo indexado** (legislação do Planalto, Base de Conhecimento da CGU e documentos internos
  ingeridos). A citação é anexada pelo sistema; sem evidência o assistente se abstém.
* **Precisão entre procedimentos**: IPS, sindicância investigativa, patrimonial e acusatória, PAD ordinário e sumário,
  PAR e TAC são conceitos distintos na ontologia; regra de um não é transposta para outro.
* **Não é parecer jurídico** nem decisão administrativa. Vigência e redação devem ser conferidas no Planalto/DOU.
* **LGPD**: CPF, NIT, NB e e-mail digitados são mascarados antes da busca. Não informe dados de investigados.
"""
