"""Servidor MCP próprio do PrevidIA (herdado do mcp_cgu do LegIA0ff): expõe as ferramentas do agente.

Ferramentas: consultar_normas · historico_artigo · relacoes_norma (mesma lógica de ferramentas.py).
Transporte stdio: roda na máquina, sem porta aberta e sem internet (compatível com SIGILO=sigiloso).

Uso:
  python -m previdia.mcp_servidor            (com src/ no PYTHONPATH; o índice precisa existir)
  python scripts/testar_mcp.py               (cliente de teste: lista e chama as ferramentas)

Registro num cliente MCP (ex.: Claude Desktop, Claude Code, LangChain MCP adapters):
  {"command": "<raiz>/.venv/bin/python", "args": ["-m", "previdia.mcp_servidor"],
   "env": {"PYTHONPATH": "<raiz>/src"}}
Os trechos voltam com rótulo norma/artigo: o cliente deve citar a partir deles, não da memória do modelo.
"""
from __future__ import annotations

from . import ferramentas as F

INSTRUCOES = ("Servidor RAG local de normativos do INSS e da Previdência (Lei 8.213, Dec 3.048, EC 103, IN 128...). "
              "Use consultar_normas com frases curtas e termos técnicos; cite norma e artigo pelo campo 'rotulo' "
              "dos trechos. historico_artigo mostra alterações com evidência literal; a vigência deve ser "
              "confirmada no texto oficial (Planalto/DOU). Não é parecer jurídico.")


def _classe_servidor():
    try:  # mcp >= 2: FastMCP virou MCPServer
        from mcp.server.mcpserver import MCPServer
        return MCPServer
    except ImportError:  # mcp 1.x
        from mcp.server.fastmcp import FastMCP
        return FastMCP


def criar_servidor(buscador, grafo=None, k_max: int = 8):
    srv = _classe_servidor()(name="previdia", instructions=INSTRUCOES)

    @srv.tool()
    def consultar_normas(consulta: str, k: int = 4) -> dict:
        """Busca trechos (artigos) nos normativos do INSS: busca híbrida FAISS + BM25 + sinônimos da ontologia.

        Args:
            consulta: frase curta com termos técnicos (ex.: 'carência aposentadoria por idade').
            k: número de trechos (1 a 8).
        Returns:
            'texto' (bloco numerado) e 'trechos' (rotulo, norma_id, artigo, texto, alterado).
        """
        txt, art = F.consultar_normas(buscador, consulta, min(max(int(k), 1), k_max))
        return {"texto": txt, "trechos": art}

    @srv.tool()
    def historico_artigo(norma_id: str, artigo: str) -> str:
        """Alterações, inclusões e revogações registradas para um artigo, com a evidência literal.

        Args:
            norma_id: identificador da norma (ex.: 'LEI-8213-1991').
            artigo: número do artigo (ex.: '25' ou '29-A').
        """
        return F.historico_artigo(grafo, norma_id, artigo)

    @srv.tool()
    def relacoes_norma(norma_id: str) -> str:
        """Relações de uma norma com as demais (regulamenta, altera, revoga, inclui, cita).

        Args:
            norma_id: identificador da norma (ex.: 'DEC-3048-1999').
        """
        return F.relacoes_norma(grafo, norma_id)

    return srv


def main() -> None:
    from . import pipeline

    rag, grafo = pipeline.carregar()
    criar_servidor(rag.buscador, grafo).run()  # stdio


if __name__ == "__main__":
    main()
