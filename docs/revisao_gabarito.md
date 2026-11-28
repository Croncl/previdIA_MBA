# Revisão do gabarito — fontes alternativas aceitas

Para cada pergunta, os trechos que a busca traz no corpus completo e que **contêm as palavras-chave da resposta** mas **não** são aceitos hoje (o gabarito só aceita o artigo da lei). Marquei `[x]` o que, lendo o trecho, responde à pergunta. **Marque ou desmarque** e rode:

```bash
python scripts/aplicar_revisao_gabarito.py docs/revisao_gabarito.md
```

O script grava os marcados no campo `aceitos` de cada pergunta em `data/gabarito/perguntas.jsonl` e muda `origem` de `rascunho_revisar` para `revisado` nas perguntas com `- [x] revisada` marcado.

**Efeito medido (busca híbrida + ontologia, corpus completo, após D-31/D-32):** gabarito atual hit@5 0,67 /
MRR 0,52; com as sugestões marcadas hit@5 0,85 / MRR 0,70 (sem o Decreto 10.410: 0,88 / 0,69). **Viés a declarar no
relatório:** os candidatos vêm do top-10 da própria busca; outra fonte que também responda mas não tenha sido
recuperada continua contando como erro. Cada aceite foi conferido lendo o trecho.

**Diagnóstico das perguntas fora do top-5** (por que falham): artigo longo dividido em partes — q11 (art. 60, 5
partes) e q26 (LOAS art. 20, 6 partes): corrigido pelo limite de 1 parte por artigo no top-k (D-32) e pelo
trecho-sumário (D-31); concorrência com IN 128/Livros/Decreto que dizem o mesmo com mais detalhe — q02, q03, q05, q06,
q10, q16, q17, q18, q19, q21: corrigido pelos `aceitos` abaixo; palavra-chave errada — q22. **q12 está certa** (1º
lugar; o art. 71 cabe num trecho só).

## Decisões gerais

- [ ] Tirar o **Decreto 10.410/2020** do índice (só reescreve artigos do Decreto 3.048, que já vem consolidado do Planalto; seus trechos duplicam o 3.048 e ocupam vagas no top-k — na q11 ocupava 3 das 5 primeiras posições com o mesmo art. 71). **Recomendado**: com as sugestões, hit@5 0,85 → 0,88. Se marcar, eu removo pela ingestão incremental.
- [x] **q22**: trocar a palavra-chave `100%` (que não aparece no art. 20 da EC 103) por `período adicional|periodo adicional`.
- [x] **q33**: a pergunta cita a IN 128 explicitamente, então trechos dos Livros (Portarias 99x) não contam, mesmo falando de DER.

## q01 — Quantas contribuições mensais de carência são exigidas para a aposentadoria por idade?

Hoje aceita: `LEI-8213-1991` art. 25 · posição na busca (índice atual): 2

