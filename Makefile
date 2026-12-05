# Atalhos (Linux/WSL). Sem make: copie os comandos.
PY ?= .venv/bin/python
# tarefas longas rodam sem deixar a máquina suspender (scripts/manter_acordado.sh)
ACORDADO := scripts/manter_acordado.sh
PIP_RETRY := --retries 10 --timeout 60

.PHONY: venv navegador modelos corpus indice avaliar app mcp mcp-teste notebook test docker-build docker-up docker-modelos docker-corpus docker-indice

venv:            ## ambiente local sem container (Python 3.11-3.13)
	python3 -m venv .venv
	$(ACORDADO) .venv/bin/pip install $(PIP_RETRY) torch --index-url https://download.pytorch.org/whl/cpu
	$(ACORDADO) .venv/bin/pip install $(PIP_RETRY) -r requirements.txt
	test -f .env || cp .env.example .env

navegador:       ## Firefox headless do Playwright (fontes com navegador = true), com retry
	scripts/instalar_navegador.sh $(PY)

modelos:         ## modelos do Ollama com retry (MODELOS="gemma4:12b phi3:mini" para escolher)
	scripts/baixar_modelos.sh $(MODELOS)

corpus:          ## baixa e extrai as normas de data/fontes.toml
	$(ACORDADO) $(PY) scripts/baixar_corpus.py

indice:          ## chunks + embeddings + FAISS + ontologia
	$(ACORDADO) $(PY) scripts/construir_indice.py

avaliar:         ## recuperação + geração (modelos da variável MODELOS)
	$(ACORDADO) $(PY) scripts/avaliar.py --modelos $(or $(MODELOS),gemma4:12b qwen3.5:9b-mtp-q8_0 qwen3.5:4b phi3:mini)

app:             ## interface web (http://127.0.0.1:7861)
	$(PY) app/web_app.py

cgu:             ## acervo da Base de Conhecimento da CGU (manuais, normativos, entendimentos)
	$(ACORDADO) $(PY) scripts/baixar_cgu.py --copiar-previdenciario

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
	docker compose run --rm app python scripts/baixar_cgu.py --copiar-previdenciario
	docker compose run --rm app python scripts/baixar_corpus.py

docker-indice:
	docker compose run --rm app python scripts/construir_indice.py
