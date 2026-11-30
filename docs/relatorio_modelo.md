# PrevidIA — Protótipo RAG sobre normativos do INSS
**Relatório executivo e técnico** · MBA, disciplina de IA Generativa · gerado em $data
Trechos entre ⟪ ⟫ são para o grupo revisar/completar antes da entrega. Números e gráficos vêm da execução do notebook.

---

## PARTE EXECUTIVA

### 1. Problema de negócio
Servidores do INSS consultam diariamente um conjunto grande e mutável de normas (Lei 8.213/1991, Decreto 3.048/1999,
EC 103/2019, IN PRES/INSS 128/2022 e atos complementares). A redação é alterada com frequência, os nomes dos
benefícios mudaram com a reforma (ex.: "auxílio-doença" → "auxílio por incapacidade temporária") e a mesma regra se
espalha por lei, decreto e instrução normativa. Resultado: tempo alto de pesquisa, risco de aplicar redação revogada e
respostas divergentes entre unidades. ⟪incluir um indicador do grupo, se houver: tempo médio de pesquisa, volume de
consultas à área técnica, retrabalho em recursos⟫

**Proposta:** assistente de consulta que responde *apenas* com base no acervo normativo indexado, cita a norma e o
artigo de onde tirou a resposta (citação montada pelo sistema, não pelo modelo), recusa-se a responder quando não há
evidência e avisa quando o dispositivo tem histórico de alteração. Roda 100% local (sem envio de dados à nuvem).

### 2. Público usuário
- **Primário:** servidores de análise de benefícios e de atendimento (consulta rápida de requisitos, prazos, carência).
- **Secundário:** áreas técnicas e de normatização (relações entre normas, histórico de alterações via ontologia),
  capacitação de novos servidores.
- **Fora do público nesta versão:** segurados (exigiria linguagem simplificada, controle de acesso e responsabilidade
  institucional sobre a resposta).

### 3. Corpus documental
$tabela_corpus

Fonte: textos compilados do Planalto (leis, decretos, EC) e DOU (IN 128). O texto riscado das páginas compiladas
(redação revogada) é removido na ingestão ($revogados trechos removidos), e as notas "(Redação dada pela Lei nº …)"
são preservadas como metadado e evidência para a ontologia. Manifesto com hash SHA-256: `data/manifesto.json`.

### 4. Estratégia de chunking (justificativa)
**1 chunk = 1 artigo** (caput + parágrafos + incisos), com cabeçalho de contexto
("Lei 8.213/1991 > Capítulo II > Seção V > Art. 25"). Motivos: (a) o artigo é a unidade de sentido e de citação
jurídica; (b) permite citar "art. N" com exatidão; (c) evita misturar dispositivos de normas diferentes no mesmo
chunk. Artigos longos (> 1.600 caracteres) são divididos nas fronteiras de § e inciso, repetindo o caput como contexto.
Documentos sem artigos (notas técnicas, ofícios) caem automaticamente para janelas de parágrafos.
Comparação com a janela fixa do template (1.000 caracteres, sobreposição 200):

$tabela_chunking

![tamanho dos chunks](img/chunks_tamanho.png)

### 5. Modelo de embedding
`$emb` (dimensão $dim). Encoder multilíngue (XLM-RoBERTa large, 568 M parâmetros) treinado por contraste para
recuperação, servido pelo mesmo Ollama do LLM (GPU integrada via Vulkan). Escolhido entre cinco candidatos, todos
medidos só na recuperação, com o mesmo corpus, chunks e busca (`scripts/comparar_embeddings.py`;
`docs/MODELOS.md`). Com a busca do sistema, no gabarito, ele levou o hit@1 de 0,42 para 0,55 e o hit@5 de 0,67 para
0,79 em relação ao `multilingual-e5-small` usado antes. Nas perguntas propostas, o hit@1 foi de 0,55 para 0,73.
Também foram medidos o EmbeddingGemma-300M (2º), o Qwen3-Embedding-0.6B e o `multilingual-e5-base`, além do
baseline LSA (TF-IDF + SVD) (seção técnica 1).

### 6. Índice FAISS
`IndexFlatIP` com vetores normalizados (produto interno = cosseno), $n_chunks vetores, busca exata.
Com menos de 50 mil trechos o índice plano é exato e responde em milissegundos em CPU; IVF/HNSW só se justificariam
com corpus muito maior. O FAISS é combinado com BM25 (termos exatos, números de artigo) por *Reciprocal Rank Fusion*,
com uma 3ª lista para citação explícita ("art. 25 da Lei 8.213") e expansão de consulta por sinônimos da ontologia.
Arquivos: `index/faiss.index`, `index/vetores.npy`, `index/chunks_indexados.jsonl`, `index/indice_meta.json`.

