# DECISOES (ADR curto)

Modelo de bloco:
```
## ADR-NN - Titulo
- Data: AAAA-MM-DD | Status: aceita/substituida
- Contexto: ...
- Decisao: ...
- Consequencias: ...
```

## ADR-01 - Ollama como servidor de LLM local
- Data: 2026-11-22 | Status: aceita
- Contexto: dados do INSS nao podem sair da maquina; precisamos de API compativel com OpenAI para trocar de modelo sem mudar codigo.
- Decisao: Ollama em http://localhost:11434/v1, acessado pelo SDK `openai`. Politica de sigilo em `llm.endpoint_local`: com SIGILO diferente de `publico`, qualquer host fora de loopback e bloqueado (falha fechada).
- Consequencias: execucao 100% local; `num_ctx` via endpoint /v1 pode ser ignorado, entao sera fixado e medido no M05 (Modelfile ou OLLAMA_CONTEXT_LENGTH).

## ADR-02 - Modelo padrao gemma4:e4b, com phi3 como referencia obrigatoria
- Data: 2026-11-22 | Status: aceita
- Contexto: baseline LegIA0ff (30 perguntas + 6 controles, criterios D-17): gemma4:e4b 100% consulta, 93,3% acerto, mediana 11,9 s, 0 erros; Nemotron Q4_K_M 90,0% e 13,6 s; qwen2.5:3b 3,3% (descartado). A disciplina sugere Phi-3.
- Decisao: padrao `gemma4:e4b` (gerador e agente); reserva Nemotron (tag a confirmar com `ollama list`); `phi3` mantido como referencia da disciplina. Benchmark curto no M06 e M09 (mesmas perguntas, temperatura 0,1) com JSON valido %, fidelidade de citacao, recusa sem evidencia e latencia mediana. `qwen2.5:3b` apenas smoke test do servidor.
- Consequencias: a troca de Phi-3 por gemma4 precisa ser justificada no relatorio com esses numeros.
