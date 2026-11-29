#!/usr/bin/env bash
# Baixa os modelos do Ollama com retry (o ollama retoma o download parcial) e sem deixar a máquina suspender.
#   scripts/baixar_modelos.sh                       # modelos do benchmark (docs/MODELOS.md)
#   scripts/baixar_modelos.sh gemma4:12b phi3:mini  # só estes
# Variáveis: TENTATIVAS (padrão 8), ESPERA inicial em s (padrão 15; dobra a cada falha, até 300 s).
set -u
cd "$(dirname "$0")/.."
if [ -z "${PREVIDIA_ACORDADO:-}" ]; then
    PREVIDIA_ACORDADO=1 exec scripts/manter_acordado.sh "$0" "$@"
fi
MODELOS=("$@"); [ ${#MODELOS[@]} -gt 0 ] || MODELOS=(bge-m3 gemma4:12b qwen3.5:9b-mtp-q8_0 qwen3.5:4b phi3:mini)
TENTATIVAS=${TENTATIVAS:-8}; ESPERA=${ESPERA:-15}
falhou=()
for m in "${MODELOS[@]}"; do
    espera=$ESPERA
    for ((i = 1; i <= TENTATIVAS; i++)); do
        echo "== $m (tentativa $i/$TENTATIVAS) $(date +%T)"
        if ollama pull "$m"; then echo "== $m ok"; break; fi
        if [ "$i" -eq "$TENTATIVAS" ]; then falhou+=("$m"); break; fi
        echo "   falhou; nova tentativa em ${espera}s (o download parcial é aproveitado)"
        sleep "$espera"; espera=$((espera * 2)); [ "$espera" -gt 300 ] && espera=300
    done
done
ollama list
[ ${#falhou[@]} -eq 0 ] || { echo "não baixados: ${falhou[*]}" >&2; exit 1; }
