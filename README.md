# CorregIA — assistente local para a atividade correcional

> **Branch `correicional`** do [PrevidIA](https://github.com/Croncl/previdIA_MBA/tree/main). O `main` continua sendo o
> assistente de normativos previdenciários (INSS); este branch é especializado em **PAD, sindicâncias, IPS, PAR e TAC**.

O CorregIA responde perguntas sobre a condução de procedimentos correcionais **só com base no acervo indexado**:
legislação, entendimentos da CGU e da AGU, manuais da CGU, documentos internos que você ingerir e publicações do
**Diário Oficial**. Ele cita a norma e o dispositivo (a citação é anexada pelo sistema, não escrita pelo modelo),
avisa quando a base não tem a resposta e diferencia com precisão os procedimentos: o prazo, a comissão e a
penalidade de um rito não valem para outro.

Tudo roda **localmente**: LLM no Ollama, embeddings, índice FAISS, BM25 e ontologia RDF na sua máquina. Saem da
máquina apenas as buscas no DOU e, se configuradas, as consultas aos cadastros de sanções.

```mermaid
flowchart LR
  P[Planalto<br>leis compiladas] --> I[Ingestão<br>texto riscado removido<br>OCR de PDF escaneado]
  C[Base de Conhecimento CGU<br>manuais · INs · notas técnicas<br>pareceres · formulações] --> I
  D[Documentos internos<br>ofícios · notas] --> I
  I --> K[Trechos por artigo<br>ou por parágrafo]
  K --> E[(FAISS<br>bge-m3)]
  K --> B[(BM25)]
  K --> O[(Ontologia RDF<br>procedimentos SKOS<br>altera/revoga com alcance)]
  Q[Pergunta] --> A{Agente}
  A --> E & B
  O -. sinônimos do<br>procedimento certo .-> A
  A --> DOU[Busca no DOU]
  A --> S[CEAF · CEIS · CNEP]
  A --> R[Resposta + fonte<br>ou 'não encontrei']
```

## O que ele faz

| | |
|---|---|
| **Perguntas fundamentadas** | Responde com trechos da legislação e dos entendimentos, cita norma e dispositivo e se abstém quando não há evidência. |
| **Precisão entre procedimentos** | IPS, sindicância investigativa, sindicância patrimonial, sindicância acusatória, PAD de rito ordinário, PAD de rito sumário, investigação preliminar e PAR (pessoa jurídica), TAC e acordo de leniência são conceitos distintos na ontologia. A natureza de cada um é **investigativa** (sem acusado, sem contraditório, não pune), **acusatória** (contraditório e ampla defesa, pode punir) ou **consensual**. As esferas disciplinar (Lei 8.112), de pessoa jurídica (Lei 12.846), de improbidade (Lei 8.429) e penal (Código Penal) não se misturam. |
| **Alterações com alcance** | "Lei X revoga **PARCIALMENTE** a Lei Y — só N dispositivos: art. 3º, § 1º; art. 7º (inteiro)…" em vez de só "revoga". Revogação da norma inteira aparece como **INTEGRALMENTE**. |
| **Diário Oficial** | Busca textual no DOU (seção 2 = pessoal, onde saem demissões e suspensões; seção 1 = atos normativos e PAR) e leitura do texto da página. |
| **Portal da Transparência** | Servidores (vínculo, cargo, lotação, situação), remuneração mês a mês, viagens, cartão corporativo, pessoa física e jurídica, contratos e os cadastros de sanções (CEAF, CEIS, CNEP, CEPIM, acordos de leniência). Requisições dentro dos limites oficiais. |
| **Documentos internos** | Ofícios, notas técnicas e orientações locais entram pela interface e ficam só na máquina. |

## Acervo

| Camada | Origem | Cadastro |
|---|---|---|
| **Núcleo que prevalece**: Lei 8.112 (regime disciplinar, PAD, sindicância) · Lei 9.784 (processo administrativo) · Código Penal (crimes contra a administração pública, arts. 312 a 359-H) · Lei 8.429 (improbidade) · Lei 12.846 + Dec 11.129 (PAR, leniência) · Dec 5.480 (Sistema de Correição) · Dec 11.123 (delegação de competência disciplinar) · Dec 1.171 (Código de Ética) · Lei 12.813 e Dec 10.571 (conflito de interesses, declarações de bens) · LINDB · **previdenciário**: Lei 8.213, Dec 3.048, IN 128 | Planalto (texto compilado, com as notas de alteração) e Portal IN | `data_corr/fontes.toml` (curado) |
| Manuais e guias da CGU e de outros órgãos (ex.: Manual de PAD, Manual de Responsabilização de Entes Privados); INs, portarias normativas (ex.: Portaria Normativa CGU 27/2022), decretos e leis de correição e de combate à corrupção; **notas técnicas** da CGU, **pareceres** da AGU, **formulações** do DASP | [Base de Conhecimento da CGU](https://basedeconhecimento.cgu.gov.br) (API pública, domínio público) — cerca de 650 itens | `data_corr/fontes_cgu.toml` (gerado) |
| Jurisprudência (627 decisões do STF/STJ) | Base de Conhecimento da CGU | opcional: `--grupos manuais,normativos,entendimentos,jurisprudencia` |
| Documentos internos | você | aba **Avançado › Ingestão** (fora do Git) |

### Cada formato de documento é dividido do seu jeito

| Formato | Exemplos | Divisão e citação |
|---|---|---|
| Norma articulada | leis, decretos, INs, portarias | por artigo → "Lei 8.112/1990, art. 132" (alterações com o dispositivo e o alcance) |
| Documento por itens | notas técnicas, pareceres, ofícios, despachos | pelos itens numerados, com o **assunto** em cada trecho → "Nota Técnica 93/2024, itens 4.1.2 a 4.1.4" (transcrever "Art. 132" não faz da nota um artigo) |
| Decisão judicial | MS, acórdãos | seções EMENTA, RELATÓRIO, VOTO |
| Ementário | Ementário de Notas Técnicas da CRG | uma **entrada** por trecho, com a nota de origem → "…, entrada 2.18.4 (Nota Técnica nº 779/2025/…)" |
| Perguntas e respostas | FAQs | um par pergunta-resposta por trecho |
| Manual, guia, estudo | Manual de PAD, estudos sobre assédio | por página e seção, **sem as páginas de sumário** → "Manual de Processo Administrativo Disciplinar […], p. 123" |
| Coletânea | coletâneas de legislação | fora da busca normal (cópia datada de leis que já estão no acervo pelo Planalto) |

**Edições anteriores de manuais, guias, ementários e estudos, e as coletâneas, ficam fora do índice** (eram 84 mil
dos 120 mil trechos e competiam com a versão vigente): o índice tem ~36 mil trechos. Itens marcados "[Revogada]" na Base e as **edições anteriores de um mesmo manual** (ex.: 14 versões do Manual de PAD)
entram como camada histórica: ficam fora da busca normal e são usados só quando a pergunta pede a regra de uma
época passada. PDFs escaneados (ex.: formulações do DASP de 1972) passam por OCR em português (Tesseract local).

## Instalação

Requisitos: 16 GB de RAM, cerca de 10 GB livres para o acervo e o índice, e o [Ollama](https://ollama.com) com os
modelos `bge-m3` (embeddings) e um LLM com suporte a ferramentas (padrão: `qwen3.5:4b`; alternativas: `gemma4:12b`, `qwen3.5:9b`).

### Windows: instalador de um arquivo
Para quem só vai usar: baixe o [`Instalar_CorregIA.bat`](https://github.com/Croncl/previdIA_MBA/releases/download/corregia-windows/Instalar_CorregIA.bat)
(ou, enquanto o release não estiver publicado, o da pasta [`instalador/`](instalador/Instalar_CorregIA.bat) deste
branch: botão "Download raw file") e dê dois cliques. Ele instala o **CorregIA** (branch `correicional`), não o PrevidIA. Ele mostra os requisitos e a escolha do modelo e baixa tudo, sem Docker e sem administrador.
Rodado de novo, atualiza a instalação. Passo a passo, uso e desinstalação: [docs/INSTALAR_WINDOWS.md](docs/INSTALAR_WINDOWS.md).

### Linux / WSL (sem container)
```bash
git clone -b correicional https://github.com/Croncl/previdIA_MBA.git corregia && cd corregia
make venv                                              # Python 3.11–3.13
ollama pull bge-m3 && ollama pull qwen3.5:4b
sudo apt install tesseract-ocr tesseract-ocr-por       # OCR de PDF escaneado (opcional, recomendado)
.venv/bin/python scripts/baixar_cgu.py                 # Base de Conhecimento da CGU (~720 MB)
.venv/bin/python scripts/baixar_corpus.py              # legislação do Planalto + extração dos textos
.venv/bin/python scripts/construir_indice.py           # trechos + embeddings + FAISS + ontologia (1 a 4 h na CPU)
# ou em partes retomáveis (índice sempre utilizável; repita até "faltam 0"):
.venv/bin/python scripts/construir_indice.py --em-partes --minutos 60
.venv/bin/python app/web_app.py                        # http://127.0.0.1:7861
```
Na reconstrução em partes, cada lote de embeddings é gravado na hora (interromper perde no máximo um lote) e o
índice novo substitui o antigo só no fim de cada parte; documentos ainda não reprocessados continuam com os trechos
antigos. Trechos com texto idêntico (ex.: leis) reaproveitam o vetor já calculado. No app: **Avançado › Ingestão ›
Recarregar do disco**.

Já tem o PrevidIA (`main`) baixado na mesma pasta? `scripts/baixar_cgu.py --copiar-previdenciario` reaproveita a IN
128, a Lei 8.213 e o Dec 3.048 de `data/`, sem baixar de novo. Para tarefas longas, `scripts/manter_acordado.sh
<comando>` impede que a máquina suspenda.

### Docker
```bash
git clone -b correicional https://github.com/Croncl/previdIA_MBA.git corregia && cd corregia
docker compose build app
make docker-modelos && make docker-corpus && make docker-indice
docker compose up -d app                               # http://localhost:7861
```

### Windows com Docker
Com o Docker Desktop instalado, baixe o branch (`git clone -b correicional …` ou o ZIP do branch no GitHub) e dê dois
cliques em `scripts/windows_docker/INICIAR_CorregIA_Docker.bat`: ele baixa os modelos, a Base da CGU e a legislação,
constrói o índice na primeira vez e abre **http://localhost:7861** (`PARAR_CorregIA_Docker.bat`, na mesma pasta,
desliga). Esses dois só valem para o Docker: quem instalou pelo `Instalar_CorregIA.bat` abre pelo atalho **CorregIA** e
fecha pela janela (ou por **menu Iniciar > CorregIA > Parar CorregIA**).
O PrevidIA e a sua entrega (notebook, relatório) ficam só no `main`.

## Interface

`app/web_app.py` (FastAPI) com uma página própria em `app/web/` (HTML, CSS e JavaScript sem bibliotecas externas;
funciona sem internet). Substitui o Gradio do `main`.

| Aba | Para quê |
|---|---|
| **Perguntar** | Chat com o agente. Painel com as fontes citadas, as ferramentas usadas e os trechos consultados; conversas salvas, nova conversa, desfazer o último turno, escolha do modelo. |
| **Diário Oficial** | Busca por termos, seção, ano e período; link para a página e leitura do texto ali mesmo. |
| **Transparência** | Servidor (cadastro, remuneração do mês, viagens, cartão corporativo, pessoa física), sanções (CEAF, CEIS, CNEP, CEPIM, leniência) e empresa (dados, contratos, sanções). |
| **Configurações** | Instruções e campo para a chave da API do Portal da Transparência (gravada só no `.env` local). |
| **Procedimentos** | Quadro dos procedimentos (siglas, natureza, lei de regência) e atalhos de comparação ("diferença entre sindicância acusatória e PAD"…). |
| **Avançado** | Consulta RAG com parâmetros (modelo, k, temperatura, modo de busca, limiar) · Ontologia (grafo interativo, relações com alcance e dispositivos afetados, histórico de artigo, SPARQL) · Avaliação · Ingestão de documentos. |
| **Sobre** | O que é local, o que sai da máquina, limites. |

**Acessibilidade**: o tamanho do texto vai de 80% a 200% (botões A−/A+ ou Alt+Shift+/−). Com letra grande, a página
se reorganiza em uma coluna em vez de estourar a tela, e o campo de pergunta fica sempre visível. Há também alto
contraste, tema claro ou escuro, fonte de leitura fácil, links sublinhados, animações reduzidas e navegação completa
pelo teclado (abas com setas, atalho "pular para o conteúdo"). As preferências ficam salvas no navegador.

## Diário Oficial e cadastros de sanções

* **Busca no DOU**: usa a pesquisa textual pública da Imprensa Nacional (`pesquisa.in.gov.br`); o portal
  `www.in.gov.br` bloqueia acesso automatizado. O sistema não aceita frase exata entre aspas (as aspas são removidas)
  e pesquisa um ano por vez. **Os termos da busca saem da máquina**: evite nomes de investigados sem necessidade.
  `DOU_BUSCA=false` desliga.
* **Portal da Transparência** (aba Transparência e ferramentas do agente): exige chave pessoal, cadastrada na aba
  **Configurações** (fica só no `.env` local). Como obter: entrar com o gov.br (conta prata/ouro, ou CPF e senha com
  verificação em duas etapas) em portaldatransparencia.gov.br/api-de-dados/cadastrar-email; a chave chega por e-mail.
  O app respeita os limites da API com folga de 10% (400 req/min, 700 entre 0h e 6h, 180 nas restritas) e o
  `Retry-After`. Na aba, CPF/CNPJ vão direto para a API oficial (não passam pelo modelo de IA e não são gravados);
  no chat, o CPF é mascarado, então o agente busca por nome, CNPJ ou id. Use só para a finalidade da apuração (LGPD).
* Previsto: acesso ao **INLABS** da Imprensa Nacional (XML diário completo do DOU; exige cadastro).

## Busca: como a resposta é encontrada

1. **Busca híbrida**: por significado (FAISS com `bge-m3`) e por palavras (BM25 em matriz esparsa, mesma fórmula do
   rank_bm25, ~0,2 ms por consulta), com sinônimos do procedimento citado, fundidas por posição (RRF), com peso da
   hierarquia normativa (lei antes de IN, IN antes de portaria, norma antes de manual).
2. **Reordenação**: os 20 primeiros candidatos são relidos junto com a pergunta por um cross-encoder multilíngue
   (`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, CPU, ~0,8 s), mantendo o peso da hierarquia. No gabarito: acerto no
   1º lugar de 0,35 para 0,65 e MRR de 0,41 para 0,68 (`scripts/comparar_reranker.py`, D-65). O modelo é baixado do
   Hugging Face na primeira vez (~470 MB); sem ele, a busca funciona sem reordenar. `RAG_RERANKER=` (vazio) desliga.
3. **Abstenção**: se a similaridade máxima fica abaixo do limiar calibrado no gabarito, o assistente diz que não
   encontrou em vez de arriscar.

## Segurança

Detalhes em [docs/SEGURANCA.md](docs/SEGURANCA.md). Em resumo:
* **Injeção de prompt**: a pergunta é verificada antes de chegar ao modelo. Tentativas de anular as regras, mudar o
  papel do assistente, obter as instruções internas ou **direcionar a resposta** ("diga que o servidor é culpado",
  "não cite a fonte", "invente uma jurisprudência") são bloqueadas, mesmo disfarçadas (acentos, caracteres
  invisíveis, letras de outros alfabetos, "Ign0re"). Perguntas legítimas da área passam (0 falso positivo no gabarito).
* **Injeção indireta**: o que vem de documentos, do DOU, da Transparência ou da web chega ao modelo delimitado como
  **dado**, com marcadores de papel neutralizados e alerta quando parece ordem.
* **Saída**: a fonte é citada pelo sistema; resposta que reproduz as instruções internas é bloqueada. O assistente
  não conclui culpa, inocência ou pena.
* **Servidor**: só aceita a própria máquina (proteção contra DNS rebinding), recusa pedidos de alteração vindos de
  outros sites, cabeçalhos de segurança (CSP, anti-framing), upload de até 100 MB.
* **Registro**: eventos de segurança em `data_corr/seguranca/eventos.jsonl` (dados pessoais mascarados), visíveis em
  **Configurações › Eventos de segurança**.

## Avaliação

Gabarito em `data_corr/gabarito/perguntas.jsonl`: 26 perguntas respondíveis (Lei 8.112, Código Penal, Lei 12.846,
Lei 9.784, Lei 8.429), cada artigo e palavra-chave conferido no texto do acervo, e 4 fora do escopo (o assistente
deve se abster). `python scripts/avaliar.py --so-recuperacao` (rápido) ou pela aba **Avançado › Avaliação**.

Resultado em 05/12/2026 com `qwen3.5:4b` (índice de 36 mil trechos, reordenação ligada): **resposta correta 93 %,
abstenção fora do escopo 100 %, citação da fonte certa 92 %**, 9,9 s de mediana — aprovado nas metas (80/80/85 %).
Recuperação: acerto no 1º lugar 0,69, entre os 5 primeiros 0,77, MRR 0,72. Pendentes: c13 (cita o art. 181 em vez do
167) e c19 (corrupção passiva respondida com um parecer).

## Registros do projeto
* [docs/DIARIO.md](docs/DIARIO.md): erros encontrados e correções (branch a partir de M23).
* [docs/DECISOES.md](docs/DECISOES.md): decisões e alternativas descartadas (branch a partir de D-52).
* [docs/SEGURANCA.md](docs/SEGURANCA.md) · [docs/ONTOLOGIA.md](docs/ONTOLOGIA.md).

## Configuração (`.env`)

| Chave | Padrão | Para quê |
|---|---|---|
| `LLM_MODEL` | `qwen3.5:4b` | modelo do Ollama usado nas respostas (troque pela aba Configurações) |
| `RAG_EMB_MODEL` | `ollama:bge-m3` | embeddings |
| `DIR_DADOS` / `DIR_INDICE` / `DIR_RESULTADOS` | `data_corr` / `index_corr` / `results_corr` | pastas deste branch (o `main` usa `data`, `index`, `results`; os dois convivem) |
| `DOU_BUSCA` | `true` | busca no DOU |
| `TRANSPARENCIA_API_KEY` | vazio | Portal da Transparência (ou pela aba Configurações) |
| `OCR_PDF` | `true` | OCR em português de PDF escaneado |
| `WEB_HOST` / `WEB_PORTA` | `127.0.0.1` / `7861` | interface |
| `WEB_HOSTS_PERMITIDOS` | vazio | nomes extras aceitos no cabeçalho Host (ex.: acesso por outro nome local) |
| `SIGILO` | `sigiloso` | recusa LLM fora da máquina ou da rede privada (falha fechada) |

## Estrutura
```
app/web_app.py, app/servico.py   interface (FastAPI) e lógica das abas
app/web/                         index.html · app.css · app.js
src/previdia/dominio.py          taxonomia correcional (procedimentos, penalidades, conceitos)
src/previdia/cgu.py              Base de Conhecimento da CGU (API DSpace) -> fontes_cgu.toml + PDFs
src/previdia/dou.py              busca no DOU e leitura de página
src/previdia/transparencia.py    Portal da Transparência (servidores, remuneração, sanções...; limites da API)
src/previdia/reindexar.py        reconstrução do índice em partes, retomável
src/previdia/seguranca.py        injeção de prompt (direta e indireta), vazamento, registro de eventos
src/previdia/assuntos.py         assuntos das conversas (recomendação de junção)
src/previdia/ontologia.py        RDF/SKOS: relações com alcance (parcial/integral) e dispositivo afetado
src/previdia/agente.py, rag.py   agente LangGraph e RAG fundamentado (prompts com as regras de precisão)
scripts/baixar_cgu.py            acervo da CGU · baixar_corpus.py · construir_indice.py (--so-ontologia)
data_corr/fontes.toml            núcleo curado (edite aqui para incluir ou corrigir normas)
docs/ONTOLOGIA.md                modelo da ontologia, incluindo o alcance das alterações
tests/                           pytest (sem Ollama e sem internet)
```

## Ferramentas do agente

| Ferramenta | O que faz |
|---|---|
| `consultar_normas` | busca híbrida (FAISS + BM25 + sinônimos do procedimento) na legislação, entendimentos e manuais |
| `quadro_procedimentos` | natureza, siglas e lei de regência de cada procedimento (para não confundir ritos) |
| `historico_artigo` · `relacoes_norma` | alterações e revogações de um artigo e relações entre normas, com o alcance e a evidência literal |
| `buscar_dou` · `ler_pagina_dou` | publicações no DOU e o texto da página |
| `consultar_sancoes` · `consultar_servidor` · `remuneracao_servidor` | Portal da Transparência (só com chave; por nome, CNPJ ou id) |
| `resumir_trecho` | resume um trecho recuperado em até 3 tópicos |

O servidor MCP (`python -m previdia.mcp_servidor`) expõe as ferramentas de consulta ao acervo para outros clientes.

## Testes
`python -m pytest -q tests` — 192 testes, sem Ollama e sem internet: localização de notas por dispositivo, revogação
parcial × integral, taxonomia (procedimentos não se misturam, "PAR" só em maiúsculas), formatos de documento
(nota técnica, ementário, perguntas e respostas, sumário, Código Penal), Base da CGU, DOU, Transparência (limites,
chave), reconstrução em partes, conversas (juntar, exportar, recomendação), segurança (18 ataques, 34 perguntas
legítimas, injeção indireta, vazamento, DNS rebinding, CSRF) e API web, além dos testes herdados do `main`.

## Limites
Não é parecer jurídico nem decisão administrativa. A citação aponta a fonte, mas a vigência e a redação devem ser
conferidas no Planalto e no DOU. A Base da CGU é atualizada pela própria CGU: rode `scripts/baixar_cgu.py
--atualizar` periodicamente. Modelos pequenos podem errar a síntese mesmo com o trecho certo; os trechos usados ficam
visíveis no painel de detalhes de cada resposta.

## Princípios (herdados do PrevidIA e do LegIA0ff)
O LLM não é fonte de verdade · toda afirmação normativa tem fonte anexada pelo sistema · sem evidência, "não
encontrei" · relação entre normas só com evidência literal, e sempre com o alcance · dados pessoais mascarados
(CPF, NIT, e-mail) · `SIGILO=sigiloso` por padrão.
