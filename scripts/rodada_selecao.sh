#!/usr/bin/env bash
# Rodada de escolha de modelo (D-48): baixa os candidatos e mede cada um no gabarito ampliado (71 perguntas) e nos
# 10 cenários do agente; no fim, o ranking ponderado (scripts/ranking_modelos.py). Sem supervisão:
#   setsid nohup scripts/rodada_selecao.sh > results/selecao/rodada.log 2>&1 &
# Trava de suspensão + vigia de temperatura: scripts/com_vigia.sh. Modelo que não baixa em ESPERA_H horas é pulado.
# Variáveis: CANDIDATOS (ordem = mais rápidos primeiro), ESPERA_H (padrão 6).
set -u
cd "$(dirname "$0")/.."
if [ -z "${PREVIDIA_VIGIA:-}" ]; then
    VIGIA_CSV=${VIGIA_CSV:-results/selecao/temperatura.csv} exec scripts/com_vigia.sh "$0" "$@"
fi
PY=.venv/bin/python; SAIDA=results/selecao; mkdir -p "$SAIDA"
export PYTHONUNBUFFERED=1
CANDIDATOS=${CANDIDATOS:-"qwen3.5:4b qwen3.5:9b gemma4:12b gpt-oss:20b qwen3.5:9b-q8_0 qwen3.5:9b-mtp-q8_0 gemma4:12b-it-q8_0 hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_XL"}
log() { echo "== $(date '+%F %T') $*"; }
tem() { ollama list | awk '{print $1}' | grep -qx "$1"; }

for m in $CANDIDATOS; do  # downloads em paralelo (rede), testes em série (GPU)
    tem "$m" || { scripts/baixar_modelos.sh "$m" > "$SAIDA/download_${m//[:\/]/_}.log" 2>&1 & }
done
limite=$(( $(date +%s) + ${ESPERA_H:-6} * 3600 ))
for m in $CANDIDATOS; do
    until tem "$m" && ! pgrep -f "[o]llama pull $m" >/dev/null; do
        [ "$(date +%s)" -ge "$limite" ] && break
        sleep 60
    done
    tem "$m" || { log "PULADO (não baixou): $m"; continue; }
    log "geração: $m"
    $PY scripts/avaliar.py --ampliado --saida "$SAIDA" --modelos "$m" 2>&1 | grep -E "acerto|AVISO|perguntas" || log "FALHOU geração: $m"
    log "agente: $m"
    $PY scripts/avaliar_agente.py --saida "$SAIDA" --modelos "$m" 2>&1 | grep -E "cenários ·|pulado" || log "FALHOU agente: $m"
    $PY scripts/ranking_modelos.py --pasta "$SAIDA" > /dev/null  # ranking parcial a cada modelo
done
log "ranking final"
$PY scripts/ranking_modelos.py --pasta "$SAIDA"
log "fim"
