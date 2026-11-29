#!/usr/bin/env bash
# Rodada longa sem supervisão: comparação de embeddings, benchmark de geração dos modelos novos (com e sem
# raciocínio), avaliação do agente, gráficos e resumo. Uma etapa que falha não derruba as seguintes.
#   setsid nohup scripts/rodada_noturna.sh > results/noite/rodada.log 2>&1 &
# Trava: systemd-inhibit (suspensão, ociosidade, tampa, botão de suspender) enquanto o script durar. Bloquear a
# tela é seguro; encerrar a sessão também (o Ollama é serviço do sistema e o script roda desacoplado), mas a
# tela de login de alguns ambientes tem suspensão própria — prefira bloquear.
# Vigia de temperatura (k10temp/Tctl, a mesma pastilha da GPU integrada): a cada 30 s grava
# results/noite/temperatura.csv; a TEMP_MAX °C (padrão 90) pausa os testes (SIGSTOP) até cair a TEMP_RETOMA
# (padrão 80). Pausas ficam no log (a latência medida daquela pergunta inclui a pausa).
# Variáveis: MODELOS_LLM (padrão "gemma4:12b qwen3.5:9b"), PENSAR (padrão "qwen3.5:9b"), EMB_OLLAMA e EMB_HF
# (embeddings: os do Ollama baixam rápido e vão primeiro; os do HF baixam em paralelo a noite toda e são medidos
# no fim), ESPERA_DOWNLOAD_H (padrão 4), FIM_HF (hora limite para o download do HF, padrão 08:00).
set -u
cd "$(dirname "$0")/.."
if [ -z "${PREVIDIA_NOITE:-}" ] && command -v systemd-inhibit >/dev/null; then
    PREVIDIA_NOITE=1 exec systemd-inhibit --what=sleep:idle:handle-lid-switch:handle-suspend-key \
        --who=previdia --why="PrevidIA: rodada noturna" --mode=block "$0" "$@"
fi
PY=.venv/bin/python
DIR=results/noite; mkdir -p "$DIR"
MODELOS_LLM=${MODELOS_LLM:-"gemma4:12b qwen3.5:9b"}
PENSAR=${PENSAR:-"qwen3.5:9b"}
TEMP_MAX=${TEMP_MAX:-90}; TEMP_RETOMA=${TEMP_RETOMA:-80}
export HF_HUB_DISABLE_XET=1 PYTHONUNBUFFERED=1
log() { echo "== $(date '+%F %T') $*"; }

sensor() {  # caminho do hwmon pelo nome (o número muda entre boots)
    for h in /sys/class/hwmon/hwmon*; do [ "$(cat "$h/name" 2>/dev/null)" = "$1" ] && echo "$h/temp1_input"; done
}
CPU=$(sensor k10temp); GPU=$(sensor amdgpu)
vigia() {
    local pausado=0 c g
    echo "hora,cpu_c,gpu_c,pausado" > "$DIR/temperatura.csv"
    while :; do
        c=$(( $(cat "$CPU" 2>/dev/null || echo 0) / 1000 )); g=$(( $(cat "$GPU" 2>/dev/null || echo 0) / 1000 ))
        echo "$(date +%T),$c,$g,$pausado" >> "$DIR/temperatura.csv"
        if [ "$pausado" = 0 ] && [ "$c" -ge "$TEMP_MAX" ]; then
            pkill -STOP -f "^$PY scripts/" && pausado=1 && log "TEMPERATURA ${c} °C >= $TEMP_MAX: testes pausados"
        elif [ "$pausado" = 1 ] && [ "$c" -le "$TEMP_RETOMA" ]; then
            pkill -CONT -f "^$PY scripts/"; pausado=0; log "temperatura ${c} °C: testes retomados"
        fi
        sleep 30
    done
}
[ -n "$CPU" ] && { vigia & VIGIA=$!; trap 'kill $VIGIA 2>/dev/null; pkill -CONT -f "^$PY scripts/"' EXIT; } \
    || log "aviso: sensor k10temp não encontrado; sem vigia de temperatura"

etapa() {  # etapa <nome> <comando...>
    local nome=$1; shift
    log "início: $nome"
    if "$@"; then log "ok: $nome"; else log "FALHOU ($?): $nome"; fi
}

log "rodada noturna | LLM: $MODELOS_LLM | raciocínio: $PENSAR | sensores: ${CPU:-?} ${GPU:-?}"
EMB_OLLAMA=${EMB_OLLAMA:-"bge-m3 qwen3-embedding:0.6b embeddinggemma"}
EMB_HF=${EMB_HF:-"intfloat/multilingual-e5-base"}
# shellcheck disable=SC2086
$PY scripts/comparar_embeddings.py --so-baixar --modelos $EMB_HF > "$DIR/download_hf.log" 2>&1 &
DL_HF=$!
# shellcheck disable=SC2086
etapa "download dos embeddings do Ollama" scripts/baixar_modelos.sh $EMB_OLLAMA
# shellcheck disable=SC2086
etapa "comparação de embeddings (Ollama)" $PY scripts/comparar_embeddings.py --modelos \
    intfloat/multilingual-e5-small $(printf 'ollama:%s ' $EMB_OLLAMA)