**Resposta esperada** (LEI-8213-1991 art. 25):
> Art. 25. A concessão das prestações pecuniárias do Regime Geral de Previdência Social depende dos seguintes períodos de carência, ressalvado o disposto no art. 26: I - auxílio-doença e aposentadoria por invalidez: 12 (doze) contribuições mensais; II - aposentadoria por idade, aposentadoria por tempo de serviço e aposentadoria especial: 180 contribuições mensais. III - salário-maternidade para as seguradas de que trat…
Conferência: palavras-chave ['180|cento e oitenta'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 29 — lista as carências: 180 contribuições para as aposentadorias  
  > Art. 29. A concessão das prestações pecuniárias do Regime Geral de Previdência Social, ressalvado o disposto no art. 30, depende dos seguintes períodos de carência: I - doze contribuições mensais, nos casos de auxílio por incapacidade tempo…
- [ ] `DEC-3048-1999` art. 188-H — não responde a esta pergunta (assunto vizinho)  
  > Art. 188-H. Ressalvado o direito de opção pelas aposentadorias de que tratam os art. 51, art. 188-I, art. 188-J, art. 188-K e art. 188-L, a aposentadoria por idade será devida, a qualquer tempo, ao segurado filiado ao RGPS até 13 de novembr…
- [ ] `DEC-3048-1999` art. 188-J — não responde a esta pergunta (assunto vizinho)  
  > Art. 188-J. Ressalvado o direito de opção pelas aposentadorias de que tratam os art. 51, art. 188-H, art. 188-I, art. 188-K e art. 188-L, observado o disposto no art. 199-A, a aposentadoria por tempo de contribuição será devida, a qualquer …
- [ ] `DEC-10410-2020` art. 121 — duplicata: o Decreto 10.410 só reescreve artigos do Decreto 3.048 (já consolidado)  
  > Art. 121. Reconhecimento do tempo de contribuição é o direito de o segurado ter reconhecido, em qualquer época, o tempo de exercício de atividade anteriormente abrangida pela previdência social, observado o disposto no art. 122.” (NR) “ Art…
- [x] `PORT-991-2022` art. 115 — 180 contribuições para aposentadorias programáveis  
  > Art. 115. Para o segurado inscrito a partir de 25 de julho de 1991, data de vigência da Lei nº 8.213, de 1991, serão exigidas 180 (cento e oitenta) contribuições mensais para a concessão das aposentadorias programáveis.…

- [ ] `DEC-3048-1999` art. 188-N — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 188-N. Ressalvado o direito de opção pelas aposentadorias de que tratam os art. 51, art. 54, art. 188-H ao 188-M e art. 188-O, observado o disposto no art. 199-A, a aposentadoria por tempo de contribuição será devida, a qualquer tempo,…
- [x] revisada

## q02 — Qual a carência do auxílio-doença?

Hoje aceita: `LEI-8213-1991` art. 25 · posição na busca (índice atual): fora do top-10

**Resposta esperada** (LEI-8213-1991 art. 25):
> Art. 25. A concessão das prestações pecuniárias do Regime Geral de Previdência Social depende dos seguintes períodos de carência, ressalvado o disposto no art. 26: I - auxílio-doença e aposentadoria por invalidez: 12 (doze) contribuições mensais; II - aposentadoria por idade, aposentadoria por tempo de serviço e aposentadoria especial: 180 contribuições mensais. III - salário-maternidade para as seguradas de que trat…
Conferência: palavras-chave ['12|doze'] no artigo esperado: ✓

- [x] `IN-128-2022` art. 196 — carência mínima de 12 contribuições  
  > Art. 196. Para fins do direito aos benefícios de auxílio por incapacidade temporária e aposentadoria por incapacidade permanente, deverá ser observado o que segue: I - como regra, exige-se carência mínima de 12 (doze) contribuições mensais;…
- [x] `PORT-991-2022` art. 104 — carência de 12 contribuições para benefício por incapacidade  
  > Art. 104. Para fins de recebimento de benefício por incapacidade, em regra geral, a carência necessária é de 12 (doze) contribuições mensais. § 1º Se houver perda da qualidade de segurado, serão exigidas 6 (seis) contribuições mensais após …

- [ ] `DEC-10410-2020` art. 71 — duplicata: o Decreto 10.410 só reescreve artigos do Decreto 3.048 (já consolidado) _(novo após a reindexação)_  
  > Art. 71. O auxílio por incapacidade temporária será devido ao segurado que, uma vez cumprido, quando for o caso, o período de carência exigido, ficar incapacitado para o seu trabalho ou para a sua atividade habitual por mais de quinze dias …
- [x] `DEC-3048-1999` art. 29 — rol de carências: doze contribuições para o auxílio por incapacidade temporária _(novo após a reindexação)_  
  > Art. 29. A concessão das prestações pecuniárias do Regime Geral de Previdência Social, ressalvado o disposto no art. 30, depende dos seguintes períodos de carência: I - doze contribuições mensais, nos casos de auxílio por incapacidade tempo…
- [x] revisada

## q03 — Quais benefícios independem de carência?

Hoje aceita: `LEI-8213-1991` art. 26 · posição na busca (índice atual): 9

**Resposta esperada** (LEI-8213-1991 art. 26):
> Art. 26. Independe de carência a concessão das seguintes prestações: I - pensão por morte, salário-família e auxílio-acidente; II - auxílio-doença e aposentadoria por invalidez nos casos de acidente de qualquer natureza ou causa e de doença profissional ou do trabalho, bem como nos casos de segurado que, após filiar-se ao RGPS, for acometido de alguma das doenças e afecções especificadas em lista elaborada pelos Mini…
Conferência: palavras-chave ['pensão por morte|pensao por morte', 'salário-família|salario-familia'] no artigo esperado: ✓

_Nenhum trecho alternativo com as palavras-chave no top-10._

- [x] revisada

## q04 — O que é o período de carência?

Hoje aceita: `LEI-8213-1991` art. 24 · posição na busca (índice atual): 1

**Resposta esperada** (LEI-8213-1991 art. 24):
> Art. 24. Período de carência é o número mínimo de contribuições mensais indispensáveis para que o beneficiário faça jus ao benefício, consideradas a partir do transcurso do primeiro dia dos meses de suas competências.…
Conferência: palavras-chave ['número mínimo de contribuições|numero minimo de contribuicoes'] no artigo esperado: ✓

- [x] `PORT-991-2022` art. 74 — mesma definição de carência  
  > Art. 74. Período de carência é o tempo correspondente ao número mínimo de contribuições mensais indispensáveis à concessão dos benefícios previdenciários. Parágrafo único. Para o segurado especial, considera-se como carência o tempo mínimo …
- [x] `IN-128-2022` art. 189 — mesma definição de carência  
  > Art. 189. Período de carência é o tempo correspondente ao número mínimo de contribuições indispensáveis para que o requerente faça jus ao benefício, consideradas as competências cuja contribuição seja igual ou superior à contribuição mínima…

- [x] revisada

## q05 — Por quanto tempo o segurado mantém a qualidade de segurado depois que para de contribuir?

Hoje aceita: `LEI-8213-1991` art. 15 · posição na busca (índice atual): fora do top-10

**Resposta esperada** (LEI-8213-1991 art. 15):
> Art. 15. Mantém a qualidade de segurado, independentemente de contribuições: I - sem limite de prazo, quem está em gozo de benefício, exceto do auxílio-acidente; Vigência encerrada II - até 12 (doze) meses após a cessação das contribuições, o segurado que deixar de exercer atividade remunerada abrangida pela Previdência Social ou estiver suspenso ou licenciado sem remuneração; III - até 12 (doze) meses após cessar a …
Conferência: palavras-chave ['12|doze'] no artigo esperado: ✓

- [x] `IN-128-2022` art. 184 — lista os prazos do período de graça  
  > Art. 184. Período de manutenção da qualidade de segurado, ou período de graça, é aquele em que o segurado mantém sua condição, independentemente de contribuição, correspondendo ao seguinte lapso temporal: (...) § 7º O segurado obrigatório q…
- [ ] `PORT-991-2022` art. 50 — não responde a esta pergunta (assunto vizinho)  
  > Art. 50. O segurado facultativo mantém a qualidade de segurado até 6 (seis) meses após a cessação das contribuições. Parágrafo único. O segurado obrigatório que, durante o gozo de período de graça de 12 (doze), 24 (vinte e quatro) ou 36 (tr…
- [x] `PORT-991-2022` art. 42 — define o período de graça  
  > Art. 42. Período de manutenção da qualidade de segurado, ou período de graça, é o lapso temporal em que o segurado mantém os seus direitos perante o RGPS independentemente de contribuição. § 1º O período de manutenção da qualidade de segura…
- [ ] `PORT-991-2022` art. 47 — não responde a esta pergunta (assunto vizinho)  
  > Art. 47. O segurado recluso mantém a qualidade de segurado por até 12 (doze) meses após o livramento. Parágrafo único: O segurado recluso mantém essa qualidade durante todo o período de sua reclusão, ainda que não seja instituidor do benefí…

- [x] `PORT-991-2022` art. 45 — qualidade mantida por até 12 meses após a cessação das contribuições _(novo após a reindexação)_  
  > Art. 45. O segurado mantém essa qualidade por até 12 (doze) meses após: I - cessação do benefício por incapacidade; II - cessação do salário-maternidade; ou III - cessação das contribuições. § 1º O disposto no inciso II não se aplica aos be…
- [ ] `PORT-991-2022` art. 48 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 48. No caso de fuga do segurado recluso, será descontado do prazo de manutenção da qualidade de segurado a que tinha direito antes da reclusão, o período já usufruído anteriormente à prisão, e todo o período que durar a fuga. § 1º Have…
- [x] revisada

## q06 — Quem são os dependentes do segurado no RGPS?

Hoje aceita: `LEI-8213-1991` art. 16 · posição na busca (índice atual): 8

**Resposta esperada** (LEI-8213-1991 art. 16):
> Art. 16. São beneficiários do Regime Geral de Previdência Social, na condição de dependentes do segurado: I - o cônjuge, a companheira, o companheiro e o filho não emancipado, de qualquer condição, menor de 21 (vinte e um) anos ou inválido ou que tenha deficiência intelectual ou mental ou deficiência grave; II - os pais; III - o irmão não emancipado, de qualquer condição, menor de 21 (vinte e um) anos ou inválido ou …
Conferência: palavras-chave ['cônjuge|conjuge', 'filho', 'pais'] no artigo esperado: ✓

- [x] `PORT-991-2022` art. 1 — mesmo rol de dependentes  
  > Art. 1º São beneficiários do RGPS na condição de dependentes do segurado: I - o cônjuge, a companheira, o companheiro, independente do sexo, e o filho não emancipado, de qualquer condição, menor de 21 (vinte e um) anos ou inválido ou que te…
- [ ] `PORT-992-2022` art. 290 — não responde a esta pergunta (assunto vizinho)  
  > Art. 290. São considerados dependentes para dedução: I - o cônjuge; II - o companheiro ou companheira; III - a filha, o filho, a enteada ou enteado, até 21 (vinte e um) anos, ou de qualquer idade quando incapacitado física ou mentalmente pa…
- [x] `IN-128-2022` art. 178 — mesmo rol de dependentes  
  > Art. 178. São beneficiários do RGPS na condição de dependentes do segurado: I - o cônjuge, a companheira, o companheiro e o filho não emancipado, de qualquer condição, menor de 21 (vinte e um) anos ou inválido ou que tenha deficiência intel…

- [x] `DEC-3048-1999` art. 16 — mesmo rol de dependentes (regulamento) _(novo após a reindexação)_  
  > Art. 16. São beneficiários do Regime Geral de Previdência Social, na condição de dependentes do segurado: I - o cônjuge, a companheira, o companheiro e o filho não emancipado, de qualquer condição, menor de vinte e um anos de (...) II - os …
- [x] revisada

## q07 — Quais são as prestações do Regime Geral de Previdência Social?

Hoje aceita: `LEI-8213-1991` art. 18 · posição na busca (índice atual): 1

**Resposta esperada** (LEI-8213-1991 art. 18):
> Art. 18. O Regime Geral de Previdência Social compreende as seguintes prestações, devidas inclusive em razão de eventos decorrentes de acidente do trabalho, expressas em benefícios e serviços: I - quanto ao segurado: a) aposentadoria por invalidez; b) aposentadoria por idade; c) aposentadoria por tempo de contribuição; d) aposentadoria especial; e) auxílio-doença; f) salário-família; g) salário-maternidade; h) auxíli…
Conferência: palavras-chave ['aposentadoria', 'pensão|pensao', 'auxílio|auxilio'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 25 — mesmo rol de prestações (regulamento)  
  > Art. 25. O Regime Geral de Previdência Social compreende as seguintes prestações, expressas em benefícios e serviços: I - quanto ao segurado: a) aposentadoria por incapacidade permanente; . b) aposentadoria programada; . c) aposentadoria po…

- [x] revisada

## q08 — Quem é segurado obrigatório da Previdência Social?

Hoje aceita: `LEI-8213-1991` art. 11 · posição na busca (índice atual): 6

**Resposta esperada** (LEI-8213-1991 art. 11):
> Art. 11. São segurados obrigatórios da Previdência Social as seguintes pessoas físicas: I - como empregado: a) aquele que presta serviço de natureza urbana ou rural à empresa, em caráter não eventual, sob sua subordinação e mediante remuneração, inclusive como diretor empregado; b) aquele que, contratado por empresa de trabalho temporário, definida em legislação específica, presta serviço para atender a necessidade t…
Conferência: palavras-chave ['empregado', 'contribuinte individual', 'segurado especial'] no artigo esperado: ✓

Resposta confirmada (as cinco espécies: empregado, empregado doméstico, contribuinte individual, trabalhador avulso,
segurado especial; filiação automática pelo exercício da atividade). O art. 11 tem 14,6 mil caracteres e cada parte
indexada traz uma espécie só; desde a D-31 há um trecho-sumário do artigo com as cinco. Fontes que trazem a mesma
lista (acrescentadas à mão; não estavam no top-10):

- [x] `IN-128-2022` art. 3 — "São segurados obrigatórios os filiados ao RGPS nas categorias de empregado, empregado doméstico, trabalhador avulso, contribuinte individual e segurado especial" + § 1º filiação automática
- [x] `LEI-8212-1991` art. 12 — mesma lista na lei de custeio
- [x] `DEC-3048-1999` art. 9 — mesma lista no regulamento

- [x] revisada

## q09 — Quem pode se filiar como segurado facultativo?

Hoje aceita: `LEI-8213-1991` art. 13 · posição na busca (índice atual): 3

**Resposta esperada** (LEI-8213-1991 art. 13):
> Art. 13. É segurado facultativo o maior de 14 (quatorze) anos que se filiar ao Regime Geral de Previdência Social, mediante contribuição, desde que não incluído nas disposições do art. 11.…
Conferência: palavras-chave ['14|quatorze|catorze'] no artigo esperado: ✓

- [x] `LEI-8212-1991` art. 14 — facultativo: maior de 14 anos  
  > Art. 14. É segurado facultativo o maior de 14 (quatorze) anos de idade que se filiar ao Regime Geral de Previdência Social, mediante contribuição, na forma do art. 21, desde que não incluído nas disposições do art. 12. Da Empresa e do Empre…
