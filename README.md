# PrevidIA — assistente RAG local sobre os normativos do INSS

**Fundação Getulio Vargas — MBA em Inteligência Artificial**
Disciplina: **IA Generativa e Simulação de Processos Previdenciários** · Professor: **Gustavo Mirapalheta** ·
Dezembro de 2026

| Integrantes do grupo |
|---|
| Cristovão Lacerda Cronje |
| Danilo de Melo Ferraz Carvalho |
| Evandro de Oliveira Selerges |
| Jeniffer Cristina Pereira Ferraro |
| Luciana Nunes Mello |

**Entregáveis:** relatório da atividade, etapas 1 a 9 (LLM local, RAG com FAISS, avaliação e interface Gradio), em
[`entrega/Relatorio_PrevidIA_FGV.docx`](entrega/Relatorio_PrevidIA_FGV.docx) · notebook executável
[`notebooks/01_previdia_rag.ipynb`](notebooks/01_previdia_rag.ipynb) (versão executada:
[`01_previdia_rag.html`](notebooks/01_previdia_rag.html)) · capturas da interface em [`entrega/`](entrega/) ·
gabarito de 41 perguntas em [`data/gabarito/perguntas.jsonl`](data/gabarito/perguntas.jsonl) (Anexo C do relatório).

O protótipo responde perguntas sobre a legislação previdenciária **só com base no acervo indexado**, cita norma e
artigo (a citação é anexada pelo sistema), abstém-se quando não há evidência e avisa quando o artigo tem histórico de
alteração. Tudo roda localmente: LLM no Ollama (**gemma4:12b**; o phi3:mini do enunciado ficou como referência),
embeddings, FAISS e ontologia. Roda em **CPU com 16 GB de RAM**; com GPU NVIDIA, usa offload automático.

### Etapas do relatório → onde estão no projeto
| Etapa | Conteúdo | Onde |
|---|---|---|
| 1 | Carregamento do LLM (Phi-3 substituído por gemma4:12b) | `src/previdia/llm.py` · `scripts/verificar_modelos.py` · `docs/MODELOS.md` |
| 2 | Parâmetros de geração | notebook, etapa 2 · `src/previdia/llm.py` |
| 3 | Engenharia de prompt | `src/previdia/rag.py` (prompt fundamentado, saída em JSON Schema) |
| 4 | Ingestão de documentos | `src/previdia/corpus.py` · `limpeza.py` · `data/fontes.toml` · `scripts/baixar_corpus.py` |
| 5 | Chunking | `src/previdia/chunking.py` (um trecho por artigo, com cabeçalho de contexto) |
| 6 | Embeddings e busca semântica manual | `src/previdia/embeddings.py` · notebook, etapa 6 |
| 7 | Índice FAISS, busca híbrida e ontologia | `src/previdia/indice.py` · `ontologia.py` · `docs/ONTOLOGIA.md` |
| 8 | Avaliação (recuperação e geração separadas) | `src/previdia/avaliacao.py` · `scripts/avaliar.py` · `results/` |
| 9 | Interface Gradio | `app/gradio_app.py` |

Base conceitual: [LegIA0ff](https://github.com/Croncl/LegIA0ff) (busca híbrida BM25 + vetores com RRF, citação pelo
sistema, guardrails, agente LangGraph, medições registradas). Acréscimos: FAISS, ontologia RDF/SKOS, LLM MoE local,
container, avaliação separada de recuperação e geração com matriz de confusão. Também traz do LegIA0ff o servidor
MCP, as skills de resumo, a memória com resumo e as conversas salvas (ver "Agente, skills e MCP").

```mermaid
flowchart LR
  A[fontes.toml<br>Planalto / DOU] --> B[Ingestão<br>remove texto riscado<br>manifesto SHA-256]
  B --> C[Chunk por artigo<br>+ cabeçalho de contexto]
  C --> D[bge-m3<br>via Ollama] --> E[(FAISS<br>IndexFlatIP)]
  C --> F[(BM25)]
  C --> G[(Ontologia RDF<br>altera/revoga/cita<br>SKOS sinônimos)]
  Q[Pergunta] --> H[Guardrail<br>PII, injeção] --> I{RRF}
  E --> I
  F --> I
  G -. expansão .-> I
  I --> J{sim ≥ limiar?}
  J -- não --> K[Não encontrei]
  J -- sim --> L[LLM local Ollama<br>JSON Schema] --> M[Citação pelo sistema<br>+ aviso de vigência]
```