### 7. Prompt fundamentado (grounded)
Regras: usar só os trechos numerados; devolver JSON `{encontrou, resposta, trechos_usados}` (saída estruturada
validada por JSON Schema no Ollama); não escrever norma/artigo de memória (o sistema anexa a fonte a partir de
`trechos_usados`); separar "Interpretação:" do que a norma diz; até 5 frases. Dois exemplos *few-shot* fictícios
ensinam o formato e a abstenção. Íntegra em `src/previdia/rag.py`. Comparação sem RAG × com RAG na seção técnica 2.

### 8. Conjunto de perguntas de avaliação
$n_perguntas perguntas em `data/gabarito/perguntas.jsonl`: $n_resp respondíveis (com norma e artigo esperados e
palavras-chave da resposta) e $n_nresp não respondíveis. Cobrem carência, qualidade de segurado, dependentes,
benefícios por incapacidade, pensão, BPC, regras de transição e cálculo. ⟪registrar quem revisou cada pergunta⟫

### 9. Perguntas não respondíveis
Fora do corpus (FGTS, auxílio emergencial, imposto de renda), fora do domínio (CNH), futuro (reajuste de 2027),
dado operacional (horário de agência, salário de dirigente) e dado pessoal (CPF — mascarado antes da busca).
Duas barreiras: (1) **limiar de similaridade** calibrado no gabarito (abstém sem chamar o LLM): $limiar;
(2) **o próprio LLM** devolve `encontrou=false` quando os trechos não sustentam a resposta.
Abstenção correta: **$abstencao** · taxa de alucinação em perguntas sem resposta: **$alucinacao**.

![limiar](img/limiar.png)

### 10. Análise de erros
Cada falha recebe uma causa-raiz: recuperação (trecho certo não veio no top-k), geração (trecho veio, o modelo
errou ou recusou), alucinação (respondeu sem evidência) e citação (fonte errada).

$tabela_causas

![causas](img/causas.png)