- [ ] `PORT-990-2022` art. 2 — não responde a esta pergunta (assunto vizinho)  
  > Art. 2º Considera-se inscrição, para os efeitos da Previdência Social, o ato pelo qual a pessoa física é cadastrada no RGPS, mediante comprovação dos dados pessoais, da seguinte forma, observada a Seção III do Capítulo I da Instrução Normat…

- [x] revisada

## q10 — Quando é devida a aposentadoria por invalidez (incapacidade permanente)?

Hoje aceita: `LEI-8213-1991` art. 42 · posição na busca (índice atual): 5

**Resposta esperada** (LEI-8213-1991 art. 42):
> Art. 42. A aposentadoria por invalidez, uma vez cumprida, quando for o caso, a carência exigida, será devida ao segurado que, estando ou não em gozo de auxílio-doença, for considerado incapaz e insusceptível de reabilitação para o exercício de atividade que lhe garanta a subsistência, e ser-lhe-á paga enquanto permanecer nesta condição. § 1º A concessão de aposentadoria por invalidez dependerá da verificação da condi…
Conferência: palavras-chave ['incapaz|insuscetível|insuscetivel'] no artigo esperado: ✓

- [ ] `DEC-10410-2020` art. 43 — duplicata: o Decreto 10.410 só reescreve artigos do Decreto 3.048 (já consolidado)  
  > Art. 43. A aposentadoria por incapacidade permanente, uma vez cumprido o período de carência exigido, quando for o caso, será devida ao segurado que, em gozo ou não de auxílio por incapacidade temporária, for considerado incapaz para o trab…
- [x] `DEC-3048-1999` art. 43 — mesma regra no regulamento  
  > Art. 43. A aposentadoria por incapacidade permanente, uma vez cumprido o período de carência exigido, quando for o caso, será devida ao segurado que, em gozo ou não de auxílio por incapacidade temporária, for considerado incapaz para o trab…

- [ ] revisada

## q11 — A partir de quando o empregado recebe o auxílio por incapacidade temporária?

Hoje aceita: `LEI-8213-1991` art. 60 · posição na busca (índice atual): 5

**Resposta esperada** (LEI-8213-1991 art. 60):
> Art. 60. O auxílio-doença será devido ao segurado empregado a contar do décimo sexto dia do afastamento da atividade, e, no caso dos demais segurados, a contar da data do início da incapacidade e enquanto ele permanecer incapaz. § 1º Quando requerido por segurado afastado da atividade por mais de 30 (trinta) dias, o auxílio-doença será devido a contar da data da entrada do requerimento. § 3 o Durante os primeiros qui…
Conferência: palavras-chave ['16|décimo sexto|decimo sexto'] no artigo esperado: ✓

- [ ] `PORT-991-2022` art. 362 — não responde a esta pergunta (assunto vizinho)  
  > Art. 362. Se o segurado empregado, por motivo de doença, afastar-se do trabalho durante 15 (quinze) dias, retornando à atividade no 16º (décimo sexto) dia, e se dela voltar a se afastar dentro de 60 (sessenta) dias desse retorno, em decorrê…
- [x] `DEC-3048-1999` art. 72 — devido a contar do 16º dia do afastamento  
  > Art. 72. O auxílio por incapacidade temporária consiste em renda mensal correspondente a noventa e um por cento do salário de benefício definido na forma prevista no art. 32 e será devido: (Redação dada pelo Decreto nº 10.410, de 2020) I - …

- [ ] revisada

## q12 — Qual a duração do salário-maternidade?

Hoje aceita: `LEI-8213-1991` art. 71 · posição na busca (índice atual): 1

**Resposta esperada** (LEI-8213-1991 art. 71):
> Art. 71. O salário-maternidade é devido à segurada da Previdência Social, durante 120 (cento e vinte) dias, com início no período entre 28 (vinte e oito) dias antes do parto e a data de ocorrência deste, observadas as situações e condições previstas na legislação no que concerne à proteção à maternidade. § 2º O salário-maternidade de que trata o caput deste artigo será prorrogado por 60 (sessenta) dias em razão de na…
Conferência: palavras-chave ['120|cento e vinte'] no artigo esperado: ✓

- [ ] `LEI-9876-1999` art. 2 — não responde a esta pergunta (assunto vizinho)  
  > ........................................" "§ 3 o Durante os primeiros quinze dias consecutivos ao do afastamento da atividade por motivo de doença, incumbirá à empresa pagar ao segurado empregado o seu salário integral." (NR) ".............…

- [ ] revisada

## q13 — A partir de quando é devida a pensão por morte?

Hoje aceita: `LEI-8213-1991` art. 74 · posição na busca (índice atual): 1

**Resposta esperada** (LEI-8213-1991 art. 74):
> Art. 74. A pensão por morte será devida ao conjunto dos dependentes do segurado que falecer, aposentado ou não, a contar da data: I - do óbito, quando requerida em até 180 (cento e oitenta) dias após o óbito, para os filhos menores de 16 (dezesseis) anos, ou em até 90 (noventa) dias após o óbito, para os demais dependentes; II - do requerimento, quando requerida após o prazo previsto no inciso anterior; III - da deci…
Conferência: palavras-chave ['óbito|obito'] no artigo esperado: ✓

- [ ] `LEI-8213-1991` art. 76 — não responde a esta pergunta (assunto vizinho)  
  > Art. 76. A concessão da pensão por morte não será protelada pela falta de habilitação de outro possível dependente, e qualquer inscrição ou habilitação posterior que importe em exclusão ou inclusão de dependente só produzirá efeito a contar…
- [ ] `DEC-3048-1999` art. 108 — não responde a esta pergunta (assunto vizinho)  
  > Art. 108. A pensão por morte somente será devida ao filho e ao irmão cuja invalidez tenha ocorrido antes da emancipação ou de completar a idade de vinte e um anos, desde que reconhecida ou comprovada, pela perícia médica do INSS, a continui…
- [x] `DEC-3048-1999` art. 105 — devida a contar do óbito / do requerimento (prazos)  
  > Art. 105. A pensão por morte será devida ao conjunto dos dependentes do segurado que falecer, aposentado ou não, a contar da data: I - do óbito, quando requerida em até cento e oitenta dias após o óbito, para os filhos menores de dezesseis …
- [ ] `DEC-3048-1999` art. 111 — não responde a esta pergunta (assunto vizinho)  
  > Art. 111. O cônjuge divorciado ou separado judicialmente ou de fato, que recebia pensão de alimentos, receberá a pensão em igualdade de condições com os demais dependentes referidos no inciso I do art. 16. Parágrafo único. Na hipótese de o …
- [ ] `LEI-13846-2019` art. 22 — não responde a esta pergunta (assunto vizinho)  
  > Art. 22. A Lei nº 8.112, de 11 de dezembro de 1990, passa a vigorar com as seguintes alterações: “ Art. 215. Por morte do servidor, os seus dependentes, nas hipóteses legais, fazem jus à pensão por morte, observados os limites estabelecidos…
- [ ] `IN-128-2022` art. 365 — não responde a esta pergunta (assunto vizinho)  
  > Art. 365. A pensão por morte será devida ao conjunto dos dependentes do segurado do RGPS que falecer, aposentado ou não, atendidos os critérios discriminados nesta Seção. § 1º A legislação aplicada à concessão do benefício de pensão por mor…

- [ ] `IN-128-2022` art. 378 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 378. São causas de extinção da cota e/ou da pensão por morte: (...) § 2º A pensão por morte concedida para filho adotado em razão da morte dos pais biológicos, e mantida mesmo após a alteração do RPS, deverá ser cessada a partir de 23 …
- [ ] revisada

## q14 — Qual o valor do auxílio-acidente?

Hoje aceita: `LEI-8213-1991` art. 86 · posição na busca (índice atual): 2

**Resposta esperada** (LEI-8213-1991 art. 86):
> Art. 86. O auxílio-acidente será concedido, como indenização, ao segurado quando, após consolidação das lesões decorrentes de acidente de qualquer natureza, resultarem seqüelas que impliquem redução da capacidade para o trabalho que habitualmente exercia. § Vigência encerrada § 1º O auxílio-acidente mensal corresponderá a cinqüenta por cento do salário-de-benefício e será devido, observado o disposto no § 5º, até a v…
Conferência: palavras-chave ['50%|cinquenta por cento'] no artigo esperado: ✓

- [ ] `PORT-991-2022` art. 213 — não responde a esta pergunta (assunto vizinho)  
  > Art. 213. O valor da RMI do auxílio-acidente com início a partir de 29 de abril de 1995, data da publicação da Lei nº 9.032, será calculado, observando-se a DIB do auxílio-doença que o precedeu, conforme a seguir: I - se a DIB do auxílio-do…

- [ ] `IN-128-2022` art. 233 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 233. A RMI do benefício será calculada aplicando-se sobre o salário de benefício os seguintes percentuais: (...) III - a partir de 14 de novembro de 2019: 100% (cem por cento) do salário de benefício quando decorrer de acidente do trab…
- [ ] `PORT-991-2022` art. 235-A — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 235-A. No período de 12 de novembro de 2019 a 19 de abril de 2020 e no dia 18 de agosto de 2020, vigência da Medida Provisória nº 905, de 2019, a RMI do auxílio-acidente decorrente de qualquer natureza e do auxílio-acidente decorrente …
- [ ] revisada

