# Cria o ambiente conda inss-iag (Python 3.11), instala o pacote e registra o kernel Jupyter.
$ErrorActionPreference = "Stop"
$envNome = "inss-iag"
conda create -n $envNome python=3.11 -y
conda run -n $envNome python -m pip install --upgrade pip
conda run -n $envNome python -m pip install -e ".[opcional]"
conda run -n $envNome python -m ipykernel install --user --name $envNome --display-name "Python ($envNome)"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Write-Host "`nProximo: ollama pull gemma4:e4b ; ollama pull phi3 ; ollama list (conferir tag do reserva Nemotron)"
Write-Host "Depois: conda activate $envNome ; pytest ; python scripts/smoke.py"
