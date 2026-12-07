"""Tarefas do instalador do Windows que ficam mais seguras em Python do que em PowerShell (só biblioteca padrão).

    python apoio.py juntar-fontes <fontes.toml de antes> <fontes.toml novo>
        Na atualização, o fontes.toml vem novo do repositório; as fontes que o usuário ingeriu pelo app (acrescentadas
        no fim do arquivo antigo, ver previdia/ingestao.py) voltam para o fim do novo. Nada é apagado.
    python apoio.py gravar-env <.env> <.env.example> CHAVE=valor [...]
        Cria o .env a partir do exemplo (se faltar) e grava/troca as chaves.
    python apoio.py baixar-hf <repositório do Hugging Face>
        Baixa um modelo para o cache (HF_HOME). Usa o huggingface_hub do ambiente do CorregIA.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RX_ID = re.compile(r'^\s*norma_id\s*=\s*"([^"]+)"', re.M)


def blocos(texto: str) -> list[str]:
    """Cada entrada [[norma]] do toml, com o texto de antes da 1ª como cabeçalho (não é bloco)."""
    partes = re.split(r"(?m)^(?=\[\[norma\]\])", texto)
    return [p for p in partes if p.lstrip().startswith("[[norma]]")]


def juntar_fontes(antigo: Path, novo: Path) -> int:
    if not antigo.is_file() or not novo.is_file():
        return 0
    texto_novo = novo.read_text(encoding="utf-8")
    ids_novo = set(RX_ID.findall(texto_novo))
    faltam = [b for b in blocos(antigo.read_text(encoding="utf-8"))
              if (m := RX_ID.search(b)) and m.group(1) not in ids_novo]
    if faltam:
        sep = "" if texto_novo.endswith("\n\n") else ("\n" if texto_novo.endswith("\n") else "\n\n")
        novo.write_text(texto_novo + sep + "".join(b if b.endswith("\n") else b + "\n" for b in faltam),
                        encoding="utf-8")
    return len(faltam)


def gravar_env(env: Path, exemplo: Path, pares: list[str]) -> None:
    if not env.exists():
        env.write_text(exemplo.read_text(encoding="utf-8") if exemplo.exists() else "", encoding="utf-8")
    linhas = env.read_text(encoding="utf-8").splitlines()
    for par in pares:
        chave, _, valor = par.partition("=")
        nova = f"{chave}={valor}"
        idx = [i for i, ln in enumerate(linhas) if re.match(rf"\s*{re.escape(chave)}\s*=", ln)]
        if idx:
            linhas[idx[0]] = nova
            for i in reversed(idx[1:]):
                del linhas[i]
        else:
            linhas.append(nova)
    env.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def main(args: list[str]) -> int:
    if len(args) >= 3 and args[0] == "juntar-fontes":
        n = juntar_fontes(Path(args[1]), Path(args[2]))
        print(f"{n} fonte(s) ingerida(s) pelo usuário mantida(s)")
        return 0
    if len(args) >= 4 and args[0] == "gravar-env":
        gravar_env(Path(args[1]), Path(args[2]), args[3:])
        return 0
    if len(args) == 2 and args[0] == "baixar-hf":
        from huggingface_hub import snapshot_download
        print(snapshot_download(args[1]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