## q15 — Qual o prazo de decadência para revisar o ato de concessão de benefício?

Hoje aceita: `LEI-8213-1991` art. 103 · posição na busca (índice atual): 2

**Resposta esperada** (LEI-8213-1991 art. 103):
> Art. 103. O prazo de decadência do direito ou da ação do segurado ou beneficiário para a revisão do ato de concessão, indeferimento, cancelamento ou cessação de benefício e do ato de deferimento, indeferimento ou não concessão de revisão de benefício é de 10 (dez) anos, contado: I - do dia primeiro do mês subsequente ao do recebimento da primeira prestação ou da data em que a prestação deveria ter sido paga com o val…
Conferência: palavras-chave ['10|dez anos'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 347 — decadência de dez anos  
  > Art. 347. É de dez anos o prazo de decadência de todo e qualquer direito ou ação do segurado ou beneficiário para a revisão dos atos de concessão, indeferimento, cancelamento ou cessação de benefício e dos atos de deferimento, indeferimento…
- [x] `IN-128-2022` art. 592 — decadência de 10 anos  
  > Art. 592. É de 10 (dez) anos o prazo de decadência de todo e qualquer direito ou ação do segurado ou beneficiário para a revisão do ato de concessão de benefício, a contar do dia primeiro do mês seguinte ao do recebimento da primeira presta…
- [ ] `DEC-10410-2020` art. 305 — duplicata: o Decreto 10.410 só reescreve artigos do Decreto 3.048 (já consolidado)  
  > Art. 305. Compete ao CRPS processar e julgar: (...) I - do acidente, quando dele resultar a morte ou a incapacidade temporária verificada em perícia médica a cargo da Perícia Médica Federal; ou II - em que for reconhecido pela Perícia Médic…
- [ ] `PORT-997-2022` art. 32 — não responde a esta pergunta (assunto vizinho)  
  > Art. 32. Nos procedimentos relativos à revisão de benefícios de auxílio-acidente e aposentadoria com indicativo de acumulação indevida, não haverá a incidência do prazo decadencial do art. 103 da Lei 8.213 de 1991. (...) §5º O prazo decaden…

- [ ] `PORT-998-2022` art. 37 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 37. Deverá ser solicitada revisão de ofício no benefício nas seguintes situações: I - quando forem verificadas concessões de benefícios com uso de certidões emitidas pelo RPPS em desacordo com a Lei nº 6.226, de 14 de julho de 1975, ou…
- [ ] revisada

## q16 — Quais benefícios não podem ser recebidos de forma acumulada?

Hoje aceita: `LEI-8213-1991` art. 124 · posição na busca (índice atual): 7

**Resposta esperada** (LEI-8213-1991 art. 124):
> Art. 124. Salvo no caso de direito adquirido, não é permitido o recebimento conjunto dos seguintes benefícios da Previdência Social: I - aposentadoria e auxílio-doença; II - mais de uma aposentadoria; III - aposentadoria e abono de permanência em serviço; IV - salário-maternidade e auxílio-doença; V - mais de um auxílio-acidente; VI - mais de uma pensão deixada por cônjuge ou companheiro, ressalvado o direito de opçã…
Conferência: palavras-chave ['aposentadoria'] no artigo esperado: ✓

- [ ] `PORT-994-2022` art. 11 — não responde a esta pergunta (assunto vizinho)  
  > Art. 11. O recebimento da pensão especial hanseníase não impede o recebimento de qualquer benefício previdenciário, podendo ser acumulada inclusive com a complementação paga nas aposentadorias concedidas e mantidas aos ferroviários admitido…
- [ ] `IN-128-2022` art. 649 — não responde a esta pergunta (assunto vizinho)  
  > Art. 649. O recebimento da pensão especial hanseníase não impede o recebimento de qualquer benefício previdenciário, podendo ser acumulada inclusive com a complementação paga nas aposentadorias concedidas e mantidas aos ferroviários admitid…
- [ ] `LEI-8742-1993` art. 26-C — não responde a esta pergunta (assunto vizinho)  
  > Art. 26-C. O pagamento do auxílio-inclusão não será acumulado com o pagamento de: I – benefício de prestação continuada de que trata o art. 20 desta Lei; II – prestações a título de aposentadoria, de pensões ou de benefícios por incapacidad…

- [x] `DEC-3048-1999` art. 167 — rol de benefícios que não podem ser recebidos em conjunto _(novo após a reindexação)_  
  > Art. 167. Exceto na hipótese de direito adquirido, não é permitido o recebimento conjunto dos seguintes benefícios do RGPS, inclusive quando decorrentes de acidente do trabalho: I - aposentadoria com auxílio por incapacidade temporária; II …
- [ ] revisada

## q17 — Como é feito o reajuste anual dos benefícios?

Hoje aceita: `LEI-8213-1991` art. 41-A · posição na busca (índice atual): fora do top-10

**Resposta esperada** (LEI-8213-1991 art. 41-A):
> Art. 41-A. O valor dos benefícios em manutenção será reajustado, anualmente, na mesma data do reajuste do salário mínimo, pro rata, de acordo com suas respectivas datas de início ou do último reajustamento, com base no Índice Nacional de Preços ao Consumidor - INPC, apurado pela Fundação Instituto Brasileiro de Geografia e Estatística - IBGE. § 1 o Nenhum benefício reajustado poderá exceder o limite máximo do salário…
Conferência: palavras-chave ['anualmente|anual'] no artigo esperado: ✓

- [x] `PORT-992-2022` art. 189 — reajuste anual  
  > Art. 189. O reajustamento do benefício ocorre anualmente com a finalidade de preservar, em caráter permanente, o valor real do benefício na data de sua concessão.…
- [x] `IN-128-2022` art. 243 — reajuste na data do salário mínimo pelo INPC  
  > Art. 243. Os valores dos benefícios em manutenção serão reajustados na mesma data de reajuste do salário mínimo, pro rata, de acordo com suas respectivas datas de início ou do seu último reajustamento, com base na variação anual do INPC, ap…
- [x] `PORT-991-2022` art. 236 — idem IN 128 art. 243  
  > Art. 236. Os valores dos benefícios em manutenção serão reajustados na mesma data de reajuste do salário mínimo, pro rata, de acordo com suas respectivas datas de início ou do seu último reajustamento, com base na variação anual do INPC, ap…
- [ ] `DEC-3048-1999` art. 120 — não responde a esta pergunta (assunto vizinho)  
  > Art. 120. Será devido abono anual ao segurado e ao dependente que, durante o ano, receberam auxílio por incapacidade temporária, auxílio-acidente, aposentadoria, salário-maternidade, pensão por morte ou auxílio-reclusão. . § 1º O abono anua…
- [ ] `PORT-991-2022` art. 538 — não responde a esta pergunta (assunto vizinho)  
  > Art. 538. O abono anual incidirá sobre a parcela de acréscimo de 25% (vinte e cinco por cento), pago ao segurado aposentado por invalidez que necessitar da assistência permanente de outra pessoa.…
- [ ] `PORT-991-2022` art. 539 — não responde a esta pergunta (assunto vizinho)  
  > Art. 539. O abono anual será calculado, no que couber, da mesma forma que a gratificação natalina dos trabalhadores e terá por base o valor da renda mensal do benefício do mês de dezembro de cada ano, e seu pagamento será efetuado em duas p…
- [ ] `LEI-8213-1991` art. 40 — não responde a esta pergunta (assunto vizinho)  
  > Art. 40. É devido abono anual ao segurado e ao dependente da Previdência Social que, durante o ano, recebeu auxílio-doença, auxílio-acidente ou aposentadoria, pensão por morte ou auxílio-reclusão. Parágrafo único. O abono anual será calcula…

- [x] `PORT-992-2022` art. 182 — reajuste anual na data do salário mínimo _(novo após a reindexação)_  
  > Art. 182. É assegurado o reajustamento dos benefícios para preservar-lhes, em caráter permanente, o valor real da data de sua concessão. § 1º Os valores dos benefícios em manutenção serão reajustados, anualmente, na mesma data do reajuste d…
- [ ] `PORT-992-2022` art. 171 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 171. O acréscimo de 25% (vinte e cinco por cento) compõe o cálculo do abono anual (décimo terceiro) e será recalculado quando o benefício que lhe deu origem for reajustado. Parágrafo único. No ano da implantação do acréscimo de 25%, es…
- [ ] revisada

## q18 — Quem tem direito ao auxílio-reclusão?

Hoje aceita: `LEI-8213-1991` art. 80 · posição na busca (índice atual): fora do top-10

**Resposta esperada** (LEI-8213-1991 art. 80):
> Art. 80. O auxílio-reclusão, cumprida a carência prevista no inciso IV do caput do art. 25 desta Lei, será devido, nas condições da pensão por morte, aos dependentes do segurado de baixa renda recolhido à prisão em regime fechado que não receber remuneração da empresa nem estiver em gozo de auxílio-doença, de pensão por morte, de salário-maternidade, de aposentadoria ou de abono de permanência em serviço. § 1º O requ…
Conferência: palavras-chave ['dependentes', 'baixa renda|regime fechado'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 116 — dependentes do segurado de baixa renda em regime fechado  
  > Art. 116. O auxílio-reclusão, cumprida a carência prevista no inciso IV do caput do art. 29, será devido, nas condições da pensão por morte, aos dependentes do segurado de baixa renda recolhido à prisão em regime fechado que não receber rem…
- [ ] `IN-128-2022` art. 391 — não responde a esta pergunta (assunto vizinho)  
  > Art. 391. O auxílio-reclusão será suspenso: I - se o dependente deixar de apresentar atestado trimestral, firmado pela autoridade competente, para prova de que o segurado permanece recolhido à prisão em regime fechado; II - se o segurado re…
- [ ] `PORT-992-2022` art. 104 — não responde a esta pergunta (assunto vizinho)  
  > Art. 104. Os pagamentos do auxílio-reclusão serão suspensos: I - quando não for apresentado o Atestado de Cárcere trimestral, emitido por autoridade competente; II - se o segurado recluso possuir vínculo empregatício de trabalho empregado, …
- [ ] `PORT-991-2022` art. 526 — não responde a esta pergunta (assunto vizinho)  
  > Art. 526. Para reclusão a partir de 18 de janeiro de 2019, data da publicação da Medida Provisória nº 871, convertida na Lei nº 13.846, de 2019, é vedada a concessão de auxílio-reclusão durante o recebimento pelo instituidor de salário-mate…
- [ ] `PORT-991-2022` art. 527 — não responde a esta pergunta (assunto vizinho)  
  > Art. 527. É vedada a concessão de auxílio-reclusão durante o recebimento pelo instituidor de qualquer aposentadoria. § 1º É permitida a concessão do auxílio-reclusão após a data da cessação da aposentadoria por incapacidade permanente receb…

- [ ] revisada

## q19 — Quando ocorre a perda da qualidade de segurado e quais as consequências?

Hoje aceita: `LEI-8213-1991` art. 102 · posição na busca (índice atual): fora do top-10

**Resposta esperada** (LEI-8213-1991 art. 102):
> Art. 102. A perda da qualidade de segurado importa em caducidade dos direitos inerentes a essa qualidade. § 1º A perda da qualidade de segurado não prejudica o direito à aposentadoria para cuja concessão tenham sido preenchidos todos os requisitos, segundo a legislação em vigor à época em que estes requisitos foram atendidos. § 2º Não será concedida pensão por morte aos dependentes do segurado que falecer após a perd…
Conferência: palavras-chave ['perda'] no artigo esperado: ✓

- [ ] `IN-128-2022` art. 184 — não responde a esta pergunta (assunto vizinho)  
  > Art. 184. Período de manutenção da qualidade de segurado, ou período de graça, é aquele em que o segurado mantém sua condição, independentemente de contribuição, correspondendo ao seguinte lapso temporal: (...) § 7º O segurado obrigatório q…
- [x] `IN-128-2022` art. 186 — consequência: caducidade dos direitos  
  > Art. 186. A perda da qualidade de segurado importa em caducidade dos direitos inerentes a essa qualidade. § 1º A perda da qualidade de segurado não prejudica o direito à aposentadoria para cuja concessão tenham sido preenchidos todos os dem…
- [ ] `PORT-991-2022` art. 43 — não responde a esta pergunta (assunto vizinho)  
  > Art. 43. A análise da perda da qualidade de segurado observará a competência, desde que recolhida até o fato gerador.…
- [x] `LEI-8213-1991` art. 27-A — consequência para a carência após a perda  
  > Art. 27-A. No caso de perda da qualidade de segurado, para efeito de carência para a concessão dos benefícios de auxílio-doença, de aposentadoria por invalidez e de salário-maternidade, o segurado deverá contar, a partir da nova filiação à …
- [ ] `DEC-3048-1999` art. 17 — não responde a esta pergunta (assunto vizinho)  
  > Art. 17. A perda da qualidade de dependente ocorre: (...) § 1º O filho, o irmão, o enteado e o menor tutelado, desde que comprovada a dependência econômica dos três últimos, se inválidos ou se tiverem deficiência intelectual, mental ou grav…
- [x] `DEC-3048-1999` art. 14 — quando ocorre a perda  
  > Art. 14. O reconhecimento da perda da qualidade de segurado no termo final dos prazos fixados no art. 13 ocorrerá no dia seguinte ao do vencimento da contribuição do contribuinte individual relativa ao mês imediatamente posterior ao término…

- [ ] `PORT-991-2022` art. 68 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 68. No período de 11 de outubro de 2001 até 11 de dezembro de 2008, período entre a publicação da Instrução Normativa INSS/DC nº 57 e a véspera da Nota Técnica PFE-INSS/ CGMBEN/DIVCONT/PFE nº 45, a perda da qualidade de segurado ocorri…
- [ ] `PORT-991-2022` art. 63 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 63. Caberá a concessão de pensão aos dependentes, ainda que o óbito tenha ocorrido após a perda da qualidade de segurado, desde que: I - o instituidor do benefício tenha implementado todos os requisitos para obtenção de uma aposentador…
- [ ] `PORT-991-2022` art. 59 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 59. Em caso de requerimento de salário-maternidade, o benefício será devido, atendidos os demais requisitos, se a perda da qualidade de segurado vier a ocorrer no período de 28 (vinte e oito) dias anteriores ao fato gerador parto.…
- [ ] revisada

## q20 — Como funciona a regra de transição por pontos da reforma da Previdência?

Hoje aceita: `EC-103-2019` art. 15 · posição na busca (índice atual): 3

**Resposta esperada** (EC-103-2019 art. 15):
> Art. 15. Ao segurado filiado ao Regime Geral de Previdência Social até a data de entrada em vigor desta Emenda Constitucional, fica assegurado o direito à aposentadoria quando forem preenchidos, cumulativamente, os seguintes requisitos: I - 30 (trinta) anos de contribuição, se mulher, e 35 (trinta e cinco) anos de contribuição, se homem; e II - somatório da idade e do tempo de contribuição, incluídas as frações, equi…
Conferência: palavras-chave ['86|oitenta e seis', '96|noventa e seis'] no artigo esperado: ✓

- [ ] `DEC-3048-1999` art. 188-E — não responde a esta pergunta (assunto vizinho)  
  > Art. 188-E. O salário de benefício a ser utilizado para apuração do valor da renda mensal dos benefícios concedidos com base em direito adquirido até 13 de novembro de 2019 consistirá: (Redação dada pelo Decreto nº 10.410, de 2020) (...) § …
- [x] `PORT-991-2022` art. 334 — regra de transição do art. 15 da EC 103 (pontos)  
  > Art. 334. Ao segurado filiado ao RGPS até 13 de novembro de 2019, data da publicação da Emenda Constitucional nº 103 e que não tenha cumprido todos os requisitos até a data em referência, é assegurada a aposentadoria por tempo de contribuiç…

- [ ] revisada

## q21 — Como funciona o pedágio de 50% na transição da EC 103?

Hoje aceita: `EC-103-2019` art. 17 · posição na busca (índice atual): fora do top-10

**Resposta esperada** (EC-103-2019 art. 17):
> Art. 17. Ao segurado filiado ao Regime Geral de Previdência Social até a data de entrada em vigor desta Emenda Constitucional e que na referida data contar com mais de 28 (vinte e oito) anos de contribuição, se mulher, e 33 (trinta e três) anos de contribuição, se homem, fica assegurado o direito à aposentadoria quando preencher, cumulativamente, os seguintes requisitos: I - 30 (trinta) anos de contribuição, se mulhe…
Conferência: palavras-chave ['50%|cinquenta por cento'] no artigo esperado: ✓

- [ ] `EC-103-2019` art. 23 — não responde a esta pergunta (assunto vizinho)  
  > Art. 23. A pensão por morte concedida a dependente de segurado do Regime Geral de Previdência Social ou de servidor público federal será equivalente a uma cota familiar de 50% (cinquenta por cento) do valor da aposentadoria recebida pelo se…
- [ ] `IN-128-2022` art. 233 — não responde a esta pergunta (assunto vizinho)  
  > Art. 233. A RMI do benefício será calculada aplicando-se sobre o salário de benefício os seguintes percentuais: (...) IV - aposentadoria por tempo de contribuição: a) para direito adquirido até 13 de novembro de 2019, data da publicação da …
- [ ] `PORT-991-2022` art. 150 — não responde a esta pergunta (assunto vizinho)  
  > Art. 150. Para fins de cômputo do tempo de contribuição, não deverão ser consideradas as contribuições efetuadas em atraso após o fato gerador, independentemente de se referirem a competências anteriores, para os segurados a que se refere o…

- [ ] revisada

## q22 — Qual o pedágio de 100% previsto na reforma da Previdência?

Hoje aceita: `EC-103-2019` art. 20 · posição na busca (índice atual): fora do top-10

**Resposta esperada** (EC-103-2019 art. 20):
> Art. 20. O segurado ou o servidor público federal que se tenha filiado ao Regime Geral de Previdência Social ou ingressado no serviço público em cargo efetivo até a data de entrada em vigor desta Emenda Constitucional poderá aposentar-se voluntariamente quando preencher, cumulativamente, os seguintes requisitos: I - 57 (cinquenta e sete) anos de idade, se mulher, e 60 (sessenta) anos de idade, se homem; II - 30 (trin…
Conferência: palavras-chave ['100%|cem por cento'] no artigo esperado: ⚠️ o artigo esperado não contém todas as palavras-chave (0/1)

- [ ] `DEC-10410-2020` art. 1 — duplicata: o Decreto 10.410 só reescreve artigos do Decreto 3.048 (já consolidado)  
  > Art. 1º O Regulamento da Previdência Social, aprovado pelo Decreto nº 3.048, de 6 de maio de 1999, passa a vigorar com as seguintes alterações: “Art. 5º........................................................................................…
- [ ] `IN-128-2022` art. 233 — não responde a esta pergunta (assunto vizinho)  
  > Art. 233. A RMI do benefício será calculada aplicando-se sobre o salário de benefício os seguintes percentuais: (...) IV - aposentadoria por tempo de contribuição: a) para direito adquirido até 13 de novembro de 2019, data da publicação da …
- [ ] `PORT-991-2022` art. 150 — não responde a esta pergunta (assunto vizinho)  
  > Art. 150. Para fins de cômputo do tempo de contribuição, não deverão ser consideradas as contribuições efetuadas em atraso após o fato gerador, independentemente de se referirem a competências anteriores, para os segurados a que se refere o…

- [ ] revisada

## q23 — Como é calculada a cota da pensão por morte após a EC 103/2019?

Hoje aceita: `EC-103-2019` art. 23 · posição na busca (índice atual): 1

**Resposta esperada** (EC-103-2019 art. 23):
> Art. 23. A pensão por morte concedida a dependente de segurado do Regime Geral de Previdência Social ou de servidor público federal será equivalente a uma cota familiar de 50% (cinquenta por cento) do valor da aposentadoria recebida pelo segurado ou servidor ou daquela a que teria direito se fosse aposentado por incapacidade permanente na data do óbito, acrescida de cotas de 10 (dez) pontos percentuais por dependente…
Conferência: palavras-chave ['50%|cinquenta por cento', '10|dez pontos percentuais'] no artigo esperado: ✓

- [ ] `IN-128-2022` art. 233 — não responde a esta pergunta (assunto vizinho)  
  > Art. 233. A RMI do benefício será calculada aplicando-se sobre o salário de benefício os seguintes percentuais: (...) IV - aposentadoria por tempo de contribuição: a) para direito adquirido até 13 de novembro de 2019, data da publicação da …
