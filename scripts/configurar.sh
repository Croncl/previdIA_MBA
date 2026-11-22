#!/usr/bin/env bash
# Linux/Debian: cria .venv (Python 3.11), instala o pacote e registra o kernel Jupyter.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"

if command -v python3.11 >/dev/null 2>&1; then
  python3.11 -m venv .venv
  INSTALAR="python -m pip"
elif command -v uv >/dev/null 2>&1; then
  uv venv --python 3.11 .venv
  INSTALAR="uv pip"
else
  echo "Instale o uv: curl -LsSf https://astral.sh/uv/install.sh | sh"; exit 1
fi

source .venv/bin/activate
$INSTALAR install -e ".[opcional]"
python -m ipykernel install --user --name inss-iag --display-name "Python (inss-iag)"
[ -f .env ] || cp .env.example .env
echo "Pronto. Rode: source .venv/bin/activate && pytest"
