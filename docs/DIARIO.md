# DIARIO (erros e correcoes)

Modelo de bloco:
```
## AAAA-MM-DD - Mxx - titulo do erro
- Sintoma: ...
- Causa: ...
- Correcao: ...
```

## 2026-11-27 - M00 - projeto reescrito como previdia (substitui src/inss_iag)
- Sintoma: desenho anterior (inss_iag, sem Docker, ciclo/hitl/cenarios) não cobria FAISS, ontologia nem container.
- Causa: mudança de escopo da atividade (ver PREVIDIA_CONTEXTO_v2.md e docs/DECISOES.md D-01 a D-11).
- Correcao: pacote src/previdia; o código antigo fica no histórico do Git.

## 2026-11-28 - M01 - app Gradio não subia: theme em launch()
- Sintoma: `TypeError: Blocks.launch() got an unexpected keyword argument 'theme'` no Gradio 5.
- Causa: `theme=` no launch() é API do Gradio 6; no 5 vai em gr.Blocks(). requirements aceitava as duas.
- Correcao: detecta a versão (GR6) e passa theme/Chatbot(type) no lugar certo; requirements `gradio>=5.0,<7`.
  Testado: HTTP 200 com Gradio 5.50 e 6.32.

## 2026-11-28 - M02 - fonte duplicada na resposta do agente
- Sintoma: com gpt-oss:20b a resposta trazia "Fonte: ..." escrito pelo modelo + a fonte anexada pelo sistema.
- Causa: o modelo ignora a regra "não escreva a fonte" do prompt.
- Correcao: guardrail_saida remove linhas "Fonte:" do modelo (só o sistema cita, D-08); teste
  test_fonte_escrita_pelo_modelo_e_removida.

## 2026-11-28 - M03 - Livro XII (ACPs) descartado pelo chunking
- Sintoma: Portaria Conjunta 94/2024 com 69 mil caracteres gerava 22 trechos (25% do texto).
- Causa: após o último artigo, tudo a partir de um título (Seção/Livro) era cortado; o Livro XII lista ações civis
  públicas sem "Art.".
- Correcao: `_blocos_fora_de_artigo` -> trechos `anexo` com hierarquia (exige rótulo ou frase com pontuação). As 120
  ACPs entram; test_texto_fora_de_artigo_vira_anexo_com_hierarquia.

## 2026-11-28 - M04 - artigo cortado por "Seção III, especialmente..."
- Sintoma: Lei 8.213 art. 44 sem o § 2º.
- Causa: a quebra de linha do Planalto deixa "Seção III, especialmente no art. 33" no início da linha e
  RX_HIERARQUIA tratava como título, encerrando o artigo.
- Correcao: lookahead no RX_HIERARQUIA (só fim de linha, travessão, parêntese ou palavra em caixa alta depois do
  numeral); test_frase_quebrada_com_secao_nao_corta_artigo.

## 2026-11-28 - M05 - IN 128 do DOU 404 / Portal IN vazio
- Sintoma: URL do DOU no fontes.toml dava 404; portalin.inss.gov.br baixava 1,7 KB.
- Causa: DOU bloqueia robôs (inclusive Firefox headless); o Portal IN é Angular.
- Correcao: `navegador = true` + `corpus.baixar_renderizado` (Playwright). DOU: download manual.

## 2026-11-28 - M06 - "bloqueio de robôs" do DOU era manutenção
- Sintoma: toda URL do in.gov.br/web/dou devolvia a mesma página 404 (134 KB), inclusive no Firefox headless.
- Causa: o portal estava em manutenção (aviso da Imprensa Nacional); não era bloqueio.
- Correcao: `corpus.baixar_dou` usa o sistema alternativo (pesquisa.in.gov.br): PDF por página + `recortar_ato_dou`.
  Portaria Conjunta 33/2025 (15 artigos) e Portaria 1.919/2026 baixadas sem intervenção manual.

## 2026-11-28 - M07 - Portaria 1.919/2026 do dia errado
- Sintoma: o texto de 13/01/2026 diferia do citado pela Portaria 1.930 ("republicada ... em 14 de janeiro").
- Causa: o ato foi republicado por incorreção; a 1ª busca achou a edição original.
- Correcao: fontes.toml aponta para a republicação (DOU 14/01/2026, p. 74-75). Diferenças reais: filas do art. 2º,
  § 3º e art. 4º.

