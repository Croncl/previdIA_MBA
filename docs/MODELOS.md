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

## Perfis
| Perfil | Tag | Arquitetura | Memória (Q4) | Uso |
|---|---|---|---|---|
| CPU 16 GB — **padrão** | `lfm2.5:8b` | MoE 8,3 B / ~1,5 B ativos, tools | ~5,5 GB | gerador e agente |
| CPU 16 GB — reserva | `gemma4:12b` | denso 12 B, tools, thinking | ~8 GB (download) | substituiu o `gemma4:e4b` (D-42): IFBench 74 % (maior entre os pequenos na Artificial Analysis), AA-LCR 64 % |
| CPU 16 GB — candidato | `qwen3.5:9b` | denso 9,7 B, tools, thinking | ~6,6 GB (download) | τ²-Bench 87 %/85 % (ferramentas), AA-LCR 70 %; IFBench 67 % com raciocínio, 38 % sem — medir nos dois modos |
| Referência da disciplina | `phi3:mini` | denso 3,8 B | ~2,3 GB | comparação obrigatória (justifica a troca) |
| GPU 6 GB + RAM 16 GB | `gpt-oss:20b` | MoE 21 B / 3,6 B ativos (MXFP4), tools | ~14 GB | o "20B": só com offload para a GPU |
| GPU 6 GB + RAM 16 GB | `lfm2.5:24b` | MoE 24 B / ~2 B ativos | ~15 GB | experimental |

Notas:
- **16 B**: não há MoE de 16 B na biblioteca oficial do Ollama com tools estáveis; os candidatos de 16 B
  (DeepSeek-V2-Lite, Moonlight) existem como GGUF de comunidade, sem tools confiáveis — fora do benchmark.
- **gpt-oss:20b** tem raciocínio sempre ativo (nível baixo/médio/alto): para RAG use nível baixo; espere mais tokens.
- **LFM2.5** escreve chamadas de função em formato próprio; o template do Ollama converte. Se o agente falhar
  nas ferramentas, use `gemma4:12b` no agente e mantenha o LFM no RAG (que não usa tools, usa JSON Schema).
- Variáveis do Ollama que fazem caber em 16 GB (já no `docker-compose.yml`): `OLLAMA_MAX_LOADED_MODELS=1`,
  `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, contexto 8k.

## Embeddings
| Modelo | Dim | Tamanho | Observação |
|---|---|---|---|
| `intfloat/multilingual-e5-small` (**padrão**) | 384 | ~120 MB | rápido em CPU; prefixos query/passage |
| `intfloat/multilingual-e5-base` | 768 | ~1,1 GB | comparar se sobrar tempo (reindexar) |
| `BAAI/bge-m3` | 1024 | ~2,3 GB | 8k tokens; lento em CPU |
| LSA (TF-IDF + SVD) | ≤256 | 0 | baseline clássico, sem download |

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
