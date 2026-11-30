# Escolha do LLM local (substitui o Phi-3 do template)

## Regra de decisão
A tabela abaixo é o **ponto de partida**; a escolha final sai do benchmark do notebook (seção 8.3) /
`scripts/avaliar.py --modelos ...`, com os mesmos critérios para todos: acerto geral, abstenção correta, citação
correta, JSON válido e latência mediana. Regra do LegIA0ff: modelo sem `tools` nas capacidades não vai para o agente
(conferir com `python scripts/verificar_modelos.py`). **Sempre confirme a tag com `ollama pull`** — as tags mudam.

## Por que MoE em CPU
Em CPU a geração é limitada pela banda de memória: cada token exige ler os pesos usados. Num *Mixture of Experts* o
roteador ativa só alguns especialistas por token, então um MoE de 8 B com ~1,5 B ativos gera quase na velocidade de
um modelo de 1,5 B, com a qualidade de um modelo maior. Ressalva: **a RAM precisa conter todos os parâmetros**.
Por isso "maior" não é automaticamente melhor em 16 GB: o MoE de 20 B ocupa ~14 GB e deixa a máquina sem folga.

## Primeiro benchmark (29/11/2026, índice com bge-m3, 41 perguntas)
Gabarito de 41 perguntas (33 respondíveis, 8 sem resposta), GPU integrada Radeon 780M via Vulkan, sem raciocínio.
Abstenção correta 100 % e JSON válido 100 % em todos. Agente: 10 cenários de várias mensagens
(`scripts/avaliar_agente.py`).

| Modelo | Acerto | Citação | Mediana | Agente | Situação |
|---|---|---|---|---|---|
| **`gemma4:12b`** | **63 %** | 70 % | 15 s | **10/10** (23/23, 28 s) | **padrão** (D-46) |
| `gemma4:12b-it-qat` | 63 % | 70 % | 21 s | 10/10 (23/23, 44 s) | mesmas perguntas certas e erradas do padrão, mais lento: não entrou na seleção |
| `qwen3.5:9b` | 63 % | **74 %** | 11 s | 7/10 (19/23, 29 s) | reserva: mais rápido no RAG |
| `hf.co/unsloth/Qwen3.8-27B` | 63 % | 73 % | 47 s | — | mesmo acerto, 4x mais lento |
| `gpt-oss:20b` | 59 % | 69 % | 9 s | **10/10** (23/23, 40 s) | perfil GPU; 2º no agente |
| `hf.co/unsloth/Qwen3.6-35B-A3B` | 56 % | 68 % | 9 s | pulado (23 GB + folga > memória livre) | removido (D-47) |
| `gemma4:e4b` | 54 % | 59 % | 4 s | 7/10 (índice e5) | removido (D-47) |
| `qwen3:14b` | 51 % | 59 % | 22 s | 9/10 (21/23, 80 s) | removido (D-47) |
| `phi3:mini` | 46 % | 56 % | 8 s | 2/10 (3/11; sem tools) | referência da disciplina; removido da máquina (D-47) |
| `lfm2.5:8b` | 41 % | 50 % | 3 s | 6/10 (18/23) | removido (D-47) |
| `qwen3.5:9b` com raciocínio | 20 % | 0 % | 151 s | — | inviável (D-45) |

Nenhum chega à meta (acerto ≥ 80 %, citação ≥ 85 %). Erros do `gemma4:12b`: 7 de recuperação (5 citações e 2
recusas por trecho certo ausente), 8 de geração (4 recusas indevidas, 3 citações erradas, 1 resposta incompleta).
O bge-m3 subiu o acerto dos modelos fortes (gemma4:12b 61 % → 63 %, qwen3.5:9b 56 % → 63 %, citação +5 a +15 p.p.)
e derrubou os fracos (phi3:mini 56 % → 46 %, citação 70 % → 56 %): com trechos melhores, a síntese pesa mais.
Diferença de uma pergunta = 3 p.p.: os três primeiros estão empatados no RAG; o agente desempata (gemma4:12b e
gpt-oss:20b com 10/10; o gemma acerta mais no RAG e é mais rápido no agente).

