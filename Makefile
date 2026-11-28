# Atalhos (Linux/WSL). Sem make: copie os comandos.
PY ?= .venv/bin/python

.PHONY: venv corpus indice avaliar app mcp mcp-teste notebook test docker-build docker-up docker-modelos docker-corpus docker-indice

venv:            ## ambiente local sem container (Python 3.11-3.13)
	python3 -m venv .venv
	.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
	.venv/bin/pip install -r requirements.txt
	test -f .env || cp .env.example .env

corpus:          ## baixa e extrai as normas de data/fontes.toml
	$(PY) scripts/baixar_corpus.py

indice:          ## chunks + embeddings + FAISS + ontologia
	$(PY) scripts/construir_indice.py

avaliar:         ## recuperação + geração (modelos da variável MODELOS)
	$(PY) scripts/avaliar.py --modelos $(or $(MODELOS),lfm2.5:8b gemma4:e4b phi3:mini)

app:
	$(PY) app/gradio_app.py

mcp:             ## servidor MCP (stdio) — normalmente quem sobe é o cliente MCP
	PYTHONPATH=src $(PY) -m previdia.mcp_servidor

mcp-teste:       ## sobe o servidor MCP e chama as ferramentas
	$(PY) scripts/testar_mcp.py

notebook:
	$(PY) -m jupyter lab notebooks/

test:
	$(PY) -m pytest -q tests

docker-build:
	docker compose build app

docker-up:
	docker compose up -d ollama app

docker-modelos:
	docker compose --profile setup run --rm modelos

docker-corpus:
	docker compose run --rm app python scripts/baixar_corpus.py

docker-indice:
	docker compose run --rm app python scripts/construir_indice.py
