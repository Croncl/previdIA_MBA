# Registro de decisões (ADR curto)
(data | id | decisão | motivo | substitui)

- 2026-11-27 | D-01 | Índice vetorial FAISS `IndexFlatIP` + BM25, fusão RRF; 3ª lista para citação explícita | FAISS é exigido pela atividade; o híbrido com RRF foi o melhor do LegIA0ff (hit@5 0,967); Flat é exato com < 50 mil trechos | SQLite+BLOB do LegIA0ff
- 2026-11-27 | D-02 | Chunk = artigo (divide em §/inciso acima de 1.600 car.), cabeçalho de contexto; fallback por parágrafos | unidade jurídica e de citação; documentos não articulados entram no mesmo pipeline | janela fixa do template (mantida como comparação)
- 2026-11-27 | D-03 | Embedding `multilingual-e5-small`; LSA como baseline; e5-base opcional | CPU 16 GB; comparar no gabarito | —
- 2026-11-27 | D-04 | LLM padrão `lfm2.5:8b` (MoE, ~1,5 B ativos); reserva `gemma4:e4b`; referência `phi3:mini`; `gpt-oss:20b` só no perfil GPU | velocidade em CPU; decisão final pelo benchmark (seção 8.3) | DI-01 (gemma4 como padrão) — **a confirmar pelo benchmark**
- 2026-11-27 | D-05 | Execução em container (Docker Compose: ollama + app + notebook), mantendo o caminho sem Docker (venv) | pedido do usuário; reprodutibilidade; limites de memória explícitos | DI-02 ("sem Docker")
- 2026-11-27 | D-06 | Ontologia em RDF (rdflib) + SKOS + PROV-O + URN LexML, arquivo Turtle; sem banco de grafos | simplicidade; consultas SPARQL suficientes no MVP | DI-03 (tabela SQLite de relações)
- 2026-11-27 | D-07 | Notebook executável único e "fino" (chama o pacote) | exigido pela atividade | decisão anterior de não usar notebook
- 2026-11-27 | D-08 | Citação anexada pelo sistema a partir de `trechos_usados` do JSON | o modelo não inventa artigo/página (D-18 do LegIA0ff) | —
- 2026-11-27 | D-09 | Abstenção em 2 níveis: limiar de similaridade calibrado (sem LLM) + `encontrou=false` do LLM | reduz alucinação e latência em pergunta fora do corpus | —
- 2026-11-27 | D-10 | Fonte do corpus: Planalto (compilado) e DOU; SEI só na fase 2, via metadados | ver `docs/SEI_VIABILIDADE.md` | —
- 2026-11-27 | D-11 | Texto riscado do Planalto removido; notas de alteração viram metadado e evidência | evita responder com redação revogada | —
- 2026-11-28 | D-12 | Servidor MCP próprio (`previdia.mcp_servidor`, stdio) com consultar_normas, historico_artigo e relacoes_norma; lógica única em `ferramentas.py`, compartilhada com o agente | requisito de MCP do LegIA0ff (mcp_cgu); stdio = sem porta aberta, compatível com SIGILO=sigiloso; compatível com mcp 1.x (FastMCP) e 2.x (MCPServer) | —
- 2026-11-28 | D-13 | `buscar_web`/`buscar_url` (MCP da comunidade do LegIA0ff) só com SIGILO=publico **e** AGENTE_WEB=true; URL só pública (anti-SSRF, revalida redirecionamento); fonte anexada marcada "web, fora do acervo oficial" | a pergunta sai da máquina; dupla chave evita ligar por engano | — 
- 2026-11-28 | D-14 | MCP Transparência/CNPJ do LegIA0ff não foi trazido | específico da CGU (sanções, PEP, despesas); depende de API externa com chave | —
- 2026-11-28 | D-15 | Skills: resumir_trecho (ferramenta, só sobre texto recuperado), resumo da conversa (nó próprio do grafo, por gatilho) e filtro de prompt (já no guardrail_entrada) | herdadas do LegIA0ff; resumo da conversa como nó evita o modelo ter que repassar o histórico como argumento | skills/ do LegIA0ff |
- 2026-11-28 | D-16 | Memória do agente: acima de AGENTE_MAX_MSGS (10) mensagens anteriores, as antigas viram `resumo` (RemoveMessage) e o resumo entra como contexto marcado "não é fonte" | contexto limitado de modelo local; LegIA0ff só truncava | janela fixa de 6 mensagens |
- 2026-11-28 | D-17 | Grafo: mínimo de 1 consulta (refaz com ordem explícita se respondeu de memória, exceto saudação), guardrail de saída, aviso de resposta cortada (finish_reason=length), status de cada ferramenta no trace, PII mascarada no próprio estado | regras do LegIA0ff (D-15/D-18/R11) | — 
- 2026-11-28 | D-18 | Gradio: conversas salvas em `data/historico_chats/<id>.json` (nova/abrir/excluir/desfazer turno, recarregadas no checkpointer); grafo da ontologia interativo (pyvis, JS embutido, sem CDN) | paridade com a interface Streamlit do LegIA0ff, mantendo Gradio (exigido) | imagem estática (mantida para slides) |