## 2026-11-28 - M08 - setup parado 90 min (rede lenta / suspensão)
- Sintoma: `playwright install firefox` com 16 KB em 90 min; `ollama pull` parado; PyPI e Planalto em timeout.
- Causa: rede a ~0,5 MB/s e sem retry; possível suspensão no meio (o journal não confirmou).
- Correcao: retry exponencial nos downloads e scripts (D-30), `manter_acordado.sh`; no momento, Firefox e
  originais reaproveitados do scratchpad (mesma versão / mesmas fontes) e índice montado sem rede (HF_HUB_OFFLINE).
- Cuidado: um laço "enquanto existir processo X" com `pgrep -f X` encontra a si mesmo (a linha de comando contém X)
  e nunca termina; o bloqueio de suspensão ficaria para sempre. Usar `exec systemd-inhibit ... comando`.


## 2026-11-28 - M09 - notas "(Redação\ndada ...)" não eram reconhecidas
- Sintoma: "(Redação dada pela Lei nº 9.876...)" no meio do texto dos artigos (275 trechos) e fora da ontologia.
- Causa: o Planalto quebra a linha dentro da nota; NOTA_ALTERACAO e RX_NOTA exigiam espaço entre "Redação" e "dada".
- Correcao: `\s+` nos dois padrões; +1.241 notas reconhecidas (18.223 -> 19.464); sobras 275 -> 8. Ontologia
  196.654 -> 204.851 triplas.

## 2026-11-28 - M10 - .env antigo escondia os padrões novos
- Sintoma: gabarito em 0,64 depois de ingerir a IN 77, embora nenhum trecho dela entrasse no top-5.
- Causa: o .env foi criado do .env.example antes da D-32 e mantinha RAG_MAX_POR_NORMA=3 (o .env vence o padrão do
  código). Não era efeito da IN 77.
- Correcao: .env recriado do exemplo (sem personalizações do usuário: conferido por diff); config.py avisa quando o
  .env não tem chaves que existem no .env.example.

## 2026-11-28 - M11 - normas revogadas mudavam o BM25 dos vigentes
- Causa: o IDF do BM25 era calculado sobre todo o acervo, incluindo os 1.080 trechos da IN 77.
- Correcao: BM25 separado só dos vigentes para a busca normal (o completo fica para a histórica); teste
  test_bm25_dos_vigentes_nao_muda_com_revogadas_no_acervo.

## 2026-11-28 - M12 - redação revogada no corpus como se valesse
- Sintoma: o art. 20 da LOAS tinha o § 3º novo (Lei 14.176/2021) E o antigo ("Considera-se incapaz ... inferior a 1/4").
- Causa: o Planalto marca texto revogado também com `<span style="text-decoration: line-through">`; o extrator só
  removia `<strike>/<s>/<del>`. 259 ocorrências (Lei 8.212: 95, 8.213: 79, Dec 3.048: 46, LOAS: 24...).
- Correcao: extrair_html remove elementos com line-through; EXTRATOR_VERSAO força reprocessar o que foi extraído antes.
  Conferido com a Câmara: os dispositivos que só a Câmara lista são os revogados.

## 2026-11-28 - M13 - nota de revogação no artigo errado
- Sintoma: "(Revogado pela Lei nº 13.813, de 2019)" do art. 28-A aparecia como nota do art. 28 (idem 38 -> 37).
- Causa: com o artigo inteiro riscado removido, o rótulo sumia junto e a nota ficava no fim do artigo anterior.
- Correcao: D-35. Três armadilhas no caminho, cada uma com teste: redação antiga seguida da nova (mesmo rótulo, não
  manter); artigo revogado e recriado (art. 31 da Lei 8.213); várias redações riscadas em sequência (art. 38 da LOAS,
  art. 41 da Lei 8.213) — o contador de duplicatas só pode contar o trecho que de fato entra.

## 2026-11-28 - M14 - lfm2.5:8b recusava 70% das perguntas respondíveis
- Sintoma: acerto 27%, recusa indevida 70%, alucinação 0%; recusa mesmo com o artigo certo em 1º lugar (q04).
- Causa: saída JSON {"encontrou": false, "resposta": "<resposta correta>", "trechos_usados": [1]}. O Ollama gera os
  campos na ordem do esquema; com "encontrou" primeiro, o modelo pequeno decide antes de ler/escrever. O parser
  confiava só nesse campo. No modo texto, o modelo emite <think>...</think> mesmo com LLM_PENSAR=false.
- Correcao: D-37 (ordem do esquema/exemplos, regra de coerência, remoção do <think>); test_interpretar_saida_coerencia_e_pensamento.

## 2026-11-28 - M15 - fontes registradas sem papel/vigência
- Sintoma: 18 leis registradas por scripts/correlatas.py --registrar sem `papel = "alteradora"`.
- Causa: ingestao.registrar_no_toml tinha a lista de campos fixa, anterior a papel/vigência.
- Correcao: campos novos gravados quando diferem do padrão; teste test_registrar_no_toml_grava_papel_e_vigencia.

