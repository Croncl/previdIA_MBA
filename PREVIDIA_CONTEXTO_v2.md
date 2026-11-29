# PrevidIA (previdIA_MBA) — contexto v2 (27/11/2026)

Substitui o desenho "LegIA-INSS / sem Docker" pelo projeto entregue em previdIA_MBA.zip.

## Decisões principais
- RAG local: chunk por artigo (fallback por parágrafos) → bge-m3 (Ollama; D-44) → FAISS IndexFlatIP + BM25 + RRF (+ lista de citação explícita) → expansão por sinônimos SKOS → LLM no Ollama com JSON Schema → citação anexada pelo sistema → aviso de vigência.
- Abstenção em 2 níveis: limiar de similaridade calibrado (results/limiar.json) + encontrou=false do LLM.
- LLM: padrão gemma4:12b (D-46: 63 % de acerto, 10/10 cenários do agente); reserva qwen3.5:9b-mtp-q8_0 e leve qwen3.5:4b (D-48: rodada no gabarito ampliado de 71 perguntas, nota ponderada); referência phi3:mini; gpt-oss:20b só com GPU (offload). Raciocínio desligado (D-45). lfm2.5:8b, gemma4:e4b, Qwen3.6-35B, qwen3:14b e phi3:mini removidos da máquina após o benchmark (D-47).
- Container: docker-compose (ollama + app + notebook), mem_limit 11g/3g; override GPU. Caminho venv mantido.
- Ontologia: rdflib + SKOS + PROV-O + URN LexML; relações altera/revoga/inclui só por notas literais do Planalto; regulamenta/disciplina por curadoria em data/fontes.toml.
- Corpus inicial: 13 normas em data/fontes.toml (Lei 8.213, 8.212, Dec 3.048, EC 103, Dec 10.410, LOAS, Dec 6.214, Lei 13.846, 13.135, 10.666, 9.876, LC 142, IN 128). Texto riscado do Planalto removido.
- Agente/MCP (28/11, D-12 a D-18): servidor MCP stdio (3 ferramentas do corpus); skills resumir_trecho, resumo da conversa, filtro de prompt; memória com resumo acima de 10 msgs; consulta mínima forçada; guardrail de saída; web (buscar_web/buscar_url) só com SIGILO=publico+AGENTE_WEB=true; MCP Transparência da CGU fora. Gradio: conversas salvas + ontologia interativa (pyvis).
- Corpus (28/11, D-19 a D-25): 28 normas no fontes.toml. IN 128 consolidada + Livros I–XII (Portarias DIRBEN 990–999, 1.208/2024, Conjunta 94/2024) via Portal IN com Playwright; Portaria Conjunta MDS/INSS 34/2025 (BPC) via PDF do gov.br; Conjunta 33/2025 e PRES 1.919/2026 (republicada 14/01/2026) + alterações 1.930 e 1.934/2026 pelo sistema alternativo do DOU (pesquisa.in.gov.br; o portal principal estava em manutenção). Hierarquia normativa na busca (RAG_PESOS_TIPO). Gabarito: base 0,76 hit@5, completo 0,61.
- Ingestão incremental (28/11, D-28): aba Ingestão do Gradio + scripts/ingerir.py; uma norma em ~10–17 s sem reiniciar; MCP recarrega sozinho. Busca: peso IN 0,9/Portaria 0,8 + máx. 3 trechos por norma (D-27).
- Camada histórica (D-33): IN 77/2015 (revogada pela IN 128) como referência, fora da busca normal; entra por intenção histórica/opção; IN 45/2010 cadastrada sem texto (sumário do DOU de 2010 não abre).
- Busca (D-31/D-32): trecho-sumário de artigo longo + 1 parte por artigo no top-k. Gabarito atual hit@5 0,67; com a revisão sugerida 0,85.
- SEI: fase 2; começar por metadados via SOAP; DOU/INLABS é a fonte melhor para normas publicadas (docs/SEI_VIABILIDADE.md).

## Pendências
- Rodar baixar_corpus + construir_indice + avaliar no PC; IN 128 provavelmente precisa de download manual.
- Revisar o gabarito (33 respondíveis marcados rascunho_revisar + 8 não respondíveis) e aceitar artigos dos Livros/IN 128 como relevantes quando respondem; criar perguntas sobre BPC (Conjunta 34), ACPs (Livro XII), recursos (Livro VII).
- Confirmar as tags dos modelos com ollama pull; preencher os ⟪ ⟫ do relatório; montar apresentação com os números reais.
- (adiado) Portaria PRES/INSS 1.380/2021 (dedução de gastos no BPC; "(Alterada)" na lista oficial do INSS, alterada pela PRES/INSS 1.695/2024) e Portaria INSS 374/2020 (Lei 13.982/2020; DOU 06/05/2020): existem, mas o recorte automático do DOU não achou o título nas páginas do órgão (17-18/11/2021 e 06/05/2020; nomes de ministério da época diferentes). Texto da 1.380 disponível no JusBrasil (não oficial). A 1.380 se apoia na Portaria Conjunta MDS 3/2018, revogada pela Conjunta 34/2025: verificar vigência antes de incluir. Ingerir pela aba Ingestão quando localizar o PDF oficial.