- [x] `PORT-991-2022` art. 225 — cálculo da pensão: cota familiar + cotas individuais  
  > Art. 225. Para fins de cálculo da pensão morte, devem ser considerados: I - renda mensal inicial: soma da cota familiar com as cotas individuais, limitada a 100% do salário base da pensão por morte; II - salário base da pensão por morte: va…

- [X] revisada

## q24 — Como fica o valor quando a pessoa acumula pensão por morte e aposentadoria após a reforma?

Hoje aceita: `EC-103-2019` art. 24 · posição na busca (índice atual): 1

**Resposta esperada** (EC-103-2019 art. 24):
> Art. 24. É vedada a acumulação de mais de uma pensão por morte deixada por cônjuge ou companheiro, no âmbito do mesmo regime de previdência social, ressalvadas as pensões do mesmo instituidor decorrentes do exercício de cargos acumuláveis na forma do art. 37 da Constituição Federal. § 1º Será admitida, nos termos do § 2º, a acumulação de: I - pensão por morte deixada por cônjuge ou companheiro de um regime de previdê…
Conferência: palavras-chave ['acumulação|acumulacao'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 167-A — acumulações admitidas (parcial: não traz as faixas de redução)  
  > Art. 167-A. Será admitida a acumulação dos seguintes benefícios: I - de pensão por morte deixada por cônjuge ou companheiro do RGPS com pensão por morte concedida por outro regime de previdência social ou com pensões decorrentes das ativida…

- [X] revisada

## q25 — Qual a regra de cálculo do valor da aposentadoria após a EC 103/2019 (60% mais 2%)?

Hoje aceita: `EC-103-2019` art. 26 · posição na busca (índice atual): 1

**Resposta esperada** (EC-103-2019 art. 26):
> Art. 26. Até que lei discipline o cálculo dos benefícios do regime próprio de previdência social da União e do Regime Geral de Previdência Social, será utilizada a média aritmética simples dos salários de contribuição e das remunerações adotados como base para contribuições a regime próprio de previdência social e ao Regime Geral de Previdência Social, ou como base para contribuições decorrentes das atividades milita…
Conferência: palavras-chave ['60%|sessenta por cento', '2|dois pontos percentuais'] no artigo esperado: ✓

- [x] `IN-128-2022` art. 233 — percentuais da RMI, incluindo 60% + 2% por ano  
  > Art. 233. A RMI do benefício será calculada aplicando-se sobre o salário de benefício os seguintes percentuais: (...) IV - aposentadoria por tempo de contribuição: a) para direito adquirido até 13 de novembro de 2019, data da publicação da …

