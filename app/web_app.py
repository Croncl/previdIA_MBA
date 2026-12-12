"""Interface web do CorregIA (substitui o Gradio no branch correicional): FastAPI + uma página HTML/CSS/JS própria,
sem dependências externas no navegador (funciona sem internet). Leiaute em rem: aumentar a letra reflui a página
em vez de estourar a tela.

Uso:  python app/web_app.py            -> http://127.0.0.1:7861   (WEB_HOST / WEB_PORTA no .env)
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
sys.path.insert(0, str(RAIZ / "src"))

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from presenca import Presenca  # noqa: E402
from previdia.config import CFG  # noqa: E402

WEB = RAIZ / "app" / "web"
app = FastAPI(title="CorregIA", docs_url="/api/docs", redoc_url=None)
MAX_UPLOAD = 100 * 1024 * 1024  # 100 MB por arquivo na ingestão


def _pedido_em_andamento() -> bool:
    p = _SERVICO.pedido_atual if _SERVICO else None
    return bool(p and not p["cancelado"])


# Uma aba por vez e, com DESLIGAR_SEM_ABA=<s> (o lançador do Windows usa 30), desligar sem aba aberta (app/presenca.py)
PRESENCA = Presenca(desligar_apos=float(__import__("os").environ.get("DESLIGAR_SEM_ABA", "0") or 0),
                    ocupado=_pedido_em_andamento)

# ---------------------------------------------------------------- segurança do servidor (ver docs/SEGURANCA.md)
# Nomes aceitos no cabeçalho Host: protege contra DNS rebinding (um site malicioso apontando um domínio para
# 127.0.0.1 para falar com esta API pelo navegador da vítima). WEB_HOSTS_PERMITIDOS acrescenta nomes (vírgula).
HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]", "testserver", CFG.web_host} | {
    h.strip() for h in __import__("os").environ.get("WEB_HOSTS_PERMITIDOS", "").split(",") if h.strip()}
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; connect-src 'self'; font-src 'self' data:; object-src 'none'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'")
CABECALHOS = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
              "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin",
              "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()"}


def _nome_host(valor: str) -> str:
    valor = (valor or "").strip().lower()
    if valor.startswith("["):  # [::1]:7861
        return valor.split("]")[0] + "]"
    return valor.rsplit(":", 1)[0] if valor.count(":") == 1 else valor


@app.middleware("http")
async def seguranca_http(request, call_next):
    from fastapi.responses import JSONResponse
    from previdia.seguranca import registrar

    host = _nome_host(request.headers.get("host", ""))
    if host and host not in HOSTS and host.strip("[]") not in HOSTS:
        registrar("host_recusado", host=host, caminho=request.url.path)
        return JSONResponse({"detail": "host não permitido"}, status_code=400)
    aba = request.headers.get("x-aba")
    if aba and request.url.path.startswith("/api/") and not request.url.path.startswith("/api/presenca") \
            and not PRESENCA.pode_usar(aba):
        return JSONResponse({"detail": "Esta aba foi desativada: o CorregIA está em uso em outra aba ou janela.",
                             "aba_desativada": True}, status_code=409)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origem = request.headers.get("origin")
        if origem and origem != "null":  # pedido de alteração vindo de OUTRO site (CSRF): recusado
            from urllib.parse import urlparse
            if (urlparse(origem).hostname or "") not in HOSTS:
                registrar("origem_recusada", origem=origem, caminho=request.url.path)
                return JSONResponse({"detail": "origem não permitida"}, status_code=403)
    resposta = await call_next(request)
    for k, v in CABECALHOS.items():
        resposta.headers.setdefault(k, v)
    return resposta
app.mount("/estatico", StaticFiles(directory=WEB), name="estatico")
_SERVICO = None


def srv():
    """Carrega o serviço (índice, ontologia, modelos) na primeira chamada: a página abre na hora."""
    global _SERVICO
    if _SERVICO is None:
        from servico import Servico
        _SERVICO = Servico()
    return _SERVICO


def _erro(e: Exception):
    from servico import Cancelado, Ocupado
    if isinstance(e, HTTPException):
        raise e
    if isinstance(e, Ocupado):
        raise HTTPException(409, str(e)) from e
    if isinstance(e, Cancelado):
        raise HTTPException(409, "pedido cancelado") from e
    status = 400 if isinstance(e, (ValueError, KeyError)) else 503
    raise HTTPException(status, f"{type(e).__name__}: {e}") from e


# ---------------------------------------------------------------- página
@app.get("/", response_class=HTMLResponse)
def pagina():
    """index.html com ?v=<data de modificação> nos estáticos: o navegador não usa CSS/JS velho do cache."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for nome in ("app.css", "app.js"):
        versao = int((WEB / nome).stat().st_mtime)
        html = html.replace(f"/estatico/{nome}\"", f"/estatico/{nome}?v={versao}\"")
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/api/estado")
def estado():
    return srv().estado()