faltam() { for m in $MODELOS_LLM $PENSAR; do ollama list | awk '{print $1}' | grep -qx "$m" || echo "$m"; done; }
limite=$(( $(date +%s) + ${ESPERA_DOWNLOAD_H:-4} * 3600 ))
while [ -n "$(faltam)" ] || pgrep -x ollama -a | grep -q " pull "; do
    [ "$(date +%s)" -ge "$limite" ] && { log "download não terminou; seguem só os modelos presentes"; break; }
    sleep 60
done
presentes() { for m in "$@"; do ollama list | awk '{print $1}' | grep -qx "$m" && echo "$m"; done; }
LLM=$(presentes $MODELOS_LLM | xargs); PEN=$(presentes $PENSAR | xargs)
log "modelos presentes: ${LLM:-nenhum} | com raciocínio: ${PEN:-nenhum}"

# shellcheck disable=SC2086
[ -n "$LLM" ] && etapa "geração sem raciocínio" $PY scripts/avaliar.py --modelos $LLM
# shellcheck disable=SC2086
[ -n "$PEN" ] && etapa "geração com raciocínio" $PY scripts/avaliar.py --modelos $PEN --pensar
# shellcheck disable=SC2086
[ -n "$LLM" ] && etapa "agente (cenários)" $PY scripts/avaliar_agente.py --modelos $LLM

fim_hf=$(date -d "${FIM_HF:-08:00}" +%s); [ "$fim_hf" -lt "$(date +%s)" ] && fim_hf=$((fim_hf + 86400))
while kill -0 $DL_HF 2>/dev/null && [ "$(date +%s)" -lt "$fim_hf" ]; do sleep 60; done
if kill -0 $DL_HF 2>/dev/null; then
    kill $DL_HF; log "download do HF não terminou até ${FIM_HF:-08:00}: fica para outra rodada (é retomado)"
else
    # shellcheck disable=SC2086
    etapa "comparação de embeddings (HF)" $PY scripts/comparar_embeddings.py --modelos $EMB_HF
fi

etapa "gráficos e resumo" $PY - <<'EOF'
import json, sys
from pathlib import Path
sys.path.insert(0, "src")
from previdia import avaliacao as av
res = Path("results")
resumos = [json.loads(p.read_text(encoding="utf-8"))["resumo"] for p in sorted(res.glob("geracao_*.json"))]
av.grafico_causas(resumos, res / "img" / "causas.png")
av.grafico_modelos(resumos, res / "img" / "modelos.png")
ln = ["# Rodada noturna", "", "## Geração (gabarito)", "",
      "| modelo | acerto | abstenção | citação | recusa indevida | JSON | mediana s | aprovado |", "|---|---|---|---|---|---|---|---|"]
for m in sorted(resumos, key=lambda m: -m["acerto_geral"]):
    ln.append(f"| {m['config']} | {m['acerto_geral']:.0%} | {m['abstencao_correta']:.0%} | {m['citacao_correta']:.0%} | "
              f"{m['recusa_indevida']:.0%} | {m['json_valido']:.0%} | {m['mediana_s']} | {'sim' if m['aprovado'] else 'não'} |")
emb = res / "embeddings.json"
if emb.exists():
    e = json.loads(emb.read_text(encoding="utf-8"))
    cols = list(next(iter(e.values()))["metricas"])
    ln += ["", "## Embeddings (hit@1 / hit@5 / MRR@10)", "", "| modelo | dim | ms/consulta | " + " | ".join(cols) + " |",
           "|---" * (len(cols) + 3) + "|"]
    for mod, r in e.items():
        ln.append(f"| {mod} | {r['dim']} | {r['ms_por_consulta']} | " + " | ".join(
            f"{v['hit@1']:.2f} / {v['hit@5']:.2f} / {v['mrr@10']:.2f}" for v in r["metricas"].values()) + " |")
ag = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(res.glob("agente_*.json"))]
if ag:
    ln += ["", "## Agente (cenários)", "", "| modelo | cenários ok | verificações | mediana s |", "|---|---|---|---|"]
    ln += [f"| {r['modelo']} | {r['passaram']}/{r['cenarios']} | {r['verificacoes_ok']} | {r['mediana_s']} |" for r in ag]
(res / "noite" / "resumo.md").write_text("\n".join(ln) + "\n", encoding="utf-8")
print("\n".join(ln))
EOF
t=$(cut -d, -f2 "$DIR/temperatura.csv" 2>/dev/null | tail -n +2 | sort -n | tail -1)
log "fim | temperatura máxima da CPU: ${t:-?} °C"