- [x] revisada

## q26 — Quem tem direito ao Benefício de Prestação Continuada (BPC/LOAS)?

Hoje aceita: `LEI-8742-1993` art. 20 · posição na busca (índice atual): 1

**Resposta esperada** (LEI-8742-1993 art. 20):
> Art. 20. O benefício de prestação continuada é a garantia de um salário-mínimo mensal à pessoa com deficiência e ao idoso com 65 (sessenta e cinco) anos ou mais que comprovem não possuir meios de prover a própria manutenção nem de tê-la provida por sua família. § 1 o Para os efeitos do disposto no caput, a família é composta pelo requerente, o cônjuge ou companheiro, os pais e, na ausência de um deles, a madrasta ou …
Conferência: palavras-chave ['salário-mínimo|salario minimo|salário mínimo', '65|sessenta e cinco', 'deficiência|deficiencia'] no artigo esperado: ✓

_Nenhum trecho alternativo com as palavras-chave no top-10._

- [x] revisada

## q27 — Com que periodicidade o BPC deve ser revisto?

Hoje aceita: `LEI-8742-1993` art. 21 · posição na busca (índice atual): 2

**Resposta esperada** (LEI-8742-1993 art. 21):
> Art. 21. O benefício de prestação continuada deve ser revisto a cada 2 (dois) anos para avaliação da continuidade das condições que lhe deram origem. § 1º O pagamento do benefício cessa no momento em que forem superadas as condições referidas no caput, ou em caso de morte do beneficiário. § 2º O benefício será cancelado quando se constatar irregularidade na sua concessão ou utilização. § 3 o O desenvolvimento das cap…
Conferência: palavras-chave ['2|dois anos'] no artigo esperado: ✓

- [ ] `LEI-8742-1993` art. 20 — não responde a esta pergunta (assunto vizinho)  
  > Art. 20. O benefício de prestação continuada é a garantia de um salário-mínimo mensal à pessoa com deficiência e ao idoso com 65 (sessenta e cinco) anos ou mais que comprovem não possuir meios de prover a própria manutenção nem de tê-la pro…
- [ ] `PCONJ-33-2025` art. 8 — não responde a esta pergunta (assunto vizinho)  
  > Art. 8º O valor do Benefício de Prestação Continuada da Assistência Social será bloqueado por 30 (trinta) dias após o envio da notificação de que trata o art. 4º quando não for possível comprovar a ciência da notificação enviada, nos termos…
- [ ] `PCONJ-94-2024` — não responde a esta pergunta (assunto vizinho)  
  > Seção III Ação Civil Pública nº 5000012-61.2019.4.03.6007 MS - SUSPENSA Assunto: Requerimentos de auxílio por incapacidade temporária e benefício de prestação continuada à pessoa com deficiência - BPC/LOAS, no âmbito das Agências da Previdê…
- [x] `PCONJ-33-2025` art. 1 — reavaliação bienal do art. 21 da LOAS  
  > Art. 1º Ficam estabelecidas as diretrizes e os procedimentos para a reavaliação biopsicossocial da pessoa com deficiência beneficiária do Benefício de Prestação Continuada da Assistência Social - BPC, prevista no art. 21 da Lei nº 8.742 de …
- [ ] `PCONJ-33-2025` art. 10 — não responde a esta pergunta (assunto vizinho)  
  > Art. 10. O Benefício de Prestação Continuada da Assistência Social será cessado imediatamente, nos termos do art. 48 do Regulamento anexo ao Decreto nº 6.214, de 26 de setembro de 2007: I - quando o beneficiário não agendar a reavaliação du…
- [x] `PCONJ-34-2025` art. 28 — revisão periódica do BPC (prazo de 24 meses)  
  > Art. 28. A revisão periódica do BPC será realizada por meio de: I - averiguação dos dados cadastrais e da inscrição e da atualização do beneficiário no CadÚnico, observado o prazo máximo de vinte e quatro meses; II - verificação mensal de i…