@app.get("/api/sobre", response_class=PlainTextResponse)
def sobre():
    return srv().sobre()


# ---------------------------------------------------------------- agente e conversas
class Mensagem(BaseModel):
    msg: str
    chat_id: str | None = None
    modelo: str | None = None


def _pid(request: Request) -> str | None:
    return request.headers.get("x-pedido")


@app.get("/api/presenca")
async def presenca(aba: str, anterior: str = "", assumir: bool = False):
    """Conexão permanente da aba (SSE): garante uma aba por vez e mostra ao servidor que o navegador está aberto."""
    cab = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    fila = PRESENCA.entrar(aba[:64], anterior[:64], assumir)
    if fila is None:
        return StreamingResponse(iter(['event: ocupado\ndata: {}\n\n']), media_type="text/event-stream", headers=cab)
    return StreamingResponse(PRESENCA.fluxo(aba[:64], fila), media_type="text/event-stream", headers=cab)


@app.post("/api/presenca/sair")
async def presenca_sair(aba: str):
    PRESENCA.liberar(aba[:64])
    return {"ok": True}


@app.get("/api/presenca/estado")
def presenca_estado():
    return PRESENCA.estado()


@app.get("/api/pedido")
def pedido():
    return srv().estado_pedido()


@app.post("/api/pedido/{pid}/cancelar")
def cancelar(pid: str):
    return srv().cancelar(pid)


@app.post("/api/conversar")
def conversar(m: Mensagem, request: Request):
    try:
        return srv().conversar(m.msg, m.chat_id, m.modelo, pid=_pid(request))
    except Exception as e:
        _erro(e)


@app.get("/api/chats")
def chats():
    return srv().listar_chats()


@app.get("/api/chats/sugestoes")
def sugestoes_chats():
    """Grupos de conversas do mesmo assunto (procedimento), para sugerir junção. Antes de /api/chats/{chat_id}."""
    return srv().sugestoes_chats()


@app.get("/api/chats/{chat_id}")
def abrir_chat(chat_id: str):
    try:
        return srv().abrir_chat(chat_id)
    except FileNotFoundError as e:
        raise HTTPException(404, "conversa não encontrada") from e


class Juntar(BaseModel):
    ids: list[str]


@app.post("/api/chats/comparar")
def comparar_chats(j: Juntar):
    try:
        return srv().comparar_chats(j.ids)
    except Exception as e:
        _erro(e)


@app.post("/api/chats/juntar")
def juntar_chats(j: Juntar):
    try:
        return srv().juntar_chats(j.ids)
    except Exception as e:
        _erro(e)


@app.get("/api/chats/{chat_id}/exportar")
def exportar_chat(chat_id: str, baixar: bool = False):
    try:
        texto, nome = srv().exportar_chat(chat_id)
    except FileNotFoundError as e:
        raise HTTPException(404, "conversa não encontrada") from e
    cab = {"Content-Disposition": f'attachment; filename="{nome}"'} if baixar else {}
    return PlainTextResponse(texto, media_type="text/markdown; charset=utf-8", headers=cab)


@app.delete("/api/chats/{chat_id}")
def excluir_chat(chat_id: str):
    srv().excluir_chat(chat_id)
    return {"ok": True}


@app.post("/api/chats/{chat_id}/desfazer")
def desfazer(chat_id: str):
    try:
        return srv().desfazer(chat_id)
    except Exception as e:
        _erro(e)


# ---------------------------------------------------------------- consulta RAG
class Consulta(BaseModel):
    pergunta: str
    modelo: str | None = None
    k: int = 5
    temperatura: float = 0.1
    max_tokens: int = 400
    estilo: str = "json"
    modo: str = "hibrido"
    usar_limiar: bool = True
    revogadas: bool = False


@app.post("/api/consultar")
def consultar(c: Consulta, request: Request):
    try:
        return srv().consultar(**c.model_dump(), pid=_pid(request))
    except Exception as e:
        _erro(e)


# ---------------------------------------------------------------- DOU, procedimentos, sanções
@app.get("/api/dou")
def buscar_dou(termos: str, secao: str = "2", ano: int | None = None, inicio: str = "01/01", fim: str = "31/12",
               pagina: int = 1):
    try:
        return srv().buscar_dou(termos, secao, ano, inicio, fim, pagina)
    except Exception as e:
        _erro(e)


@app.get("/api/dou/anos")
def buscar_dou_anos(termos: str, ano_ini: int, ano_fim: int, secao: str = "2", inicio: str = "01/01",
                    fim: str = "31/12"):
    try:
        return srv().buscar_dou_anos(termos, secao, ano_ini, ano_fim, inicio, fim)
    except Exception as e:
        _erro(e)


