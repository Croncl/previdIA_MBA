#!/usr/bin/env bash
# Instala o Firefox headless do Playwright com retry, sem deixar a máquina suspender.
#   scripts/instalar_navegador.sh [.venv/bin/python]
# Variáveis: TENTATIVAS (padrão 5), ESPERA inicial em s (padrão 15; dobra a cada falha).
set -u
cd "$(dirname "$0")/.."
PY=${1:-.venv/bin/python}
if [ -z "${PREVIDIA_ACORDADO:-}" ]; then
    PREVIDIA_ACORDADO=1 exec scripts/manter_acordado.sh "$0" "$PY"
fi
TENTATIVAS=${TENTATIVAS:-5}
espera=${ESPERA:-15}
for ((i = 1; i <= TENTATIVAS; i++)); do
    echo "== playwright install firefox (tentativa $i/$TENTATIVAS)"
    if timeout 1800 "$PY" -m playwright install firefox; then
        exit 0
    fi
    [ "$i" -eq "$TENTATIVAS" ] && break
    echo "   falhou; nova tentativa em ${espera}s"
    sleep "$espera"
    espera=$((espera * 2))
done
echo "Firefox não instalado; tente de novo com a rede estável" >&2
exit 1