- [ ] `DEC-6214-2007` art. 20 — não responde a esta pergunta (assunto vizinho)  
  > Art. 20. O Benefício de Prestação Continuada será devido com o cumprimento de todos os requisitos legais e regulamentares exigidos para a sua concessão, devendo o seu pagamento ser efetuado em até quarenta e cinco dias após cumpridas as exi…

- [ ] `LEI-8742-1993` art. 21-A — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 21-A. O benefício de prestação continuada será suspenso pelo órgão concedente quando a pessoa com deficiência exercer atividade remunerada, inclusive na condição de microempreendedor individual. § 1 o Extinta a relação trabalhista ou a…
- [ ] `LEI-8742-1993` art. 20-B — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 20-B. Na avaliação de outros elementos probatórios da condição de miserabilidade e da situação de vulnerabilidade de que trata o § 11 do art. 20 desta Lei, serão considerados os seguintes aspectos para ampliação do critério de aferição…
- [ ] `LEI-8742-1993` art. 35 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 35. Cabe ao órgão da Administração Pública Federal responsável pela coordenação da Política Nacional de Assistência Social operar os benefícios de prestação continuada de que trata esta lei, podendo, para tanto, contar com o concurso d…
- [x] revisada

## q28 — Qual o tempo de contribuição exigido na aposentadoria da pessoa com deficiência grave?

Hoje aceita: `LC-142-2013` art. 3 · posição na busca (índice atual): 1

**Resposta esperada** (LC-142-2013 art. 3):
> Art. 3 o É assegurada a concessão de aposentadoria pelo RGPS ao segurado com deficiência, observadas as seguintes condições: I - aos 25 (vinte e cinco) anos de tempo de contribuição, se homem, e 20 (vinte) anos, se mulher, no caso de segurado com deficiência grave; II - aos 29 (vinte e nove) anos de tempo de contribuição, se homem, e 24 (vinte e quatro) anos, se mulher, no caso de segurado com deficiência moderada; I…
Conferência: palavras-chave ['25|vinte e cinco', '20|vinte'] no artigo esperado: ✓

- [x] `IN-128-2022` art. 314 — 20 anos (mulher) e 25 anos (homem) na deficiência grave  
  > Art. 314. A aposentadoria por tempo de contribuição do segurado com deficiência, cumprida a carência exigida, será devida ao segurado do RGPS que preencher os seguintes requisitos: I - aos 20 (vinte) anos, se mulher, e 25 (vinte e cinco) an…
- [x] `PORT-991-2022` art. 319 — requisitos da aposentadoria do segurado com deficiência  
  > Art. 319. A aposentadoria por tempo de contribuição do segurado com deficiência, cumprida a carência, é devida ao segurado empregado, inclusive o doméstico, segurado especial que contribui facultativamente, trabalhador avulso, contribuinte …
- [ ] `PORT-991-2022` art. 324 — não responde a esta pergunta (assunto vizinho)  
  > Art. 324. O segurado com deficiência poderá solicitar avaliação médica e funcional, a ser realizada pela Perícia Médica Federal, para o reconhecimento do direito às aposentadorias por tempo de contribuição ou por idade nos termos da Lei Com…

- [x] revisada

## q29 — Qual a alíquota de contribuição do contribuinte individual e do facultativo?

Hoje aceita: `LEI-8212-1991` art. 21 · posição na busca (índice atual): 2

