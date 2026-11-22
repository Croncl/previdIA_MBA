# inss-iag
MBA - disciplina IAG. T1: RAG (FAISS) sobre a IN 128 do INSS. T2: agente com humano no circuito. Execucao 100% local.

## Setup (Windows 11, PowerShell)
```
.\scripts\configurar.ps1
conda activate inss-iag
ollama pull gemma4:e4b ; ollama pull phi3
pytest
python scripts/smoke.py
```
Decisoes em `docs/DECISOES.md`, erros em `docs/DIARIO.md`. Sem dados reais de segurados.
