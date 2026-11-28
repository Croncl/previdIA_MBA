"""Preenche docs/relatorio_modelo.md com os números da execução -> results/relatorio_final.md."""
from __future__ import annotations

import time
from pathlib import Path
from string import Template

from .config import RAIZ


def tabela(linhas: list[dict], colunas: list[str], titulos: list[str] | None = None) -> str:
    if not linhas:
        return "_(não executado)_"
    titulos = titulos or colunas
    cab = "| " + " | ".join(titulos) + " |\n|" + "---|" * len(colunas)
    corpo = "\n".join("| " + " | ".join(_fmt(x.get(c)) for c in colunas) + " |" for x in linhas)
    return f"{cab}\n{corpo}"


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.3f}" if v < 1.0001 else f"{v:.1f}"
    return "" if v is None else str(v).replace("|", "/").replace("\n", " ")


def exemplos(linhas: list[dict], filtro, n: int = 3) -> str:
    sel = [x for x in linhas if filtro(x)][:n]
    if not sel:
        return "_(nenhum caso nesta execução)_"
    return "\n\n".join(f"**{x['id']} — {x['pergunta']}**  \ncausa: `{x['causa']}` · fontes: "
                       f"{', '.join(x['fontes']) or '-'}\n\n> " + x["resposta"].replace("\n", "\n> ")[:900]
                       for x in sel)


def gerar(valores: dict, destino: Path) -> Path:
    modelo = Template((RAIZ / "docs" / "relatorio_modelo.md").read_text(encoding="utf-8"))
    texto = modelo.safe_substitute({"data": time.strftime("%d/%m/%Y %H:%M"), **valores})
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")
    return destino