## Testar no Windows (um clique)
Para quem só quer usar, sem terminal. Precisa de Windows 10/11 com **16 GB de RAM** e uns **30 GB livres** em disco.

1. Instale o [Docker Desktop](https://www.docker.com/products/docker-desktop/) e abra-o uma vez (aceite o WSL2 se
   ele pedir e reinicie o computador se for o caso).
2. Baixe só o [`Instalar_PrevidIA.bat`](https://github.com/Croncl/previdIA_MBA/raw/main/Instalar_PrevidIA.bat),
   coloque-o numa pasta (ex.: `C:\PrevidIA`) e dê **dois cliques**. Se o Windows mostrar o aviso azul do SmartScreen:
   **Mais informações → Executar assim mesmo**.
3. Ele baixa o projeto para `previdIA_MBA\` (com Git, ou em ZIP se não houver Git) e chama o
   `INICIAR_PrevidIA.bat`, que abre o Docker se estiver fechado, baixa os modelos (`bge-m3` e o `LLM_MODEL` do `.env`),
   baixa as normas, constrói o índice, sobe o app e abre **http://localhost:7860**.
   **A primeira vez leva de 30 min a 1 h** (vários GB); as seguintes, segundos.
4. **Mantenha a janela preta aberta** enquanto usa o PrevidIA.

**Abrir e fechar no dia a dia (depois de instalado)**

| Quero… | Faça |
|---|---|
| Abrir **e atualizar** | Dois cliques no `Instalar_PrevidIA.bat`: ele faz `git pull` e chama o `INICIAR` |
| Abrir sem atualizar | Dois cliques em `previdIA_MBA\INICIAR_PrevidIA.bat` |
| Fechar | Aperte **Enter** na janela preta, ou feche-a no **X** (ou Ctrl+C) |
| Garantir que desligou | Dois cliques em `previdIA_MBA\PARAR_PrevidIA.bat` |

* Depois da primeira vez, o `INICIAR` pula o que já está pronto (modelos, normas, índice) e o app abre em segundos.
* Ao fechar a janela, os containers são **parados** (`docker compose stop`) para liberar RAM e GPU. Isso funciona
  até se a janela for fechada no X: um processo escondido percebe e desliga tudo. Não é `down`: dados, índice e
  modelos baixados ficam guardados para a próxima vez.
* O **Docker Desktop continua aberto**. Feche-o pela bandeja do Windows se quiser liberar toda a memória.

**Desinstalar:** dois cliques em `previdIA_MBA\DESINSTALAR_PrevidIA.bat`. Ele apaga containers, imagens, modelos, a
pasta do projeto e o `Instalar_PrevidIA.bat` da pasta de cima, e pergunta se deve desinstalar também o Docker Desktop.

Observações:
* **GPU NVIDIA** é detectada sozinha (`nvidia-smi`) e o modelo de linguagem roda nela; sem GPU, tudo roda na CPU, mais devagar.
* Se fechar a janela no meio da primeira instalação, rode `PARAR_PrevidIA.bat` para desligar o que ficou ligado.
  Rodar o instalador de novo retoma de onde parou (corpus e índice já prontos são pulados).
* A imagem é construída com o Firefox headless (`NAVEGADOR=1`, ~300 MB a mais) para baixar as normas do Portal IN
  (`navegador = true` no `data/fontes.toml`). Se uma delas falhar, as demais seguem.
* Instalado pelo ZIP (sem Git), o projeto não se atualiza sozinho: apague `previdIA_MBA\` e rode o instalador de novo.
* Na aba **Acessibilidade** dá para aumentar o texto, ligar alto contraste e outras opções.

## Início rápido — container (CPU, 16 GB)
```bash
cp .env.example .env
docker compose build app
docker compose up -d ollama
docker compose --profile setup run --rm modelos          # baixa bge-m3 gemma4:12b qwen3.5:9b-mtp-q8_0 qwen3.5:4b phi3:mini
docker compose run --rm app python scripts/baixar_corpus.py
docker compose run --rm app python scripts/construir_indice.py
docker compose run --rm app python scripts/avaliar.py --modelos gemma4:12b qwen3.5:9b-mtp-q8_0 qwen3.5:4b phi3:mini
docker compose up -d app                                 # http://localhost:7860
docker compose --profile notebook up -d notebook         # http://localhost:8888  (token: previdia)
```
Só alguns modelos: `MODELOS="gemma4:12b phi3:mini" docker compose --profile setup run --rm modelos`.
**GPU NVIDIA** (requer NVIDIA Container Toolkit): acrescente `-f docker-compose.yml -f docker-compose.gpu.yml`.
**GPU AMD integrada** (ex.: Radeon 780M, via Vulkan): `-f docker-compose.yml -f docker-compose.amd.yml`; sem container, ver
`docs/MODELOS.md` (gpt-oss:20b: 35 s → 11 s por pergunta).

## Sem container (Debian/WSL, Python 3.11–3.13)
```bash
make venv                 # cria .venv, instala torch CPU e requirements, copia .env (pip com retry)
make navegador            # Firefox headless do Playwright (Portal IN), com retry
ollama serve &            # Ollama instalado no host
make modelos              # ollama pull com retry (MODELOS="gemma4:12b phi3:mini" para escolher)
make corpus indice avaliar app
```

## Avaliação do agente
`python scripts/avaliar_agente.py --modelos gemma4:12b qwen3.5:9b-mtp-q8_0` roda os cenários de `data/gabarito/agente.jsonl`
(conversas de várias mensagens) e verifica: ferramenta escolhida (consultar_normas, historico_artigo,
relacoes_norma, resumir_trecho, resumir_conversa), conteúdo, fonte citada, aviso de norma revogada, abstenção,
bloqueio de injeção e máscara de CPF no estado. Resultado em `results/agente_<modelo>.json`.

## Rede instável e suspensão
* **Retry**: downloads do corpus (Planalto, Portal IN, gov.br, DOU por página) tentam de novo com espera
  exponencial (5 s, 10 s, 20 s… até 2 min) e retry automático de conexão e de 429/5xx. Ajuste no `.env`:
  `DOWNLOAD_TENTATIVAS`, `DOWNLOAD_TIMEOUT`, `DOWNLOAD_ESPERA`. Captcha do DOU e âncora não encontrada **não** são
  repetidos (avisam para baixar à mão). `make venv` usa `pip --retries 10`; `make navegador` e `make modelos` também
  tentam de novo (o `ollama pull` retoma o download parcial).
* **Sem suspender**: `make venv/navegador/modelos/corpus/indice/avaliar` rodam dentro de
  `scripts/manter_acordado.sh` (systemd-inhibit no Linux, caffeinate no macOS): a máquina não entra em suspensão nem
  em ociosidade enquanto a tarefa dura, e o bloqueio some quando ela termina. Para qualquer outro comando:
  `scripts/manter_acordado.sh .venv/bin/python scripts/ingerir.py PCONJ-33-2025`.

## Fontes do corpus e o que fazer quando o download falha
| Fonte | Como entra | Observação |
|---|---|---|
| Planalto (leis, decretos, EC) | download direto | texto compilado; redação riscada removida, notas viram evidência |
| Portal IN do INSS (`portalin.inss.gov.br`) | **navegador headless** (`navegador = true`) | IN 128 **consolidada** + Livros I a XII das Normas Procedimentais (Portarias DIRBEN 990–999, 1.208/2024, Conjunta 94/2024) |
| gov.br/inss (PDFs de portarias conjuntas) | download direto | ex.: Portaria Conjunta MDS/INSS 34/2025 (BPC) |
| DOU — sistema alternativo da Imprensa Nacional (`pesquisa.in.gov.br`) | download por página (`dou = {data, paginas, ancora}`) | PDF de cada página do jornal; o ato é recortado do título até o próximo ato. Texto **original publicado**: confira republicações e alterações |
| DOU — portal `in.gov.br/web/dou` | manual, se voltar | estava em manutenção (devolvia 404 a tudo) |
| Câmara (`legin`, "publicação original") | não usar como texto vigente | é a redação de origem, sem as alterações |

O Portal IN é uma aplicação Angular: o texto só existe depois do JavaScript. Uma vez por máquina:
```bash
pip install playwright && python -m playwright install firefox
```
No container: `docker compose build --build-arg NAVEGADOR=1 app` (o Firefox vai para a imagem).
Para um ato do DOU, ache a data e a página no sistema alternativo (busca ou "Leitura de Jornais" > sumário da
edição) e cadastre no `fontes.toml`:
```toml
dou = { data = "07/08/2025", paginas = [17, 18], ancora = "PORTARIA CONJUNTA MDS/MPS/INSS Nº 33" }
```
O script baixa só essas páginas (pausa de 1 s entre elas). Se o sistema pedir captcha, ele para e avisa: não tenta
contornar; baixe o PDF à mão em `data/normativos/<norma_id>/originais/`. Atenção a **republicações** ("(*)
Republicado por ter saído com incorreções"): use a edição republicada (ex.: Portaria PRES/INSS 1.919/2026, DOU de
14/01/2026, não a de 13/01). PDF escaneado: OCR antes (`ocrmypdf`). Em escala, o caminho oficial é o INLABS (XML do
DOU; ver `docs/SEI_VIABILIDADE.md`).

## Conferência com a Câmara (legislação correlata)
`python scripts/conferir_camara.py LEI-8742-1993 <URL "norma atualizada" do LegIn>` compara, dispositivo a
dispositivo, o texto do acervo (Planalto) com a compilação da Câmara e lista as normas que alteraram a lei e ainda
não estão no acervo. É conferência: divergência = conferir no Planalto/DOU; o acervo continua vindo do Planalto.

## Legislação correlata (normas alteradoras)
`python scripts/correlatas.py LEI-8742-1993` lê as notas "(Redação dada pela Lei nº …)" do Planalto e lista as
normas que alteraram a lei, com o link oficial; `--registrar` as acrescenta ao `fontes.toml` com
`papel = "alteradora"` (MPs só com `--incluir-mp`; mínimo de 2 dispositivos alterados, `--min`). Normas alteradoras
entram na busca com peso 0,35 (`RAG_PESO_ALTERADORA`; sem desconto quando a pergunta cita a própria norma): o texto novo já está na lei consolidada, e elas servem para
"qual lei alterou…", para a ontologia e para conferir a origem de cada redação.

## Normas revogadas (camada histórica)
Na previdência vale a norma da data do fato (revisões, processos antigos, direito adquirido), então o acervo pode
ter normas **revogadas como referência** — hoje a IN 77/2015 (revogada pela IN 128/2022); a IN 45/2010 está
cadastrada aguardando o texto. No `fontes.toml`: `vigente = false`, `revogada_por`, `vigencia_inicio/fim`.
* **Busca normal**: só normas vigentes. As revogadas entram quando a pergunta indica época passada ("em 2016",
  "antes da IN 128", "IN 77", "redação anterior", "direito adquirido"), quando o agente pede `historico=true`, ou
  com **"Incluir normas revogadas"** ligado na aba Consulta (MCP: parâmetro `historico`).
* **Citação**: trecho revogado vem marcado `REVOGADA` para o LLM e a resposta leva o aviso
  "⚠️ … norma revogada pela IN 128/2022 em 2022-03-29. Referência histórica…".
* **Ontologia**: aresta curada `revoga` (IN 128 → IN 77; IN 77 → IN 45).
* A IN 77 entra pelo **texto original de 2015** (DOU), sem as alterações posteriores (IN 85/2016, IN 101/2019…).

## Incluir normas com o sistema rodando (ingestão incremental)
Não precisa reindexar o corpus: só os trechos da norma nova são processados (~10–17 s por portaria, contra ~9 min
do `construir_indice`). Uma norma com o mesmo `norma_id` é **substituída** (nova versão).
* **Gradio, aba Ingestão**: escolha a origem (arquivo, URL, URL com navegador ou DOU), preencha os metadados,
  **Pré-visualizar** (mostra os trechos, não mexe no índice) e **Ingerir**. Normas já do `fontes.toml` são
  preenchidas pela lista. A consulta, o agente e a ontologia passam a ver a norma na hora; a norma nova é
  acrescentada ao `fontes.toml` (entradas existentes não são reescritas).
* **Linha de comando** (com o app aberto, use depois "Recarregar do disco" na aba Ingestão):
  ```bash
  python scripts/ingerir.py PCONJ-33-2025                    # norma já cadastrada no fontes.toml
  python scripts/ingerir.py --arquivo portaria.pdf --id PORT-1380-2021 --tipo Portaria --numero 1.380 \
         --ano 2021 --titulo "Portaria PRES/INSS nº 1.380/2021 - dedução de gastos no BPC"
  python scripts/ingerir.py --previa PCONJ-33-2025           # só confere os trechos
  python scripts/ingerir.py --remover PORT-1380-2021
  ```
* O **servidor MCP** recarrega sozinho quando o índice muda no disco.
* Com o codificador LSA (baseline), termos novos ficam fora do vocabulário: reindexe depois.

## Melhorias do motor depois da entrega
Mudanças internas posteriores ao relatório. A interface Gradio e os padrões da avaliação foram mantidos: a reordenação
vem desligada e o material orientativo histórico continua indexado.
* **Busca mais rápida**: BM25 em matriz esparsa (mesma fórmula do `rank_bm25`), memoização por pergunta (vetor da
  pergunta e referências a normas) e cache de embeddings na reconstrução do índice (só os trechos novos ou alterados
  são recalculados).
* **Reordenação opcional por cross-encoder** (`src/previdia/rerank.py`): ligue com `RAG_RERANKER` no `.env`.
* **Segurança** (`src/previdia/seguranca.py`): detecção de injeção de prompt direta e ofuscada (leet, homóglifos,
  caracteres invisíveis), tentativa de direcionar a resposta, trecho recuperado com ordens embutidas marcado como
  ALERTA, bloqueio de resposta que reproduz o prompt do sistema e registro dos eventos em `data/seguranca/` (sem
  dados pessoais).
* **Abstenção**: o limiar de similaridade não barra a resposta quando a busca achou a norma citada na pergunta;
  `avaliacao.calibrar_limiar` não recusa pergunta respondível e deixa folga.
* **Fatiamento**: "Art. 312 - Texto" não vira mais artigo "312-A"; formatos de nota técnica, manual, ementário e
  perguntas e respostas; página de sumário fora da busca; sobreposição sem cortar palavras.
* **Ingestão**: OCR em português (Tesseract) para PDF escaneado (`OCR_PDF`) e várias listas `fontes_*.toml`.

## Mapa da atividade → arquivos
| Exigência | Onde |
|---|---|
| Notebook executável (9 etapas) | `notebooks/01_previdia_rag.ipynb` |
| Pasta com os documentos | `data/normativos/*/originais/` + `data/fontes.toml` + `data/manifesto.json` |
| Índice FAISS | `index/faiss.index`, `vetores.npy`, `indice_meta.json` |
| Chunks e metadados | `data/chunks/chunks.jsonl`, `chunks_meta.csv` |
| Interface local | `app/gradio_app.py`: **Perguntar** (chat único + detalhes de fontes, ferramentas e tempo) e **Avançado** (Consulta RAG com parâmetros, Agente com escolha de modelo, Ontologia interativa, Avaliação, Ingestão, Sobre/Riscos) |
| Ingestão incremental | `src/previdia/ingestao.py` · aba Ingestão · `scripts/ingerir.py` |
| Agente, ferramentas e MCP | `src/previdia/agente.py` (LangGraph) · `ferramentas.py` · `mcp_servidor.py` · `web.py` (opcional) |
| Relatório curto de avaliação (executivo 12 itens + técnico 6 itens) | gerado em `results/relatorio_final.md` a partir de `docs/relatorio_modelo.md` |
| Apresentação | gráficos em `results/img/` + relatório; ver seção "Apresentação" abaixo |
| Relatório da atividade (FGV) | `entrega/Relatorio_PrevidIA_FGV.docx` (+ `entrega/gerar_relatorio.js`) |
| Perguntas de avaliação e não respondíveis | `data/gabarito/perguntas.jsonl` (⚠️ revisar as marcadas `rascunho_revisar`) |
| Empacotar tudo | `python scripts/empacotar_entrega.py` |

## Estrutura
```
app/gradio_app.py            interface
src/previdia/                config · corpus · limpeza · chunking · embeddings · indice · ontologia · llm · rag
                             avaliacao · nlp · agente · ferramentas · mcp_servidor · web · chats · ingestao · pipeline · relatorio
                             rerank · seguranca · texto · vigencia · orientativo
scripts/                     baixar_corpus · construir_indice · avaliar · verificar_modelos · empacotar_entrega
                             testar_mcp · ingerir
notebooks/01_previdia_rag.ipynb
data/fontes.toml             o que compõe o corpus (acrescente normas aqui)
data/gabarito/perguntas.jsonl
docs/                        MODELOS · ONTOLOGIA · SEI_VIABILIDADE · DECISOES · relatorio_modelo
tests/                       pytest (rodam sem Ollama e sem internet, com uma lei FICTÍCIA de teste)
```

## Agente, skills e MCP (herdados do LegIA0ff)
```mermaid
flowchart LR
  S([pergunta]) --> E[entrada<br>guardrail + máscara PII]
  E -- bloqueado --> O[saida<br>citação + vigência<br>guardrail de saída]
  E -- "resuma a conversa" --> RC[resumir_conversa] --> F([fim])
  E --> M[memoria<br>histórico antigo → resumo] --> R[responder<br>LLM decide]
  R -- tool_calls --> T[ferramentas] --> R
  R --> O --> F
```
| Peça | O que faz |
|---|---|
| `consultar_normas` | busca híbrida no índice; o agente é obrigado a consultar ao menos 1 vez (exceto saudação) |
| `historico_artigo` · `relacoes_norma` | alterações/revogações e relações entre normas, com evidência literal da ontologia |
| skill `resumir_trecho` | resume em até 3 tópicos um trecho **recuperado** (não resume de memória) |
| skill resumo da conversa | "resuma a conversa", "o que discutimos" → nó próprio do grafo |
| skill filtro de prompt | guardrail de entrada: vazia, injeção, mais de 60 palavras úteis; CPF/NIT/NB/e-mail mascarados |
| memória com resumo | acima de `AGENTE_MAX_MSGS` (10) mensagens, as antigas viram um resumo (contexto, nunca fonte) |
| `buscar_web` · `buscar_url` | **desligadas**; só com `SIGILO=publico` e `AGENTE_WEB=true`; anti-SSRF; fonte marcada "web" |
| servidor MCP | `python -m previdia.mcp_servidor` (stdio) expõe as 3 ferramentas do corpus para qualquer cliente MCP |

Testar o MCP: `make mcp-teste` (ou `python scripts/testar_mcp.py "carência aposentadoria por idade"`).
Registrar num cliente MCP (Claude Desktop/Code, LangChain MCP adapters etc.):
```json
{"mcpServers": {"previdia": {"command": "/caminho/previdIA_MBA/.venv/bin/python",
  "args": ["-m", "previdia.mcp_servidor"], "env": {"PYTHONPATH": "/caminho/previdIA_MBA/src"}}}}
```
No Gradio, as abas **Perguntar** e **Avançado → Agente** salvam cada conversa em `data/historico_chats/` (fora do
Git); no Agente também: excluir, desfazer último turno e "Resumir conversa". A aba **Ontologia** mostra o grafo interativo (pyvis, funciona offline).

## Testes
`python -m pytest -q tests`: 169 testes, sem Ollama e sem internet. Cobrem ingestão no estilo Planalto, chunking e
formatos de documento, busca híbrida (BM25 rápido comparado ao `rank_bm25`, memoização, reordenação), RAG com LLM
falso, guardrails e injeção de prompt, ontologia, métricas e calibração do limiar, agente LangGraph com modelo falso,
servidor MCP, conversas salvas e anti-SSRF.

## Princípios (herdados do LegIA0ff)
O LLM não é fonte de verdade · toda afirmação normativa tem fonte anexada pelo sistema · sem evidência ⇒ "não
encontrei" · aresta jurídica só com evidência literal · vigência sempre a confirmar no texto oficial · dados pessoais
mascarados e `SIGILO=sigiloso` (falha fechada para endpoint externo).

## Apresentação
Sugestão de roteiro (8–10 slides): problema → público → corpus (gráfico `corpus.png`) → arquitetura (diagrama acima)
→ chunking (`chunks_tamanho.png`) → recuperação (`recuperacao.png`) → abstenção (`limiar.png` + matriz) → modelos
(`modelos.png`) → ontologia (`ontologia.png`) → riscos e próxima versão (incl. SEI).

---
Projeto derivado: o **CorregIA**, especializado em matéria correicional, foi desenvolvido a partir deste motor e fica no
branch [`correicional`](https://github.com/Croncl/previdIA_MBA/tree/correicional).