## Rodada de seleção (29/11/2026, gabarito ampliado, D-48)
71 perguntas (62 respondíveis: gabarito + propostas + DIRBEN, sem duplicatas), citação aceita também nas fontes
alternativas (`aceitos`), mais os 10 cenários do agente. Nota = 0,70 × acurácia + 0,30 × velocidade, com
acurácia = 0,75 × acerto RAG + 0,25 × agente e velocidade = min(1, 10 s / mediana) (`scripts/ranking_modelos.py`).
Rodada sob o vigia de temperatura (pausas a 90 °C), então as medianas incluem algum atraso térmico.

| # | Modelo | Nota | Acerto RAG | Citação | Agente | Mediana | Situação |
|---|---|---|---|---|---|---|---|
| 1 | `qwen3.5:4b` | **0,716** | 49 % | 61 % | 9/10 | **6,5 s** | mantido: leve e rápido (3,3 GB) |
| 2 | `qwen3.5:9b-mtp-q8_0` | 0,704 | **58 %** | 68 % | 7/10 | 10,8 s | **reserva** (maior acerto no RAG) |
| 3 | `qwen3.5:9b` | 0,672 | 52 % | 63 % | 7/10 | 10,9 s | removido: o MTP Q8 acerta mais no mesmo tempo |
| 4 | `gemma4:12b` | 0,666 | 55 % | 64 % | **10/10** | 14,8 s | **padrão** (maior acurácia entre os rápidos) |
| 5 | `qwen3.5:9b-q8_0` | 0,655 | 55 % | 67 % | 9/10 | 14,4 s | removido: o MTP Q8 é mais rápido e acerta mais |
| 6 | `gemma4:12b-it-q8_0` | 0,571 | 56 % | 66 % | 10/10 | 29,8 s | removido: 2x mais lento por +1 p.p. |
| 7 | `gpt-oss:20b` | 0,508 | 49 % | 60 % | 8/10 | 27,5 s | removido |
| 8 | `Qwen3.8-27B` (UD-Q4_K_XL) | 0,460 | 54 % | **75 %** | 8/10 | 77,6 s | removido: 5x mais lento |

Leitura: com 62 respondíveis, uma pergunta vale ~1,6 p.p.; os quatro primeiros estão a 3-6 perguntas um do outro.
O gabarito ampliado é mais difícil que o de 41 (as propostas e a DIRBEN cobrem normas menos citadas), por isso
todos caíram 5-10 p.p. A escolha segue o pedido de "acerto pesa mais que velocidade" e o uso real (a interface
conversa pelo agente): o `gemma4:12b` continua padrão por ter a maior acurácia (0,662) e 10/10 no agente; o
`qwen3.5:9b-mtp-q8_0` (predição de vários tokens, Q8) vira reserva por ter o maior acerto no RAG com 11 s; o
`qwen3.5:4b` fica como opção leve (máquinas com pouca memória ou respostas rápidas), 1º na nota ponderada.

**Conferência depois do D-50** (fonte sempre a norma; trecho de Perguntas e Respostas marcado ORIENTAÇÃO no
prompt), mesmo gabarito de 71 perguntas, `gemma4:12b`: acerto 55 % → 56 % (+1 pergunta), citação 64 % → 63 %,
recusa indevida 19 % → 16 %, abstenção 89 % (igual), JSON 100 %, mediana 14,8 s → 15,1 s; agente 10/10 (23/23,
30 s). Mudaram 5 perguntas (3 melhoraram, 2 pioraram), dentro da variação de uma rodada. Nenhuma resposta cita
Perguntas e Respostas como fonte (resultados em results/d50/).

## Perfis
| Perfil | Tag | Arquitetura | Memória (Q4) | Uso |
|---|---|---|---|---|
| CPU 16 GB — **padrão** | `gemma4:12b` | denso 12 B, tools, thinking | ~8 GB | gerador e agente (D-46) |
| CPU 16 GB — reserva | `qwen3.5:9b-mtp-q8_0` | denso 9,7 B, Q8 + MTP, tools | ~12 GB | maior acerto no RAG (D-48) |
| CPU 8 GB — leve | `qwen3.5:4b` | denso 4 B, tools | ~3,3 GB | o mais rápido; 9/10 no agente (D-48) |
| Referência da disciplina | `phi3:mini` | denso 3,8 B | ~2,3 GB | comparação obrigatória (justifica a troca) |
| GPU 6 GB + RAM 16 GB | `gpt-oss:20b` | MoE 21 B / 3,6 B ativos (MXFP4), tools | ~14 GB | o "20B": só com offload para a GPU; removido desta máquina (D-48) |
| Embedding | `bge-m3` | encoder XLM-R large, 568 M | ~1,2 GB | busca densa (D-44) |

