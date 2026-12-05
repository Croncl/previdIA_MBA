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

INSTRUCOES = ("Servidor RAG local da legislação correcional (Lei 8.112, Lei 9.784, Código Penal, Lei 12.846, "
              "Portaria Normativa CGU 27/2022, notas técnicas CGU) e do núcleo previdenciário (Lei 8.213, IN 128). "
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


def criar_servidor(buscador=None, grafo=None, k_max: int = 8, dados=None):
    """`dados`: função que devolve (buscador, grafo) atuais — usada no main() para recarregar o índice quando a
    ingestão incremental (Gradio ou scripts/ingerir.py) o altera no disco."""
    srv = _classe_servidor()(name="previdia", instructions=INSTRUCOES)
    atuais = dados or (lambda: (buscador, grafo))

    @srv.tool()
    def consultar_normas(consulta: str, k: int = 4, historico: bool = False) -> dict:
        """Busca trechos (artigos) nos normativos do INSS: busca híbrida FAISS + BM25 + sinônimos da ontologia.

        Args:
            consulta: frase curta com termos técnicos (ex.: 'carência aposentadoria por idade').
            k: número de trechos (1 a 8).
            historico: true inclui normas revogadas (regra de época passada; vêm marcadas vigente=false).
        Returns:
            'texto' (bloco numerado) e 'trechos' (rotulo, norma_id, artigo, texto, alterado).
        """
        txt, art = F.consultar_normas(atuais()[0], consulta, min(max(int(k), 1), k_max),
                                      historico=True if historico else None)
        return {"texto": txt, "trechos": art}

    @srv.tool()
    def historico_artigo(norma_id: str, artigo: str) -> str:
        """Alterações, inclusões e revogações registradas para um artigo, com a evidência literal.

        Args:
            norma_id: identificador da norma (ex.: 'LEI-8213-1991').
            artigo: número do artigo (ex.: '25' ou '29-A').
        """
        return F.historico_artigo(atuais()[1], norma_id, artigo)

    @srv.tool()
    def relacoes_norma(norma_id: str) -> str:
        """Relações de uma norma com as demais (regulamenta, altera, revoga, inclui, cita).

        Args:
            norma_id: identificador da norma (ex.: 'DEC-3048-1999').
        """
        return F.relacoes_norma(atuais()[1], norma_id)

    return srv


class DadosRecarregaveis:
    """Índice + ontologia, relidos do disco quando indice_meta.json muda (ingestão feita por outro processo)."""

    def __init__(self, pasta=None):
        from .config import CFG

        self.meta = (pasta or CFG.dir_indice) / "indice_meta.json"
        self.marca, self.buscador, self.grafo = None, None, None

    def __call__(self):
        from . import ingestao, pipeline

        marca = self.meta.stat().st_mtime if self.meta.exists() else None
        if self.buscador is None:
            rag, self.grafo = pipeline.carregar()
            self.buscador = rag.buscador
        elif marca != self.marca:
            ingestao.recarregar(self.buscador, self.grafo)
        self.marca = marca
        return self.buscador, self.grafo


def main() -> None:
    dados = DadosRecarregaveis()
    dados()  # carrega já na partida (o 1º pedido do cliente não espera ~10 s)
    criar_servidor(dados=dados).run()  # stdio


if __name__ == "__main__":
    main()