### 11. Interface
Gradio local (`python app/gradio_app.py` ou `docker compose up -d app`, http://localhost:7860), em duas camadas:
- **Perguntar**, para o usuário final: um chat só, sem parâmetros técnicos. O agente usa o modelo padrão, e a busca nos
  normativos é uma das ferramentas dele, então o mesmo chat cobre a pergunta simples e a conversa com contexto. Um
  quadro "Detalhes" recolhido mostra as fontes citadas, as ferramentas usadas (com os termos da busca), os trechos
  consultados (revogados marcados) e o tempo. As conversas ficam salvas.
- **Avançado (equipe)**: Consulta RAG com parâmetros (k, temperatura, modo de busca, limiar, formato de saída, ranks
  de cada busca), Agente com escolha de modelo e trace, Ontologia (grafo, histórico de um artigo, SPARQL), Avaliação
  (gráficos), Ingestão de normas e Sobre/Riscos.

A separação segue o público: quem consulta precisa da resposta e da fonte; quem mantém e avalia o sistema precisa dos
parâmetros e das métricas. ⟪inserir captura de tela⟫

### 12. Riscos e limitações
| Risco | Mitigação no protótipo | Pendente |
|---|---|---|
| Resposta com redação revogada | remoção do texto riscado; aviso de vigência; histórico na ontologia | atualização automática do corpus (DOU/INLABS) |
| Alucinação | grounded prompt, JSON, citação pelo sistema, limiar de abstenção | avaliação com gabarito maior e revisão jurídica |
| Corpus incompleto | manifesto e fontes declaradas; abstenção | portarias DIRBEN, ofícios-circulares, pareceres |
| Dados pessoais (LGPD) | mascaramento de CPF/NIT/NB/e-mail; execução local; `SIGILO=sigiloso` | política de logs e retenção |
| Uso como decisão | aviso "não é parecer"; público interno | governança de IA no órgão |
| Modelo pequeno erra síntese | escolha por benchmark; k e num_ctx calibrados | reranker; modelo maior com GPU |

---

## PARTE TÉCNICA

### 1. Métricas de recuperação (avaliadas sem o LLM)
$tabela_rec

![recuperação](img/recuperacao.png)

Leitura (gabarito de 33 perguntas respondíveis, bge-m3):
- O BM25 sozinho quase nunca põe o artigo certo em 1º (hit@1 0,06; hit@5 0,39). Os mesmos termos ("benefício",
  "segurado", "carência") se repetem em centenas de artigos da lei, do decreto e da IN 128.
- A busca densa resolve mais (hit@1 0,30; hit@5 0,64), porque compara sentido e não palavras.
- A fusão RRF soma os dois e leva o hit@5 a 0,76: quando um erra, o outro costuma acertar.
- A ontologia é o maior ganho no 1º lugar: hit@1 de 0,39 para 0,55 (cinco perguntas a mais). Ela traz os sinônimos
  SKOS (BPC/LOAS/amparo assistencial; auxílio-doença → auxílio por incapacidade temporária), os apelidos de normas e
  a hierarquia normativa, que põe a lei antes do ato infralegal que a repete.
- A troca do embedding (e5-small → bge-m3) acrescentou 0,13 no hit@1 e 0,12 no hit@5 da configuração completa
  (`docs/MODELOS.md`).
- O chunking por artigo vence a janela fixa de 1.000 caracteres com a mesma busca e o mesmo embedding: hit@1 0,55
  contra 0,36, hit@5 0,79 contra 0,67, MRR 0,65 contra 0,50. Na janela só 2,9 % dos trechos têm o número do artigo
  (95,5 % no chunking por artigo), então a citação perde a referência; e o corte no meio do dispositivo separa o
  caput dos parágrafos e incisos que o completam.

### 2. Exemplos de respostas corretas
$exemplos_corretos

### 3. Exemplos de falhas
$exemplos_falhas

### 4. Comportamento em perguntas sem resposta
$exemplos_sem_resposta

![matriz](img/$img_matriz)

### 5. Limitações do protótipo
- Gabarito pequeno ($n_perguntas perguntas), elaborado pelo grupo; métricas têm intervalo de confiança largo.
- Relevância medida por norma + artigo: uma resposta correta apoiada em outro artigo conta como erro de recuperação.
- Ontologia extrai relações só de notas literais do Planalto e de menções com número e ano; não captura revogações
  tácitas nem alterações por normas fora do corpus.
- CPU: latência mediana $mediana s com `$llm`; contexto limitado a 8k tokens.
- IN 128 e atos do DOU podem exigir download manual (bloqueio de robôs).

### 6. Recomendações para a próxima versão
1. Coleta automática do DOU via INLABS (XML) e atualização incremental por hash.
2. Reranker (cross-encoder multilíngue) quando hit@1 < 0,6; granularidade por parágrafo/inciso.
3. Ampliar o gabarito com revisão de servidores (≥ 100 perguntas) e medir concordância entre revisores.
4. Integração institucional (SEI) só com metadados e documentos públicos assinados — ver `docs/SEI_VIABILIDADE.md`.
5. Modelo maior com GPU (MoE 20B) e comparação de custo × qualidade; observabilidade (logs de consulta anonimizados).

### Pipeline de NLP (diretriz da disciplina)
Zipf: inclinação **$zipf** (≈ −1 confirma a cauda longa e justifica BM25/TF-IDF). Tópicos NMF × taxonomia de
benefícios: NMI **$nmi**, ARI **$ari**. ![zipf](img/zipf.png) ![tópicos](img/topicos_taxonomia.png)

### Modelos comparados
$tabela_modelos

Escolha: **$modelo_escolhido**. Nove modelos foram medidos com o mesmo índice, prompt e gabarito.
- Todos abstiveram-se corretamente nas 8 perguntas sem resposta (0 % de alucinação) e produziram JSON válido em
  100 % dos casos. Esses critérios ficaram garantidos pela arquitetura: limiar calibrado, JSON Schema e citação
  montada pelo sistema.
- A diferença está no acerto e na citação. `gemma4:12b`, `qwen3.5:9b` e Qwen3.8-27B empatam em 63 % de acerto, com
  citação de 70-74 %; a diferença entre eles é de uma pergunta.
- O desempate veio do agente: o `gemma4:12b` passou nos 10 cenários de várias mensagens (23/23 verificações),
  contra 7/10 do `qwen3.5:9b`. O `gpt-oss:20b` também fez 10/10, mas acerta menos no RAG (59 %) e é mais lento no
  agente (40 s contra 28 s). Usar um só modelo para o RAG e o agente também evita trocar modelos na memória.
- Latência mediana de 15 s por resposta na GPU integrada; o Qwen3.8-27B (47 s) não compensa.
- Uma segunda rodada, no gabarito ampliado (71 perguntas, 62 respondíveis) e com nota ponderada (acerto pesa 70 %,
  velocidade 30 %), confirmou o `gemma4:12b` como padrão (maior acurácia entre os rápidos: 55 %, agente 10/10) e
  trocou a reserva pelo `qwen3.5:9b-mtp-q8_0` (58 % no RAG, 11 s). O `qwen3.5:4b` (6,5 s, agente 9/10) fica como
  opção leve. Os demais foram removidos por serem mais lentos sem acertar mais (D-48, docs/MODELOS.md).
- O raciocínio ligado foi descartado: o `qwen3.5:9b` caiu para 20 % de acerto em 151 s, porque o raciocínio consome
  o limite de tokens antes da resposta.
- Nenhum modelo atingiu a meta (acerto ≥ 80 %, citação ≥ 85 %). Dos 15 erros do escolhido, 7 vêm da recuperação
  (o artigo esperado não chegou ao contexto) e 8 da geração (sobretudo recusas com o trecho certo em mãos).

O Phi-3 do template foi mantido como referência de comparação: 46 % de acerto e 56 % de citação. Ele piorou com o
embedding novo (era 56 %; citação 70 % → 56 %), enquanto os modelos maiores melhoraram: com outros trechos no
contexto, a qualidade da síntese passou a pesar mais (hipótese; ver os exemplos de falha da seção técnica 3).
