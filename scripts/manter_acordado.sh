#!/usr/bin/env bash
# Roda um comando impedindo a suspensão/ociosidade da máquina enquanto ele durar (download do corpus, índice,
# benchmark, ollama pull). O bloqueio some sozinho quando o comando termina (ou é interrompido).
#   scripts/manter_acordado.sh python scripts/construir_indice.py
#   scripts/manter_acordado.sh make avaliar
# Linux com systemd: systemd-inhibit. macOS: caffeinate. Sem nenhum dos dois: roda normal e avisa.
set -u
[ $# -ge 1 ] || { echo "uso: $0 comando [args...]" >&2; exit 2; }
motivo="PrevidIA: $(basename "$1") ${2:-}"
if command -v systemd-inhibit >/dev/null 2>&1; then
    exec systemd-inhibit --what=sleep:idle --who=previdia --why="$motivo" --mode=block "$@"
elif command -v caffeinate >/dev/null 2>&1; then
    exec caffeinate -dimsu "$@"
else
    echo "aviso: sem systemd-inhibit/caffeinate; a máquina pode suspender durante a tarefa" >&2
    exec "$@"
fi
