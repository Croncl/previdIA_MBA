import asyncio

import pytest

pytest.importorskip("mcp")

from previdia import mcp_servidor, ontologia  # noqa: E402


def _texto(res) -> str:
    if hasattr(res, "content"):  # mcp >= 2: CallToolResult
        conteudo = res.content
    else:  # mcp 1.x: sequência de conteúdos ou (conteúdos, estruturado)
        conteudo = res[0] if isinstance(res, tuple) else res
    return "\n".join(getattr(c, "text", str(c)) for c in conteudo)


def test_servidor_mcp_expoe_e_executa_ferramentas(buscador, chunks):
    srv = mcp_servidor.criar_servidor(buscador, ontologia.construir(chunks))
    nomes = {t.name for t in asyncio.run(srv.list_tools())}
    assert nomes == {"consultar_normas", "historico_artigo", "relacoes_norma"}
    r = _texto(asyncio.run(srv.call_tool("consultar_normas", {"consulta": "carência programada", "k": 2})))
    assert "Lei 9.999/2020" in r
    h = _texto(asyncio.run(srv.call_tool("historico_artigo", {"norma_id": "LEI-9999-2020", "artigo": "2"})))
    assert "Redação dada" in h
