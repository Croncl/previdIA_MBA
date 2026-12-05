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

from previdia.config import CFG  # noqa: E402

WEB = RAIZ / "app" / "web"
app = FastAPI(title="CorregIA", docs_url="/api/docs", redoc_url=None)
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
            with tmp.open("wb") as f:
                shutil.copyfileobj(arquivo.file, f)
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


if __name__ == "__main__":
    import uvicorn
    print(f"CorregIA em http://{CFG.web_host}:{CFG.web_porta}")
    uvicorn.run(app, host=CFG.web_host, port=CFG.web_porta, log_level="warning")