@app.get("/api/dou/pagina", response_class=PlainTextResponse)
def ler_dou(data: str, pagina: int, jornal: int, foco: str = ""):
    try:
        return srv().ler_dou(data, pagina, jornal, foco)
    except Exception as e:
        _erro(e)


@app.get("/api/procedimentos")
def procedimentos():
    return srv().procedimentos()


class ConsultaTransparencia(BaseModel):
    params: dict = {}
    pagina: int = 1


@app.get("/api/transparencia")
def consultas_transparencia():
    return srv().consultas_transparencia()


@app.get("/api/transparencia/orgaos")
def orgaos(q: str = ""):
    """Busca aproximada na lista de órgãos do SIAPE (baixada uma vez, cache local de 30 dias)."""
    try:
        return srv().buscar_orgaos(q)
    except Exception as e:
        _erro(e)


@app.post("/api/transparencia/{consulta}")
def transparencia(consulta: str, c: ConsultaTransparencia):
    """POST (não GET): CPF/CNPJ vão no corpo, nunca na URL (que pode parar em log ou histórico)."""
    try:
        return srv().transparencia(consulta, c.params, c.pagina)
    except Exception as e:
        _erro(e)


# ---------------------------------------------------------------- configurações (só da própria máquina)
def _so_local(request: Request):
    """Gravar no .env só a partir desta máquina (loopback) ou da rede do Docker (o compose publica a porta só em
    127.0.0.1 do host). Pedido vindo de outra máquina da rede: recusado."""
    import ipaddress
    host = request.client.host if request.client else ""
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip in ipaddress.ip_network("172.16.0.0/12"):  # 172.16/12 = redes do Docker
            return
    except ValueError:
        if host in ("testclient", "localhost"):
            return
    raise HTTPException(403, "configuração só pode ser alterada na própria máquina")


class Modelo(BaseModel):
    modelo: str


@app.get("/api/config/modelos")
def modelos():
    return srv().info_modelos()


@app.post("/api/config/modelo")
def definir_modelo(m: Modelo, request: Request):
    _so_local(request)
    try:
        return srv().definir_modelo(m.modelo)
    except Exception as e:
        _erro(e)


@app.post("/api/config/descarregar")
def descarregar(m: Modelo, request: Request):
    _so_local(request)
    try:
        return srv().descarregar_modelo(m.modelo)
    except Exception as e:
        _erro(e)


class Chave(BaseModel):
    chave: str = ""


@app.post("/api/config/transparencia")
def salvar_chave(c: Chave, request: Request):
    _so_local(request)
    try:
        return srv().salvar_chave_transparencia(c.chave)
    except Exception as e:
        _erro(e)


@app.get("/api/seguranca/eventos")
def eventos_seguranca(request: Request, limite: int = 30):
    """Eventos de segurança registrados nesta máquina (injeção bloqueada, conteúdo suspeito, host/origem recusados,
    configuração alterada). Só da própria máquina."""
    _so_local(request)
    from previdia.seguranca import eventos
    return eventos(min(max(limite, 1), 200))


@app.post("/api/config/transparencia/testar", response_class=PlainTextResponse)
def testar_chave(request: Request):
    _so_local(request)
    try:
        return srv().testar_chave_transparencia()
    except Exception as e:
        _erro(e)


# ---------------------------------------------------------------- ontologia
@app.get("/api/normas")
def normas():
    return srv().normas()


@app.get("/api/ontologia/relacoes")
def relacoes(norma: str = ""):
    return srv().relacoes(norma)


@app.get("/api/ontologia/grafo", response_class=HTMLResponse)
def grafo(norma: str = ""):
    return srv().grafo_html(norma)


@app.get("/api/ontologia/historico")
def historico(norma_id: str, artigo: str):
    return srv().historico(norma_id, artigo)


class Sparql(BaseModel):
    consulta: str


@app.post("/api/ontologia/sparql")
def sparql(q: Sparql):
    try:
        return srv().sparql(q.consulta)
    except Exception as e:
        _erro(e)


# ---------------------------------------------------------------- avaliação
class Avaliacao(BaseModel):
    modelos: list[str] = []
    so_recuperacao: bool = False
    pensar: bool = False
    ampliado: bool = False


@app.post("/api/avaliacao")
def avaliar(a: Avaliacao, request: Request):
    return StreamingResponse(srv().rodar_avaliacao(a.modelos, a.so_recuperacao, a.pensar, a.ampliado, _pid(request)),
                             media_type="text/plain; charset=utf-8")


@app.get("/api/avaliacao")
def resultados():
    return {"imagens": srv().imagens_avaliacao(), "recuperacao": srv().tabela_recuperacao()}


