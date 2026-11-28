"""Cliente de teste do servidor MCP do PrevidIA: sobe o servidor por stdio, lista e chama as ferramentas.

Uso:  python scripts/testar_mcp.py ["pergunta"]        (o índice precisa existir: scripts/construir_indice.py)
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _texto(res) -> str:
    return "\n".join(getattr(c, "text", str(c)) for c in getattr(res, "content", []) or [])


async def main(pergunta: str) -> None:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=["-m", "previdia.mcp_servidor"],
                                   env={**os.environ, "PYTHONPATH": str(RAIZ / "src")}, cwd=str(RAIZ))
    async with stdio_client(params) as (leitura, escrita), ClientSession(leitura, escrita) as s:
        await s.initialize()
        ferramentas = await s.list_tools()
        print("ferramentas:", [t.name for t in ferramentas.tools])
        r = await s.call_tool("consultar_normas", {"consulta": pergunta, "k": 3})
        print("\n== consultar_normas\n", _texto(r)[:1500])
        r = await s.call_tool("historico_artigo", {"norma_id": "LEI-8213-1991", "artigo": "25"})
        print("\n== historico_artigo LEI-8213-1991 art. 25\n", _texto(r)[:800])


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "carência aposentadoria por idade"))
