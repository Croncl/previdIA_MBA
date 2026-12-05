# CorregIA — branch `correicional`

Assistente local para apoio à condução de **PAD, sindicâncias, IPS, PAR e TAC**: legislação, entendimentos
(notas técnicas da CGU, pareceres AGU, formulações DASP), manuais da CGU, documentos internos e busca no **Diário
Oficial**. Mesmo motor do PrevidIA (RAG híbrido FAISS + BM25, ontologia RDF, agente LangGraph, LLM local no Ollama),
com acervo, taxonomia, prompts e interface próprios.

## Subir

```bash
make venv                      # ou: docker compose build app
python scripts/baixar_cgu.py --copiar-previdenciario   # Base de Conhecimento da CGU (~650 itens) + IN 128/8.213/3.048 do main
python scripts/baixar_corpus.py                        # núcleo do Planalto (8.112, 9.784, CP, 12.846...) + extração de texto
python scripts/construir_indice.py                     # chunks + embeddings (bge-m3 no Ollama) + FAISS + ontologia
python app/web_app.py                                  # http://127.0.0.1:7861
```
Com Docker: `make docker-corpus && make docker-indice && docker compose up -d app` → http://localhost:7861.

Os dados deste branch ficam em `data_corr/`, `index_corr/` e `results_corr/` (o `main` continua em `data/`, `index/`,
`results/`): os dois índices convivem na mesma pasta de trabalho.

## Acervo

| Camada | Origem | Onde |
|---|---|---|
| Núcleo que prevalece: Lei 8.112, Lei 9.784, Código Penal (crimes contra a administração pública), Lei 8.429, Lei 12.846 + Dec 11.129 (PAR), Dec 5.480 (SisCor), Dec 11.123 (delegação de competência disciplinar), Dec 1.171, Lei 12.813, Dec 10.571, LINDB; Lei 8.213, Dec 3.048, IN 128 | Planalto (texto compilado, com as notas de alteração) e Portal IN | `data_corr/fontes.toml` (curado) |
| Manuais e guias da CGU e de órgãos externos; INs, portarias normativas (ex.: Portaria Normativa CGU 27/2022), decretos e leis de correição e de combate à corrupção; notas técnicas CGU, pareceres AGU, formulações DASP | Base de Conhecimento da CGU (API pública, domínio público) | `data_corr/fontes_cgu.toml` (gerado por `scripts/baixar_cgu.py`) |
| Jurisprudência (627 decisões STF/STJ) | Base de Conhecimento da CGU | opcional: `--grupos manuais,normativos,entendimentos,jurisprudencia` |
| Documentos internos (ofícios, notas técnicas da corregedoria, orientações locais) | você | aba **Avançado › Ingestão** (ficam só na máquina, fora do Git) |

Itens marcados "[Revogada]" na Base e **edições anteriores de um mesmo manual** (ex.: 14 versões do Manual de PAD)
entram como camada histórica: fora da busca normal, usados só quando a pergunta pede a regra de uma época passada.

## Precisão entre procedimentos

`src/previdia/dominio.py` define cada procedimento como conceito SKOS próprio — IPS, sindicância investigativa,
sindicância patrimonial, sindicância acusatória, PAD de rito ordinário, PAD de rito sumário, investigação preliminar
e PAR (pessoa jurídica), TAC, acordo de leniência — com natureza **investigativa** (sem acusado, sem contraditório,
não pune), **acusatória** (contraditório e ampla defesa, pode punir) ou **consensual**. Os sinônimos de um
procedimento nunca expandem a busca de outro, e o prompt proíbe transpor prazo, comissão ou penalidade de um rito
para outro, ou misturar as esferas disciplinar (8.112), de pessoa jurídica (12.846), de improbidade (8.429) e penal.
"PAR" só é reconhecido em maiúsculas ("a par de" é português comum).

## Ontologia: alcance das alterações

Toda relação de alteração diz **quais dispositivos** e o **alcance**: "Lei 9.527/1997 revoga PARCIALMENTE
Lei 8.112/1990 — só N dispositivo(s): art. X, § 2º; art. Y (inteiro)…" × "… revoga INTEGRALMENTE … (a norma
inteira)". Ver `docs/ONTOLOGIA.md`, "Alcance". `python scripts/construir_indice.py --so-ontologia` regenera só o grafo.

## Diário Oficial e cadastros de sanções

* **Busca no DOU** (aba Diário Oficial e ferramenta `buscar_dou` do agente): pesquisa textual do sistema da
  Imprensa Nacional (`pesquisa.in.gov.br`), por seção (2 = pessoal, onde saem demissões e suspensões; 1 = atos
  normativos e PAR), ano e período; "Ler o texto aqui" extrai a página em PDF e foca no ato. O sistema não aceita
  frase exata entre aspas (as aspas são removidas). **Os termos saem da máquina**: `DOU_BUSCA=false` desliga.
* **CEAF / CEIS / CNEP** (Portal da Transparência): expulsões de servidores e empresas punidas (PAR). Exige chave
  gratuita em `TRANSPARENCIA_API_KEY`. Busca por nome ou CNPJ, nunca por CPF.

## Interface

`app/web_app.py` (FastAPI) + `app/web/` (HTML/CSS/JS sem bibliotecas externas, funciona offline). Abas:
**Perguntar** (agente com fontes, ferramentas e trechos; conversas salvas), **Diário Oficial**, **Procedimentos**,
**Avançado** (Consulta RAG com parâmetros, Ontologia com grafo/relações/histórico/SPARQL, Avaliação, Ingestão) e
**Sobre**. Acessibilidade: tamanho do texto de 80% a 200% (A−/A+ ou Alt+Shift+/−), em que a página se reorganiza
em vez de estourar a tela (o campo de pergunta fica sempre visível); alto contraste; tema claro/escuro; fonte de
leitura fácil; sublinhar links; reduzir animações. Preferências salvas no navegador.

## Configuração (.env)

| Chave | Padrão | Para quê |
|---|---|---|
| `DIR_DADOS` / `DIR_INDICE` / `DIR_RESULTADOS` | `data_corr` / `index_corr` / `results_corr` | separar do índice do main |
| `DOU_BUSCA` | `true` | busca no DOU (termos saem da máquina) |
| `TRANSPARENCIA_API_KEY` | vazio | CEAF/CEIS/CNEP |
| `WEB_HOST` / `WEB_PORTA` | `127.0.0.1` / `7861` | interface |
| `LLM_MODEL`, `RAG_EMB_MODEL`, `SIGILO`… | como no main | ver README.md |

Limites: não é parecer jurídico; o assistente cita, mas a vigência e a redação devem ser conferidas no Planalto/DOU;
a Base da CGU é atualizada pela CGU — rode `scripts/baixar_cgu.py --atualizar` periodicamente.
