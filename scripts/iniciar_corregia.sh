#!/usr/bin/env bash
# Abre o CorregIA no Linux (Docker, Ollama da máquina): sobe o container se preciso e abre o navegador.
# Fechada a aba, o app se encerra em 30 s e o container para (docker-compose.local.yml).
# Atalho no menu: scripts/instalar_atalho_linux.sh
set -euo pipefail
cd "$(dirname "$0")/.."
URL=http://127.0.0.1:7861
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.local.yml)
avisar() { command -v notify-send >/dev/null && notify-send "CorregIA" "$1" || true; echo "$1"; }

estado=$(curl -s -m 2 "$URL/api/presenca/estado" || true)
if [[ "$estado" == *'"conectada": true'* || "$estado" == *'"conectada":true'* ]]; then
    avisar "O CorregIA já está aberto em outra janela. Ele funciona em uma janela por vez."
    exit 0
fi
if [[ -z "$estado" ]]; then
    curl -s -m 2 http://127.0.0.1:11434/api/version >/dev/null || avisar "Ollama não respondeu em 127.0.0.1:11434: o app abre sem o modelo."
    "${COMPOSE[@]}" up -d --no-deps app
    for _ in $(seq 240); do   # até 2 min
        curl -s -m 1 "$URL/api/presenca/estado" >/dev/null && break
        sleep 0.5
    done
fi
xdg-open "$URL" >/dev/null 2>&1 &
