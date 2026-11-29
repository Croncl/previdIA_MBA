#!/usr/bin/env bash
# Roda um comando sem deixar a máquina suspender e com vigia de temperatura da CPU.
#   scripts/com_vigia.sh python scripts/avaliar.py --modelos gemma4:12b
# Trava: systemd-inhibit (suspensão, ociosidade, tampa, botão de suspender) enquanto o comando durar.
# Vigia (k10temp/Tctl — a GPU integrada está na mesma pastilha): a cada 30 s grava $VIGIA_CSV (padrão
# results/noite/temperatura.csv); a TEMP_MAX °C (padrão 90) pausa os testes (SIGSTOP nos processos
# ".venv/bin/python scripts/...") até cair a TEMP_RETOMA (padrão 80). Pausas aparecem no terminal; a latência
# medida da pergunta em curso inclui a pausa. Na rodada de 28/11, a codificação na CPU chegou a 90 °C a cada
# ~2 min e voltou a 45 °C em 30 s.
set -u
[ $# -ge 1 ] || { echo "uso: $0 comando [args...]" >&2; exit 2; }
cd "$(dirname "$0")/.."
if [ -z "${PREVIDIA_VIGIA:-}" ] && command -v systemd-inhibit >/dev/null; then
    PREVIDIA_VIGIA=1 exec systemd-inhibit --what=sleep:idle:handle-lid-switch:handle-suspend-key \
        --who=previdia --why="PrevidIA: $(basename "$1") ${2:-}" --mode=block "$0" "$@"
fi
TEMP_MAX=${TEMP_MAX:-90}; TEMP_RETOMA=${TEMP_RETOMA:-80}
CSV=${VIGIA_CSV:-results/noite/temperatura.csv}; mkdir -p "$(dirname "$CSV")"
ALVO="^.venv/bin/python scripts/"
log() { echo "== $(date '+%F %T') $*"; }
sensor() {  # caminho do hwmon pelo nome (o número muda entre boots)
    for h in /sys/class/hwmon/hwmon*; do [ "$(cat "$h/name" 2>/dev/null)" = "$1" ] && echo "$h/temp1_input"; done
}
CPU=$(sensor k10temp); GPU=$(sensor amdgpu)
vigia() {
    local pausado=0 c g
    [ -s "$CSV" ] || echo "hora,cpu_c,gpu_c,pausado" > "$CSV"
    while :; do
        c=$(( $(cat "$CPU" 2>/dev/null || echo 0) / 1000 )); g=$(( $(cat "$GPU" 2>/dev/null || echo 0) / 1000 ))
        echo "$(date '+%F %T'),$c,$g,$pausado" >> "$CSV"
        if [ "$pausado" = 0 ] && [ "$c" -ge "$TEMP_MAX" ]; then
            pkill -STOP -f "$ALVO" && pausado=1 && log "TEMPERATURA ${c} °C >= $TEMP_MAX: testes pausados"
        elif [ "$pausado" = 1 ] && [ "$c" -le "$TEMP_RETOMA" ]; then
            pkill -CONT -f "$ALVO"; pausado=0; log "temperatura ${c} °C: testes retomados"
        fi
        sleep 30
    done
}
if [ -n "$CPU" ]; then
    vigia & VIGIA=$!
    trap 'kill $VIGIA 2>/dev/null; pkill -CONT -f "$ALVO"' EXIT
else
    log "aviso: sensor k10temp não encontrado; sem vigia de temperatura"
fi
"$@"