## 2026-11-28 - M16 - citação "Decreto 10.410/2020, art. 71" (artigo que não existe)
- Sintoma: o top-5 da q11 citava "Decreto 10.410/2020, art. 71"; o 10.410 tem 7 artigos. Idem "Lei 14.176/2021,
  art. 26-A".
- Causa: normas alteradoras trazem o texto novo entre aspas ("passa a vigorar com as seguintes alterações: 'Art.
  71 ...'"); só a 1ª linha da citação tem aspas, e as demais viravam artigos da própria alteradora.
- Correcao: em normas `papel = "alteradora"` só valem artigos em sequência (1, 2, 3...); o texto citado fica no
  artigo que o introduz. Teste test_alteradora_nao_cria_artigo_falso_com_texto_citado.

## 2026-11-28 - M17 - métrica de recuperação variava entre execuções
- Sintoma: o mesmo código dava hit@1 0,36 ou 0,39 (q01 em 1º ou 2º) conforme a execução.
- Causa: ordem de `set` (muda com PYTHONHASHSEED) em dois pontos: os sinônimos SKOS acrescentados à consulta
  (Expansor.termos — o texto do embedding mudava) e o "art. N" sem norma citada (por_referencia percorria todas as
  normas em ordem aleatória). Comparações de hoje na casa de uma pergunta (±0,03) podem ter sido ruído disso.
- Correcao: ordem fixa (conceitos ordenados; normas por hierarquia, principal antes de alteradora, vigente antes de
  revogada). Igual em 4 sementes; teste test_referencia_sem_norma_prefere_lei_e_ordem_estavel.

## 2026-11-28 - M18 - lacunas que o gabarito não pegava
- Sintoma: "O art. 38 da LOAS ainda está em vigor?" trazia o art. 38 da Lei 8.213; "Qual lei incluiu o auxílio-inclusão?"
  não tinha a resposta no contexto do LLM.
- Causa: "LOAS" não era reconhecida como Lei 8.742 e "em vigor" não ativava a camada histórica; a lei que incluiu o
  dispositivo só existe na nota de alteração, que sai do texto.
- Correcao: apelidos de normas (LOAS, Lei de Benefícios, RPS, Reforma da Previdência...; "BPC/LOAS" é o benefício,
  não a lei), gatilhos de vigência ("em vigor", "ainda vale"; "vigente" não), notas no contexto do LLM ("Histórico do
  dispositivo"), 12 perguntas propostas (p01-p12) para Livros, BPC, ACP, alteradoras, histórico, revogado e norma sem
  texto. Os ids n01-n08 já eram das não respondíveis (colisão evitada).

## 2026-11-28 - M19 - sinônimos da ontologia abafavam o termo decisivo no BM25
- Sintoma: p02 ("reavaliação do BPC por telemedicina") com o art. 2º da Portaria Conjunta 33 em 6º; denso o punha em
  2º, BM25 em 15º.
- Causa: a expansão SKOS acrescenta "benefício de prestação continuada; BPC; LOAS; amparo assistencial" à consulta do
  BM25; esses termos, repetidos nos artigos, venciam o termo raro "telemedicina".
- Correcao: BM25 da pergunta + sinônimos com peso 0,3 (a busca densa continua com a consulta expandida). Gabarito
  revisado + propostas: hit@1 0,45 -> 0,55, MRR 0,64 -> 0,69, hit@5 igual (0,89); p02 em 1º. No gabarito antigo,
  hit@5 0,67 -> 0,64 (uma pergunta) e MRR 0,53 -> 0,56. O peso reduz a dominância, não a elimina (teste documenta).

## 2026-11-28 - M20 - OOM killer fechou o navegador e o editor durante o benchmark
- Sintoma: janelas fechadas às 13:43 ("falha de kernel"); a sessão do assistente (dentro do VSCodium) caiu junto e
  o benchmark parou depois do gpt-oss:20b.
- Causa: falta de memória, não kernel. GPU integrada fixa os pesos na RAM (GTT): Qwen3.6 (23 GB) carregando numa
  instância temporária + ~15 GB de uso normal (desktop, navegador, editor) esgotaram os 41 GB. Com GPU, o Ollama do
  sistema ainda passou a usar contexto padrão de 32k (phi3:mini ocupando 15 GB em vez de 4). Na CPU, sem mmap, o
  Ollama também carrega tudo em memória anônima (disponível caiu a 5 GB).
- Correcao: LLMLocal.proteger_memoria — se tamanho + folga (MARGEM_MEMORIA_GB, padrão 10) não cabe na memória
  disponível, roda na CPU com use_mmap (pesos recuperáveis: mínimo de 16 GB disponíveis no teste); o benchmark
  descarrega os modelos entre um e outro; nunca duas instâncias do Ollama usando a GPU; vigia de memória durante
  rodadas longas. Recomendado no serviço: OLLAMA_CONTEXT_LENGTH=8192 e OLLAMA_MAX_LOADED_MODELS=1.

## 2026-11-28 - M21 - download do Hugging Face parado em 10 MB
- Sintoma: comparação de embeddings sem avançar; `model.safetensors.incomplete` do e5-base parado em 10 MB, com e
  sem o protocolo xet (`HF_HUB_DISABLE_XET=1`).
- Causa: a CDN do HF (us.aws.cdn.hf.co) entregava 10-40 KB/s por conexão nesta rede (o Ollama baixava a 2 MB/s ao
  mesmo tempo); o huggingface_hub não retoma uma conexão que para de mandar bytes.
- Correcao: download próprio em `comparar_embeddings.py` (8 faixas Range em paralelo, cada uma com retomada e
  novas tentativas: ~70 KB/s no total) e, principalmente, embeddings servidos pelo Ollama (`ollama:bge-m3`,
  `ollama:qwen3-embedding:0.6b`, `ollama:embeddinggemma`): download rápido e sem aceite de licença (o
  EmbeddingGemma no HF é restrito: HTTP 401).

## 2026-11-29 - M22 - CPU a 90 °C codificando na CPU
- Sintoma: na rodada noturna, a codificação do corpus com o e5-base (PyTorch, 8 threads) levou a Tctl a 90-91 °C
  a cada ~2 min.
- Causa: carga contínua em todos os núcleos físicos num notebook; LLM e embeddings no Ollama (GPU integrada) não
  passaram de ~60 °C.
- Correcao: `scripts/com_vigia.sh` (trava de suspensão + vigia): pausa os testes (SIGSTOP) a 90 °C e retoma a
  80 °C; caiu a 45 °C em 30 s todas as vezes (6 pausas, máximo 91 °C). Registro em
  results/noite/temperatura.csv. Preferir embeddings no Ollama (GPU) também por isso.


<!-- ============================================================ branch correicional (CorregIA) -->
## 2026-12-04 - M23 - "revoga" sem alcance parecia revogação da norma inteira
- Sintoma: aba Ontologia e ferramenta do agente diziam "Lei X revoga Lei Y (12 dispositivos)"; lia-se como revogação total.
- Causa: a agregação contava dispositivos por norma e descartava QUAIS; a nota não guardava onde estava no artigo.
- Correcao: `limpeza.localizar_notas` (caput, §, inciso, alínea, artigo inteiro); `prev:dispositivoAfetado` e
  `prev:alcance` (parcial/integral); descrição "revoga PARCIALMENTE … só N dispositivos: art. 16, inciso III…".
  Aba Ontologia por dispositivo (uma linha por artigo; grafo filtrado liga a norma aos nós de artigo). main e branch.

## 2026-12-04 - M24 - notas "de 26.11.99" sem ano
- Sintoma: nó "Lei 9.876" duplicado ao lado de "Lei 9.876/1999".
- Causa: RX_NOTA só aceitava ano com 4 dígitos.
- Correcao: `_ano_nota` lê dd.mm.aa (>= 30 -> 19xx).

## 2026-12-05 - M25 - Decreto 11.123/2022 cadastrado como "Sistema de Correição"
- Sintoma: título errado no fontes.toml.
- Causa: confusão no cadastro (o 11.123 delega competência disciplinar; o SisCor é o Dec 5.480/2005).
- Correcao: título corrigido, Dec 5.480 incluído; Dec 8.420/2015 marcado como revogado pelo 11.129 (a Base da CGU
  não marca no título).

## 2026-12-05 - M26 - 39 PDFs escaneados sem texto (Formulações DASP de 1972, notas, portarias)
- Correcao: OCR em português com Tesseract local no `extrair_pdf` (OCR_PDF=false desliga).

## 2026-12-05 - M27 - nota técnica dividida "por artigo" e trecho cortado no meio da palavra
- Sintoma: "Nota Técnica 93/2024, art. 132" (a nota só transcrevia a Lei 8.112); trecho começando em "mento dos assédios".
- Causa: 3+ linhas "Art." bastavam para tratar o texto como lei; sobreposição pegava os últimos 200 caracteres.
- Correcao: tipos não normativos nunca vão para a divisão por artigo (`chunks_documento`: itens 4.1.3., assunto e
  seção no cabeçalho; manual por página); sobreposição em limite de palavra.

## 2026-12-05 - M28 - Código Penal com números de artigo errados ("312-A" no lugar de 312)
- Sintoma: peculato, corrupção passiva e prevaricação não eram achados pelo número.
- Causa: em "Art. 312 - Apropriar-se", o traço separador e a 1ª letra do texto viravam sufixo ("312-A"); idem
  "Art. 2º - Ninguém" -> "2-N". Mesmo padrão no localizador de notas.
- Correcao: sufixo só colado ao número e sem ser início de palavra (`RX_ARTIGO`, `_MARCA_DISP`); 313-A, 2º-A mantidos.

## 2026-12-05 - M29 - busca de servidor por nome falhava na aba Transparência
- Sintoma: "consultar() got multiple values for argument 'nome'"; depois, 400 da API.
- Causa: o parâmetro da função chamava `nome`, igual ao campo da API; a API exige órgão (SIAPE) ou CPF além do nome;
  o filtro `descricao` de órgãos só aceita o nome exato.
- Correcao: `consultar(_consulta, ...)`; lista de órgãos do SIAPE em cache com busca aproximada e por sigla
  (INSS -> 57202); aviso antes de chamar a API; erros 400 traduzidos.

## 2026-12-05 - M30 - remuneração sempre vazia
- Causa: usava `servidor.id`; o endpoint de remuneração aceita `idServidorAposentadoPensionista`.
- Correcao: id certo; mês sugerido = 3 meses atrás (atraso de publicação), com aviso quando não publicado.

## 2026-12-05 - M31 - remover a chave da Transparência não valia na hora
- Causa: variável de ambiente vazia caía no valor lido na inicialização.
- Correcao: `TRANSPARENCIA_API_KEY` no ambiente (mesmo vazia) prevalece.

## 2026-12-05 - M32 - lista de conversas cortada e CSS inválido
- Sintoma: título sem "…" e botão de excluir fora da caixa; uma regra CSS anulada.
- Causa: item de grade crescendo até o conteúdo; text-overflow em `<button>`; comentário CSS fechado antes da hora.
- Correcao: `min-width: 0`, título num `<span>` com reticências; CSS reescrito.

## 2026-12-05 - M33 - navegador usando app.js antigo
- Correcao: index.html servido com `?v=<data>` nos estáticos e `Cache-Control: no-cache`.

## 2026-12-05 - M34 - avaliação sem gabarito no branch
- Sintoma: `FileNotFoundError: data_corr/gabarito/perguntas.jsonl`.
- Correcao: gabarito correicional (26 respondíveis + 4 fora do escopo), cada artigo e palavra-chave conferido no texto
  extraído do acervo.

## 2026-12-05 - M35 - guardrail de entrada fraco e sem proteção contra injeção indireta
- Sintoma: 5 padrões; texto vindo de ferramentas/documentos chegava ao modelo sem marcação.
- Correcao: `seguranca.py` (normalização contra ofuscação, 6 categorias, conteúdo externo como DADO, vazamento do
  prompt, registro de eventos) e endurecimento do servidor web. Ver docs/SEGURANCA.md.

## 2026-12-05 - M36 - avaliação: resposta certa, citação da nota técnica em vez da lei
- Sintoma: citação 73 %; prazo do PAD citado pela "Nota Técnica 2.189/2025" e não pela Lei 8.112, art. 152.
- Causa: o reconhecedor de "art. X da Lei Y" só conhecia leis previdenciárias; entendimentos não eram trocados pela lei.
- Correcao: D-67.

## 2026-12-05 - M37 - pergunta "fora do escopo" do gabarito tinha resposta no acervo
- Sintoma: abstenção 75 % (3 de 4); a "falha" foi "senha do CGU-PAD", respondida com a Portaria CGU 1.043/2007.
- Causa: gabarito mal rotulado (o acervo trata do acesso ao CGU-PAD).
- Correcao: n04 trocada por pergunta realmente fora do escopo; motivo registrado no próprio item.

## 2026-12-05 - M38 - CEAF filtrado por órgão sempre vazio
- Causa: no CEAF, `orgaoLotacao` é o nome da unidade ("INSS"), não o código SIAPE; o app convertia para dígitos.
- Correcao: só parâmetros de código são convertidos; campo "Órgão / unidade" na aba Sanções.

## 2026-12-05 - M39 - sinônimos da taxonomia que não eram sinônimos
- Sintoma: expansão de consulta tirava o trecho certo do top-10 em 3 perguntas (c01, c10, c15).
- Correcao: D-68.