**Resposta esperada** (LEI-8212-1991 art. 21):
> Art. 21. A alíquota de contribuição dos segurados contribuinte individual e facultativo será de vinte por cento sobre o respectivo salário-de-contribuição. . I - revogado; . II - revogado. . § 1º Os valores do salário-de-contribuição serão reajustados, a partir da data de entrada em vigor desta Lei, na mesma época e com os mesmos índices que os do reajustamento dos benefícios de prestação continuada da Previdência So…
Conferência: palavras-chave ['20%|vinte por cento'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 199 — alíquota de vinte por cento  
  > Art. 199. A alíquota de contribuição dos segurados contribuinte individual e facultativo é de vinte por cento aplicada sobre o respectivo salário-de-contribuição, observado os limites a que se referem os §§ 3 e 5 do art. 214.…
- [ ] `LEI-9876-1999` art. 1 — não responde a esta pergunta (assunto vizinho)  
  > arados por regime próprio de previdência social." (NR) "§ 1 o Caso o servidor ou o militar venham a exercer, concomitantemente, uma ou mais atividades abrangidas pelo Regime Geral de Previdência Social, tornar-se-ão segurados obrigatórios e…
- [ ] `IN-128-2022` art. 216 — não responde a esta pergunta (assunto vizinho)  
  > Art. 216. Não serão computados como tempo de contribuição, para fins de benefícios no RGPS, os períodos: I - correspondentes ao emprego ou a atividade não vinculada ao RGPS; II - de parcelamento de contribuições em atraso ou de retroação de…
- [x] `PORT-990-2022` art. 104 — alíquota de 20%  
  > Art. 104. Em regra, a alíquota de contribuição do segurado contribuinte individual que trabalhe por conta própria e do segurado facultativo é de 20% (vinte por cento) aplicada sobre o respectivo salário de contribuição, observado o limite m…

- [ ] `DEC-3048-1999` art. 216 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 216. A arrecadação e o recolhimento das contribuições e de outras importâncias devidas à seguridade social, observado o que a respeito dispuserem o Instituto Nacional do Seguro Social e a Secretaria da Receita Federal, obedecem às segu…
- [x] revisada

## q30 — Os dados do CNIS valem como prova de filiação e de contribuições?

Hoje aceita: `DEC-3048-1999` art. 19 · posição na busca (índice atual): 1

**Resposta esperada** (DEC-3048-1999 art. 19):
> Art. 19. Os dados constantes do Cadastro Nacional de Informações Sociais - CNIS relativos a vínculos, remunerações e contribuições valem como prova de filiação à previdência social, tempo de contribuição e salários-de-contribuição. . § 1º O segurado poderá solicitar, a qualquer tempo, a inclusão, a exclusão, a ratificação ou a retificação de suas informações constantes do CNIS, com a apresentação de documentos compro…
Conferência: palavras-chave ['CNIS'] no artigo esperado: ✓

- [x] `IN-128-2022` art. 10 — CNIS vale como prova de filiação e contribuições  
  > Art. 10. A partir de 31 de dezembro de 2008, data da publicação do Decreto nº 6.722, os dados constantes do CNIS relativos a atividade, vínculos, remunerações e contribuições valem, a qualquer tempo, como prova de filiação à Previdência Soc…
- [ ] `IN-128-2022` art. 119 — não responde a esta pergunta (assunto vizinho)  
  > Art. 119. Entende-se por ajuste de guia, as operações de inclusão, alteração, exclusão, transferência ou desmembramento de recolhimentos a serem realizadas em sistema próprio, a fim de corrigir no CNIS as informações divergentes dos comprov…
- [ ] `PORT-990-2022` art. 7 — não responde a esta pergunta (assunto vizinho)  
  > Art. 7º O Cadastro Nacional de Informações Sociais - CNIS corresponde a um conjunto de banco de informações que, desde a sua criação legal, vem sendo alimentado por diversas bases de dados de órgãos e entidades da Administração Pública fede…
- [ ] `PORT-990-2022` art. 8 — não responde a esta pergunta (assunto vizinho)  
  > Art. 8º A camada Extrato CNIS é o processo responsável por consolidar e disponibilizar as informações laborais e previdenciárias do trabalhador, já constantes do CNIS, de forma parametrizável, mediante aplicação de regras de prevalência e o…
- [ ] `PORT-990-2022` art. 10 — não responde a esta pergunta (assunto vizinho)  
  > Art. 10. As informações constantes no CNIS, caso estejam inconsistentes ou pendentes, antes de serem utilizadas pelos sistemas de benefícios do INSS, devem ser tratadas pelo servidor do Instituto, mediante comprovação dos dados pelo segurad…
- [x] `PORT-993-2022` art. 62 — mesma regra  
  > Art. 62. Os dados constantes do CNIS relativos a atividade, vínculos, remunerações e contribuições valem, a qualquer tempo, como prova de filiação à Previdência Social, tempo de contribuição e salários de contribuição. § 1º Cabe ao requeren…
- [ ] `LEI-8742-1993` art. 6-F — não responde a esta pergunta (assunto vizinho)  
  > Art. 6º-F Fica instituído o Cadastro Único para Programas Sociais do Governo Federal (CadÚnico), registro público eletrônico com a finalidade de coletar, processar, sistematizar e disseminar informações para a identificação e a caracterizaç…

- [ ] `PORT-990-2022` art. 9 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 9º O Portal CNIS permite a consulta e o tratamento das informações relativas aos dados cadastrais, atividades, vínculos, remunerações, contribuições, entre outros, com a presença de indicadores que atendam às necessidades de controle q…
- [ ] `PORT-990-2022` art. 32 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 32. Aplicam-se as orientações dispostas no art. 560 Instrução Normativa PRES/INSS nº 128, de 2022 aos documentos produzidos em meio eletrônico e apresentados ao INSS para fins de atualização do CNIS. (...) § 4º Nas situações em que for…
- [x] revisada

## q31 — Quando é devida a aposentadoria especial?

Hoje aceita: `LEI-8213-1991` art. 57 · posição na busca (índice atual): 1

**Resposta esperada** (LEI-8213-1991 art. 57):
> Art. 57. A aposentadoria especial será devida, uma vez cumprida a carência exigida nesta Lei, ao segurado que tiver trabalhado sujeito a condições especiais que prejudiquem a saúde ou a integridade física, durante 15 (quinze), 20 (vinte) ou 25 (vinte e cinco) anos, conforme dispuser a lei. § 1º A aposentadoria especial, observado o disposto no art. 33 desta Lei, consistirá numa renda mensal equivalente a 100% (cem po…
Conferência: palavras-chave ['15|quinze', '20|vinte', '25|vinte e cinco'] no artigo esperado: ✓

- [x] `DEC-3048-1999` art. 64 — mesma regra no regulamento  
  > Art. 64. A aposentadoria especial, uma vez cumprido o período de carência exigido, será devida ao segurado empregado, trabalhador avulso e contribuinte individual, este último somente quando cooperado filiado a cooperativa de trabalho ou de…
- [ ] `DEC-10410-2020` art. 56 — duplicata: o Decreto 10.410 só reescreve artigos do Decreto 3.048 (já consolidado)  
  > Art. 56. A aposentadoria por idade do trabalhador rural, uma vez cumprido o período de carência exigido, será devida aos segurados a que se referem a alínea “a” do inciso I, a alínea “j” do inciso V e os incisos VI e VII do caput do art. 9º…
- [x] `IN-128-2022` art. 268 — exposição permanente (requisito)  
  > Art. 268. Para fins de concessão de aposentadoria especial, será exigida a comprovação do exercício da atividade de forma permanente, entendendo-se como permanente o trabalho não ocasional nem intermitente, no qual a efetiva exposição do tr…

- [ ] `DEC-3048-1999` art. 66 — não responde a esta pergunta (assunto vizinho) _(novo após a reindexação)_  
  > Art. 66. Para o segurado que houver exercido duas ou mais atividades sujeitas a agentes químicos, físicos e biológicos prejudiciais à saúde, ou a associação desses agentes, sem completar em quaisquer delas o prazo mínimo exigido para a apos…
- [x] revisada

## q32 — Segundo a IN 128, como se comprova a atividade do segurado especial?

Hoje aceita: `IN-128-2022` art. (qualquer) · posição na busca (índice atual): 1, 2, 3



- [x] restringir artigos esperados a: `IN-128-2022` art. 115, 116, 117, 118 — Subseção Única 'Da comprovação da atividade do segurado especial': autodeclaração e prova até 2022 (art. 115), complementos (art. 116), cadastro/CNIS a partir de 2023 (art. 117), contribuinte facultativo (art. 118). Hoje a pergunta aceita QUALQUER artigo da IN 128 e por isso sempre 'acerta'.
- [X] revisada

## q33 — O que a IN 128 estabelece sobre a data de entrada do requerimento (DER)?

Hoje aceita: `IN-128-2022` art. (qualquer) · posição na busca (índice atual): 1, 2, 3


- [ ] `PORT-993-2022` art. 32 — a pergunta é sobre a IN 128  
  > Art. 32. Em se tratando de requerimento de benefício, a DER será mantida sempre que o benefício requerido e o benefício devido ou o mais vantajoso fizerem parte do mesmo grupo, estabelecido em cada inciso a seguir na forma da Carta de Servi…
- [ ] `PORT-993-2022` art. 34 — a pergunta é sobre a IN 128  
  > Art. 34. Na hipótese de o segurado ter implementado todas as condições para uma ou mais de uma espécie de aposentadoria na DER ou até a data do despacho do benefício, na forma do disposto no art. 33, e em não lhe tendo sido oferecido o dire…
- [ ] `PORT-990-2022` art. 85 — a pergunta é sobre a IN 128  
  > Art. 85. Para requerimentos com Data da Entrada do Requerimento - DER a partir de 18 de janeiro de 2019, data de publicação da Medida Provisória - MP nº 871, de 18 de janeiro de 2019, em decorrência da revogação do inciso III do art. 106 da…
- [ ] `PORT-996-2022` art. 22 — a pergunta é sobre a IN 128  
  > Art. 22. Salvo disposto em contrário no acórdão, e se houver autorização do interessado no requerimento, será verificada a implementação dos requisitos para mais de uma aposentadoria na data do cumprimento do acórdão, caso em que caberá a r…
- [ ] `PORT-990-2022` art. 86 — a pergunta é sobre a IN 128  
  > Art. 86. Em atendimento ao disposto no art. 37 da Lei nº 13.846, de 18 de junho de 2019, para requerimentos com Data da Entrada do Requerimento - DER entre 18 de janeiro de 2019 e 18 de março de 2019, a autodeclaração do segurado deve ser a…
- [ ] `DEC-3048-1999` art. 176-D — a pergunta é sobre a IN 128  
  > Art. 176-D. Se, na data de entrada do requerimento do benefício, o segurado não satisfizer os requisitos para o reconhecimento do direito, mas implementá-los em momento posterior, antes da decisão do INSS, o requerimento poderá ser reafirma…

- [x] restringir artigos esperados a: `IN-128-2022` art. 550, 552 — art. 550: 'será considerada como DER a data de solicitação do correspondente benefício ou serviço'; art. 552: documentação incompleta não impede o requerimento. Hoje aceita QUALQUER artigo da IN 128.
- [x] revisada

## Perguntas novas propostas

O gabarito original cobre quase só as leis principais (31 de 33 respondíveis). Estas cobrem o que entrou depois
— Livros, Portarias do BPC, ACPs, normas alteradoras, camada histórica, dispositivo revogado — e uma não
respondível nova (norma cadastrada sem texto). Conferidas no índice: o artigo esperado existe e contém a
palavra-chave (no texto ou na nota de alteração). Marque as que entram e rode o script.

- [x] incluir `p01` [recurso] Qual o prazo para o segurado interpor recurso contra decisão do INSS? → esperado: IN-128-2022 art. 580; aceita também DEC-3048-1999 art. 305 · posição hoje: 2
- [x] incluir `p02` [bpc] A reavaliação biopsicossocial do BPC pode ser feita por telemedicina? → esperado: PCONJ-33-2025 art. 2; aceita também LEI-8742-1993 art. 40-B · posição hoje: 6 — o art. 2º fica em 6º lugar hoje: mede uma fraqueza real da busca
- [x] incluir `p03` [bpc] O que acontece com o BPC se o beneficiário não agendar a reavaliação biopsicossocial? → esperado: PCONJ-33-2025 art. 9, 10 · posição hoje: 1
- [x] incluir `p04` [reabilitacao] Quando o Programa de Reabilitação Profissional é considerado concluído? → esperado: PORT-999-2022 art. 49; aceita também DEC-3048-1999 art. 140 · posição hoje: 3
- [x] incluir `p05` [acp] Qual ação civil pública trata da pensão do soldado da borracha (seringueiro)? → esperado: PCONJ-94-2024 art. (qualquer) · posição hoje: 2 — fraca: ACPs não têm número de artigo, aceita qualquer trecho do Livro XII
- [x] incluir `p06` [alteracao] Qual lei incluiu o auxílio-inclusão na LOAS? → esperado: LEI-8742-1993 art. 26-A; aceita também LEI-14176-2021 art. 1 · posição hoje: 4 — a resposta (Lei 14.176) está na nota de alteração, que agora vai para o contexto do LLM
- [x] incluir `p07` [segurado_especial] A partir de 2023, como se comprova a atividade do segurado especial? → esperado: IN-128-2022 art. 117; aceita também LEI-8213-1991 art. 38-B, DEC-3048-1999 art. 19-D · posição hoje: 2
- [x] incluir `p08` [historico] Em 2016, segundo a IN 77, qual era a data de entrada do requerimento considerada pelo INSS? → esperado: IN-77-2015 art. 669 · posição hoje: 1 — testa a camada histórica (IN 77 revogada, com aviso)
- [x] incluir `p09` [dispositivo_revogado] O art. 38 da LOAS ainda está em vigor? → esperado: LEI-8742-1993 art. 38 · posição hoje: 1 — testa dispositivo revogado + apelido 'LOAS'
- [x] incluir `p10` [acumulacao] Quais benefícios podem ser acumulados com o auxílio-acidente? → esperado: IN-128-2022 art. 648; aceita também LEI-8213-1991 art. 86, PORT-994-2022 art. 6 · posição hoje: 1
- [x] incluir `p11` [contagem_reciproca] O que é a Certidão de Tempo de Contribuição (CTC) emitida pelo INSS? → esperado: IN-128-2022 art. 511; aceita também LEI-8213-1991 art. 96 · posição hoje: 1
- [x] incluir `p12` [norma_sem_texto] O que diz a IN 45/2010 sobre a carência? → esperado: — (deve se abster) · posição hoje: — — IN 45 cadastrada sem texto: o sistema deve dizer que não encontrou, não responder pela IN 77
