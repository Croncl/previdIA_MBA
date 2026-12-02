# Graph Report - previdIA_MBA  (2026-12-02)

## Corpus Check
- 71 files · ~115,611 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 14 file(s) not represented in the graph (top: .bat 4, (none) 3, .jsonl 3)

## Summary
- 1001 nodes · 1946 edges · 52 communities (44 shown, 8 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 126 edges (avg confidence: 0.91)
- Token cost: 117,814 input · 0 output

## Graph Freshness
- Built from commit: `705994eb`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Utilitários e scripts gerais
- Agente LangGraph
- Índice e empacotamento
- Embeddings densos
- Embeddings LSA/TF-IDF
- Ferramentas e ontologia RDF
- Chunking por artigo
- Pipeline RAG
- Testes do agente
- Interface Gradio
- Avaliação
- Testes do Portal IN
- Cliente LLM e sigilo
- Decisões de arquitetura
- MODELOS.md
- Ontologia e hierarquia normativa
- Histórico de chats
- Configuração
- pathlib
- Conferência com a Câmara
- Scripts de avaliação e MCP
- README e funcionalidades
- Relatório e gabarito
- Compose AMD (iGPU)
- Dependências
- Relatorio_PrevidIA_FGV_98dc419a.md
- Compose: serviço modelos
- Compose GPU NVIDIA
- Compose: serviço notebook
- Importação de perguntas oficiais
- Avaliação do agente
- Rodada noturna
- Gerador do relatório
- Ajustes do Ollama
- Fontes DOU e Portal IN
- gerar_relatorio.js
- Compose: serviço ollama
- Integração SEI
- Ranking de modelos
- Vigia de temperatura
- Rodada de seleção
- Compose: env_file
- Compose: ambiente
- Iniciar no Windows
- CLAUDE.md
- Baixar modelos
- Instalar navegador
- Manter acordado
- Grupo 48
- mcp_servidor.py
- Relatório executivo e técnico (template)
- comparar_embeddings.py

## God Nodes (most connected - your core abstractions)
1. `Buscador` - 40 edges
2. `CodificadorLSA` - 26 edges
3. `Chunk` - 20 edges
4. `LLMLocal` - 17 edges
5. `construir()` - 16 edges
6. `construir()` - 15 edges
7. `chunks_por_artigo()` - 15 edges
8. `_doc()` - 14 edges
9. `ingerir()` - 13 edges
10. `tokenizar()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `Ontologia RDF/SKOS/PROV-O` --references--> `rdflib`  [INFERRED]
  docs/ONTOLOGIA.md → requirements.txt
- `LLMFalso` --uses--> `Geracao`  [INFERRED]
  tests/conftest.py → src/previdia/llm.py
- `consultar()` --uses--> `LLMLocal`  [INFERRED]
  app/gradio_app.py → src/previdia/llm.py
- `avaliar()` --uses--> `LLMLocal`  [INFERRED]
  scripts/avaliar_agente.py → src/previdia/llm.py
- `buscador()` --uses--> `CodificadorLSA`  [INFERRED]
  tests/conftest.py → src/previdia/embeddings.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Ferramentas do agente/MCP** — readme_consultar_normas, readme_historico_artigo, readme_relacoes_norma, readme_resumir_trecho, readme_buscar_web [EXTRACTED 1.00]
- **Busca híbrida FAISS+BM25+RRF+ontologia** — readme_faiss_indexflatip, readme_bm25, readme_rrf, docs_ontologia_expansor, docs_modelos_bge_m3 [EXTRACTED 1.00]
- **Seleção de LLMs locais** — docs_modelos_gemma4_12b, docs_modelos_qwen3_5_9b_mtp, docs_modelos_qwen3_5_4b, docs_modelos_phi3_mini, docs_modelos_gpt_oss_20b, docs_modelos_ranking_modelos [EXTRACTED 1.00]

## Communities (52 total, 8 thin omitted)

### Community 0 - "Utilitários e scripts gerais"
Cohesion: 0.05
Nodes (42): baixar_modelo(), _faixa(), baixar(), baixar_dou(), baixar_renderizado(), _baixar_renderizado(), uma_vez(), carregar_documentos() (+34 more)

### Community 1 - "Agente LangGraph"
Cohesion: 0.05
Nodes (35): _cfg(), citadas(), conversar(), conversar_detalhado(), criar_ferramentas(), criar_ferramentas_web(), buscar_url(), buscar_web() (+27 more)

### Community 2 - "Índice e empacotamento"
Cohesion: 0.06
Nodes (27): Resultado, tokenizar(), comparar_com_taxonomia(), grafico_contingencia(), grafico_zipf(), tfidf_por_grupo(), tokens(), topicos() (+19 more)

### Community 3 - "Embeddings densos"
Cohesion: 0.07
Nodes (12): busca_manual(), Codificador, CodificadorOllama, CodificadorST, codificar_corpus(), criar_codificador(), carregar(), configurar_buscador() (+4 more)

### Community 4 - "Embeddings LSA/TF-IDF"
Cohesion: 0.08
Nodes (24): CodificadorLSA, Buscador, referencias(), recarregar(), test_limite_por_norma_abre_espaco_para_outras(), test_peso_por_tipo_reordena_lei_antes_de_portaria(), ambiente(), test_salvar_e_recarregar_do_disco() (+16 more)

### Community 5 - "Ferramentas e ontologia RDF"
Cohesion: 0.07
Nodes (27): _artefato(), consultar_normas(), historico_artigo(), _marca(), relacoes_norma(), sem_acento(), canon(), carregar() (+19 more)

### Community 6 - "Chunking por artigo"
Cohesion: 0.08
Nodes (24): _blocos_fora_de_artigo(), carregar_chunks(), Chunk, chunks_por_artigo(), anexos(), chunks_por_janela(), chunks_por_pergunta(), _curto() (+16 more)

### Community 7 - "Pipeline RAG"
Cohesion: 0.06
Nodes (19): consultar(), interpretar_saida(), RAG, buscador(), chunks(), doc_teste(), llm_falso(), LLMFalso (+11 more)

### Community 8 - "Testes do agente"
Cohesion: 0.06
Nodes (24): _consulta(), _grafo(), ModeloFalso, test_agente_bloqueia_injecao(), test_agente_consulta_e_cita(), test_fonte_escrita_pelo_modelo_e_removida(), test_forca_consulta_quando_responde_de_memoria(), test_guardrail_saida_e_nao_encontrei() (+16 more)

### Community 9 - "Interface Gradio"
Cohesion: 0.11
Nodes (26): abrir_conversa(), _cadastradas(), conversar(), desfazer_turno(), _detalhes(), excluir_conversa(), _executar(), filtrar_norma() (+18 more)

### Community 10 - "Avaliação"
Cohesion: 0.11
Nodes (21): avaliar_geracao(), avaliar_recuperacao(), calibrar_limiar(), carregar_gabarito(), carregar_gabarito_ampliado(), causa_raiz(), citacao_aceita(), grafico_causas() (+13 more)

### Community 11 - "Testes do Portal IN"
Cohesion: 0.09
Nodes (20): _doc(), test_alteradora_nao_cria_artigo_falso_com_texto_citado(), test_alteradora_sem_artigos_cai_em_paragrafos(), test_artigo_colado_no_titulo_do_pdf(), test_artigo_inteiro_riscado_mantem_rotulo_e_a_nota_nao_gruda_no_anterior(), test_artigo_longo_ganha_sumario_com_todos_os_incisos(), test_artigo_revogado_e_recriado_fica_so_a_versao_nova(), test_baixar_com_navegador_e_pdf_por_content_type() (+12 more)

### Community 12 - "Cliente LLM e sigilo"
Cohesion: 0.10
Nodes (6): endpoint_local(), validar_sigilo(), benchmark_parametros(), Geracao, LLMLocal, memoria_disponivel_gb()

### Community 13 - "Decisões de arquitetura"
Cohesion: 0.10
Nodes (4): LINDB, Camada histórica (normas revogadas), Ingestão incremental, Normas alteradoras (papel=alteradora)

### Community 14 - "MODELOS.md"
Cohesion: 0.22
Nodes (7): gemma4:12b (LLM padrão), gpt-oss:20b (perfil GPU), phi3:mini (referência), qwen3.5:4b (leve), qwen3.5:9b-mtp-q8_0 (reserva), Nota ponderada (ranking_modelos.py), Ollama Vulkan na Radeon 780M

### Community 15 - "Ontologia e hierarquia normativa"
Cohesion: 0.22
Nodes (11): Bobbio, Teoria do Ordenamento, Expansor de consulta, prev:forcaVinculante (fontes interpretativas), Kelsen, Teoria Pura do Direito, LC 95/1998, URN LexML, prev:MaterialOrientativo, prev:nivelHierarquico (hierarquia normativa) (+3 more)

### Community 16 - "Histórico de chats"
Cohesion: 0.22
Nodes (9): _arquivo(), carregar(), excluir(), listar(), normalizar(), salvar(), sem_ultimo_turno(), texto() (+1 more)

### Community 17 - "Configuração"
Cohesion: 0.17
Nodes (3): chaves_faltando(), Config, test_aviso_de_chave_faltando_no_env()

### Community 19 - "Conferência com a Câmara"
Cohesion: 0.27
Nodes (6): dispositivos(), main(), normalizar(), _ordem(), rotulo_disp(), texto_camara()

### Community 20 - "Scripts de avaliação e MCP"
Cohesion: 0.24
Nodes (3): main(), _texto(), _env()

### Community 21 - "README e funcionalidades"
Cohesion: 0.17
Nodes (17): Agente LangGraph, buscar_web / buscar_url, Conferência com a Câmara (conferir_camara.py), consultar_normas tool, Docker Compose deployment, DOU sistema alternativo (pesquisa.in.gov.br), data/fontes.toml, Guardrails (PII, injeção) (+9 more)

### Community 22 - "Relatório e gabarito"
Cohesion: 0.33
Nodes (5): Métricas de recuperação hit@k/MRR, Riscos e limitações, Fontes alternativas aceitas (aceitos), Gabarito de avaliação (perguntas.jsonl), Perguntas propostas p01-p12

### Community 23 - "Compose AMD (iGPU)"
Cohesion: 0.22
Nodes (8): OLLAMA_IGPU_ENABLE, OLLAMA_VULKAN, devices, environment, group_add, mem_limit, services, ollama

### Community 24 - "Dependências"
Cohesion: 0.25
Nodes (7): Interface Gradio, faiss-cpu, gradio, playwright, pyvis, rank_bm25, rdflib

### Community 25 - "Relatorio_PrevidIA_FGV_98dc419a.md"
Cohesion: 0.06
Nodes (30): 8.1 Recuperação: configurações comparadas, 8.1b Decisão D-32 medida no gabarito: um chunk por artigo, 8.2 Calibração do limiar de abstenção (sem LLM), 8.3 Geração: benchmark de modelos, 8.4 Análise de erros (causa-raiz), 8.5 Exemplos de respostas, Anexo A – Trechos de código, Anexo B – Arquivos entregues (+22 more)

### Community 26 - "Compose: serviço modelos"
Cohesion: 0.25
Nodes (8): build, depends_on, image, mem_limit, ports, restart, volumes, app

### Community 27 - "Compose GPU NVIDIA"
Cohesion: 0.25
Nodes (8): OLLAMA_HOST, command, depends_on, entrypoint, environment, image, profiles, modelos

### Community 28 - "Compose: serviço notebook"
Cohesion: 0.25
Nodes (7): resources, deploy, mem_limit, devices, reservations, services, ollama

### Community 29 - "Importação de perguntas oficiais"
Cohesion: 0.25
Nodes (8): command, depends_on, image, mem_limit, ports, profiles, volumes, notebook

### Community 30 - "Avaliação do agente"
Cohesion: 0.24
Nodes (4): aplicar(), escrever_relatorio(), main(), pares()

### Community 31 - "Rodada noturna"
Cohesion: 0.39
Nodes (5): avaliar(), main(), _tem(), verificar(), novo_id()

### Community 32 - "Gerador do relatório"
Cohesion: 0.43
Nodes (7): etapa(), faltam(), HF_HUB_DISABLE_XET, log(), presentes(), PYTHONUNBUFFERED, rodada_noturna.sh script

### Community 33 - "Ajustes do Ollama"
Cohesion: 0.29
Nodes (3): _fmt(), gerar(), tabela()

### Community 34 - "Fontes DOU e Portal IN"
Cohesion: 0.29
Nodes (7): OLLAMA_CONTEXT_LENGTH, OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE, OLLAMA_KV_CACHE_TYPE, OLLAMA_MAX_LOADED_MODELS, OLLAMA_NUM_PARALLEL, environment

### Community 35 - "gerar_relatorio.js"
Cohesion: 0.10
Nodes (18): AVISO(), B(), borda(), c, D, dimPng(), doc, figura() (+10 more)

### Community 36 - "Compose: serviço ollama"
Cohesion: 0.33
Nodes (5): name, services, volumes, hf-cache, ollama

### Community 37 - "Integração SEI"
Cohesion: 0.33
Nodes (6): image, mem_limit, ports, restart, volumes, ollama

### Community 38 - "Ranking de modelos"
Cohesion: 0.60
Nodes (4): INLABS (XML do DOU), mod-wssei, SEI IA da Anatel, Web services SOAP do SEI

### Community 40 - "Rodada de seleção"
Cohesion: 0.80
Nodes (4): log(), sensor(), com_vigia.sh script, vigia()

### Community 41 - "Compose: env_file"
Cohesion: 0.60
Nodes (4): log(), PYTHONUNBUFFERED, rodada_selecao.sh script, tem()

### Community 42 - "Compose: ambiente"
Cohesion: 0.67
Nodes (4): env_file, path, required, env_file

### Community 43 - "Iniciar no Windows"
Cohesion: 0.50
Nodes (4): environment, LLM_BASE_URL, SIGILO, environment

### Community 49 - "mcp_servidor.py"
Cohesion: 0.21
Nodes (4): _classe_servidor(), criar_servidor(), DadosRecarregaveis, main()

### Community 50 - "Relatório executivo e técnico (template)"
Cohesion: 0.46
Nodes (6): bge-m3 embedding, Relatório executivo e técnico (template), BM25, FAISS IndexFlatIP, LegIA0ff (base project), Reciprocal Rank Fusion

## Knowledge Gaps
- **10 isolated node(s):** `HF_HUB_DISABLE_XET`, `PYTHONUNBUFFERED`, `PYTHONUNBUFFERED`, `qwen3.5:4b (leve)`, `Conferência com a Câmara (conferir_camara.py)` (+5 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 354 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Gabarito de avaliação (perguntas.jsonl)` connect `Relatório e gabarito` to `Decisões de arquitetura`, `Avaliação do agente`?**
  _High betweenness centrality (0.142) - this node is a cross-community bridge._
- **Are the 22 inferred relationships involving `Buscador` (e.g. with `Chunk` and `recarregar()`) actually correct?**
  _`Buscador` has 22 INFERRED edges - model-reasoned connections that need verification._
- **What connects `HF_HUB_DISABLE_XET`, `PYTHONUNBUFFERED`, `PYTHONUNBUFFERED` to the rest of the system?**
  _10 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Utilitários e scripts gerais` be split into smaller, more focused modules?**
  _Cohesion score 0.054527750730282376 - nodes in this community are weakly interconnected._
- **Why does `D-32 Diversidade por dispositivo` connect `Decisões de arquitetura` to `Relatório e gabarito`?**
  _High betweenness centrality (0.119) - this node is a cross-community bridge._
- **Are the 17 inferred relationships involving `CodificadorLSA` (e.g. with `buscador()` and `test_ollama_fora_do_ar_cai_no_lsa()`) actually correct?**
  _`CodificadorLSA` has 17 INFERRED edges - model-reasoned connections that need verification._
- **Should `Agente LangGraph` be split into smaller, more focused modules?**
  _Cohesion score 0.05480225988700565 - nodes in this community are weakly interconnected._