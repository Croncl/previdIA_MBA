#!/usr/bin/env bash
# Cria o atalho "CorregIA" no menu de aplicativos (abre com scripts/iniciar_corregia.sh).
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/corregia.desktop <<EOD
[Desktop Entry]
Type=Application
Name=CorregIA
Comment=Assistente correicional (sobe ao abrir, desliga ao fechar a aba)
Exec=bash "$RAIZ/scripts/iniciar_corregia.sh"
Icon=applications-office
Terminal=false
Categories=Office;
EOD
echo "Atalho criado: ~/.local/share/applications/corregia.desktop"