@app.get("/resultados/img/{nome}")
def imagem(nome: str):
    p = (CFG.dir_resultados / "img" / Path(nome).name)
    if not p.exists() or p.suffix.lower() not in (".png", ".jpg", ".svg"):
        raise HTTPException(404)
    return FileResponse(p)


# ---------------------------------------------------------------- ingestão
@app.get("/api/ingestao/cadastradas")
def cadastradas():
    return sorted(srv().cadastradas())


@app.get("/api/ingestao/cadastradas/{nid}")
def cadastrada(nid: str):
    try:
        return srv().cadastrada(nid)
    except KeyError as e:
        raise HTTPException(404, "não cadastrada") from e


@app.post("/api/ingestao")
def ingerir(acao: str = Form("previa"), norma_id: str = Form(""), tipo: str = Form(""), numero: str = Form(""),
            ano: str = Form(""), titulo: str = Form(""), data: str = Form(""), tema: str = Form(""),
            origem: str = Form("arquivo"), url: str = Form(""), dou_data: str = Form(""), dou_paginas: str = Form(""),
            dou_ancora: str = Form(""), arquivo: UploadFile | None = File(None), request: Request = None):
    campos = {"norma_id": norma_id, "tipo": tipo, "numero": numero, "ano": ano, "titulo": titulo, "data": data,
              "tema": [t for t in tema.split(",") if t], "origem": origem, "url": url, "dou_data": dou_data,
              "dou_paginas": dou_paginas, "dou_ancora": dou_ancora}
    tmp = None
    try:
        if arquivo is not None and arquivo.filename:
            tmp = Path(tempfile.mkdtemp()) / Path(arquivo.filename).name  # nome original: vira o documento_id
            total = 0
            with tmp.open("wb") as f:
                while bloco := arquivo.file.read(1 << 20):
                    total += len(bloco)
                    if total > MAX_UPLOAD:
                        raise HTTPException(413, f"arquivo maior que {MAX_UPLOAD // (1024 * 1024)} MB")
                    f.write(bloco)
        return srv().ingerir(acao, campos, tmp, pid=_pid(request) if request else None)
    except Exception as e:
        _erro(e)
    finally:
        if tmp:
            shutil.rmtree(tmp.parent, ignore_errors=True)


@app.delete("/api/ingestao/normas/{nid}")
def remover(nid: str):
    try:
        return {"relatorio": srv().remover(nid)}
    except Exception as e:
        _erro(e)


@app.post("/api/ingestao/recarregar")
def recarregar():
    return {"relatorio": srv().recarregar()}


def atualizar_base_em_segundo_plano(dias: float) -> None:
    """Ao iniciar: confere a Base da CGU (scripts/atualizar_base.py, no máximo a cada `dias`) e, se o índice
    foi reconstruído, relê do disco. Roda em outro processo: a busca e o chat seguem enquanto isso."""
    import os
    import subprocess
    import threading

    def tarefa():
        try:
            try:  # no lançador do Windows, sys.stdout é o arquivo de log
                sys.stdout.flush()
                saida = sys.stdout.fileno()
            except (AttributeError, OSError, ValueError):
                saida = subprocess.DEVNULL
            r = subprocess.run([sys.executable, str(RAIZ / "scripts" / "atualizar_base.py"), "--dias", f"{dias:g}"],
                               cwd=RAIZ, stdout=saida, stderr=subprocess.STDOUT,
                               creationflags=0x08000000 if os.name == "nt" else 0)
            if r.returncode == 10:
                print("Base atualizada: " + srv().recarregar(), flush=True)
        except Exception as e:
            print(f"atualização da Base não rodou: {type(e).__name__}: {e}", flush=True)

    threading.Thread(target=tarefa, name="atualizar-base", daemon=True).start()


def servir(host: str | None = None, porta: int | None = None) -> None:
    """Sobe o servidor. Com DESLIGAR_SEM_ABA, ele se encerra sozinho quando não houver aba aberta."""
    import uvicorn

    servidor = uvicorn.Server(uvicorn.Config(app, host=host or CFG.web_host, port=porta or CFG.web_porta,
                                             log_level="warning", timeout_graceful_shutdown=5))
    PRESENCA.ao_ocioso = lambda: setattr(servidor, "should_exit", True)
    PRESENCA.iniciar_vigia()
    dias = float(__import__("os").environ.get("ATUALIZAR_BASE_DIAS", "0") or 0)
    if dias > 0:
        atualizar_base_em_segundo_plano(dias)
    print(f"CorregIA em http://{host or CFG.web_host}:{porta or CFG.web_porta}", flush=True)
    try:
        servidor.run()
    finally:
        PRESENCA.parar_vigia()
    if not servidor.started:
        raise SystemExit(f"não foi possível abrir a porta {porta or CFG.web_porta} (outro programa já a usa?)")


if __name__ == "__main__":
    servir()