Notas:
- **16 B**: não há MoE de 16 B na biblioteca oficial do Ollama com tools estáveis; os candidatos de 16 B
  (DeepSeek-V2-Lite, Moonlight) existem como GGUF de comunidade, sem tools confiáveis — fora do benchmark.
- **gpt-oss:20b** tem raciocínio sempre ativo (nível baixo/médio/alto): para RAG use nível baixo; espere mais tokens.
- **LFM2.5** (padrão até D-46) escrevia chamadas de função em formato próprio e ficou em último no benchmark.
- Variáveis do Ollama que fazem caber em 16 GB (já no `docker-compose.yml`): `OLLAMA_MAX_LOADED_MODELS=2` (LLM + embedding),
  `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, contexto 8k.

## Embeddings
Comparação só de recuperação (`scripts/comparar_embeddings.py`, 28/11/2026), mesmo corpus (7.007 trechos), mesmos
chunks e mesma busca. Células: hit@1 / hit@5 / MRR@10. "Híbrido" = BM25 + denso + ontologia (o sistema).

| Modelo | Dim | ms/consulta | Gabarito (33) denso | Gabarito híbrido | Propostas (11) híbrido | DIRBEN (18) híbrido |
|---|---|---|---|---|---|---|
| **`ollama:bge-m3`** (**padrão**, D-44) | 1024 | 33 | 0,30 / 0,64 / 0,46 | **0,55 / 0,79 / 0,65** | **0,73 / 1,00 / 0,85** | 0,22 / **0,44** / 0,29 |
| `ollama:embeddinggemma` | 768 | 23 | 0,24 / 0,61 / 0,41 | 0,48 / 0,79 / 0,62 | 0,64 / 1,00 / 0,80 | 0,11 / 0,33 / 0,22 |
| `ollama:qwen3-embedding:0.6b` | 1024 | 33 | 0,09 / 0,61 / 0,28 | 0,33 / 0,79 / 0,51 | 0,36 / 0,91 / 0,62 | 0,22 / 0,44 / 0,31 |
| `intfloat/multilingual-e5-base` | 768 | 21 | 0,21 / 0,55 / 0,35 | 0,33 / 0,79 / 0,52 | 0,55 / 0,91 / 0,73 | 0,17 / 0,39 / 0,27 |
| `intfloat/multilingual-e5-small` (anterior) | 384 | 9 | 0,27 / 0,55 / 0,40 | 0,42 / 0,67 / 0,55 | 0,55 / 1,00 / 0,72 | 0,28 / 0,33 / 0,31 |
| `ollama:snowflake-arctic-embed2` (30/11) | 1024 | 41 | 0,33 / 0,73 / 0,49 | 0,55 / **0,82** / 0,66 | 0,45 / 1,00 / 0,68 | 0,17 / 0,39 / 0,27 |
| `ollama:qwen3-embedding:4b` (30/11) | 2560 | 156 | 0,27 / 0,73 / 0,43 | 0,42 / **0,82** / 0,58 | 0,64 / 1,00 / 0,77 | **0,28** / 0,44 / **0,34** |
| `ollama:granite-embedding:278m` (30/11) | 768 | 20 | 0,21 / 0,42 / 0,30 | 0,33 / 0,70 / 0,50 | 0,36 / 0,91 / 0,61 | 0,11 / 0,28 / 0,18 |
| LSA (TF-IDF + SVD) | ≤256 | — | baseline clássico, sem download | | | |

- **Segunda rodada (30/11/2026, D-51)**: três candidatos do Ollama contra o bge-m3 medido de novo no mesmo script
  (bge-m3: 0,55 / 0,79 / 0,65 no gabarito, igual ao notebook). O bge-m3 continua padrão: o snowflake-arctic-embed2
  empata no hit@1 do gabarito e acerta uma pergunta a mais no hit@5, mas perde nas propostas (hit@1 0,45 x 0,73) e nas
  reservadas DIRBEN; o qwen3-embedding:4b perde 4 perguntas no hit@1 do gabarito, leva 82 min para indexar (bge-m3:
  11 min) e 156 ms por consulta; o granite-embedding:278m é o mais rápido (6 min) e o pior. O 8b ficou de fora: ~13 GB
  junto com o LLM não cabem com folga no perfil de 16 GB e a indexação levaria horas.
- Os do Ollama rodam em GGUF (F16) na GPU integrada (Vulkan) e usam o mesmo servidor do LLM; no Docker,
  `OLLAMA_MAX_LOADED_MODELS=2` (com 1, LLM e embedding se revezariam a cada pergunta). Ollama fora do ar ou
  modelo não baixado: cai no LSA com aviso. Voltar ao anterior: `RAG_EMB_MODEL=intfloat/multilingual-e5-small`
  e reindexar.
- Prompts de tarefa vão no texto (o Ollama não os aplica): Qwen3-Embedding com `Instruct: ...\nQuery:`,
  EmbeddingGemma com `task: search result | query:` / `title: none | text:`. Corte em 512 tokens para todos.
- Gabarito pequeno: uma pergunta move o hit@1 em 0,03 (33) ou 0,06 (18). O bge-m3 ganha nos dois conjuntos maiores
  com folga (≥ 0,12 no hit@1 e no hit@5) e perde uma pergunta no hit@1 das reservadas DIRBEN.
- `multilingual-e5-large-instruct` (2,2 GB) ficou de fora: a CDN do Hugging Face entregava ~20 KB/s por conexão
  nesta rede (DIARIO M21). Os do Ollama baixam do registro do Ollama, sem aceite de licença.

## Fontes consultadas (nov/2026)
- Biblioteca do Ollama: `lfm2.5` (8B-A1B e 24B-A2B), `gpt-oss:20b`.
- Guia oficial da OpenAI para gpt-oss no Ollama (20b recomendado com ≥ 16 GB de VRAM/memória unificada).
- LegIA0ff `docs/MODELOS.md` (triagem de tools e benchmark de 30 perguntas).

## GPU AMD integrada (Radeon 780M) — medido em 2026-11-28
O Ollama traz os backends ROCm (`rocm_v7_2`) e Vulkan, mas **descarta GPU integrada** por padrão ("dropping integrated
GPU; to enable, set OLLAMA_IGPU_ENABLE=1") e o ROCm não suporta gfx1103 oficialmente. Medido numa instância de teste:

| Modelo / tarefa | CPU | Vulkan (`OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1`) | ROCm (`HSA_OVERRIDE_GFX_VERSION=11.0.0` + iGPU) |
|---|---|---|---|
| phi3:mini, geração | 20,8 tok/s | **34,0 tok/s** | 25,6 tok/s |
| gpt-oss:20b, prompt do RAG (1.858 tok) | 91 tok/s | 399 tok/s | **550 tok/s** |
| gpt-oss:20b, geração | 8,1 tok/s | **19,3 tok/s** | 15,2 tok/s |
| gpt-oss:20b, **total por pergunta** | 35,2 s | **10,9 s** | 9,9 s |

Recomendado: **Vulkan** (empata no total, gera mais rápido, não depende de fingir outra GPU). Ativar no serviço:
`sudo systemctl edit ollama` → `[Service]` + `Environment="OLLAMA_VULKAN=1"` + `Environment="OLLAMA_IGPU_ENABLE=1"`,
`sudo systemctl restart ollama`; conferir com `ollama ps` ("100% GPU"). No container: `docker-compose.amd.yml`.
Cuidado ao medir: repetir o mesmo prompt reaproveita o cache do Ollama e infla a velocidade de leitura do prompt.

**Memória com GPU integrada (importante):** a iGPU não tem memória própria; o modelo "na GPU" fica fixado na RAM e
não pode ser liberado. Regra prática com 41 GB: tamanho do modelo + ~15 GB de uso normal + folga ≤ 41 GB. Modelos
grandes (ex.: Qwen3.6-35B-A3B, 23 GB) devem rodar na CPU com `use_mmap` (o benchmark faz isso sozinho,
`MARGEM_MEMORIA_GB`). No serviço, acrescente também `Environment="OLLAMA_CONTEXT_LENGTH=8192"` e
`Environment="OLLAMA_MAX_LOADED_MODELS=1"` (com GPU o contexto padrão sobe para 32k e o phi3:mini passa a ocupar 15 GB).
