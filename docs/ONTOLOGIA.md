# Ontologia das normas

## Objetivo
Relacionar normas e dispositivos de forma **rastreável**: toda relação jurídica (altera, revoga, inclui) nasce de uma
evidência literal no texto oficial, nunca de inferência do LLM.

## O que "ontologia" quer dizer aqui
O termo tem dois sentidos no Direito: o **filosófico** (ontologia jurídica, ramo da Filosofia do Direito que pergunta
o que o Direito é — Reale, por exemplo) e o **computacional** (engenharia de ontologias: "uma especificação
explícita de uma conceituação", Gruber, 1993). O PrevidIA usa o **segundo**: classes, propriedades e instâncias em
RDF/SKOS para organizar normas, dispositivos e conceitos previdenciários e as relações entre eles. Exemplos do mesmo
tipo na literatura: LRI-Core (ontologia nuclear jurídica) e as ontologias de proteção de dados (LGPD/GDPR).

## Fundamentos e onde aparecem no sistema
| Fundamento | Fonte | No PrevidIA |
|---|---|---|
| Ordem jurídica escalonada: a norma inferior retira validade da superior | Kelsen, *Teoria Pura do Direito*, cap. V (dinâmica jurídica) | `prev:nivelHierarquico` (1 Constituição/EC … 5 portaria); relação vertical `regulamenta`/`disciplina` (decreto → lei; IN → decreto) |
| Critério **hierárquico** para conflito entre normas (*lex superior*) | Bobbio, *Teoria do Ordenamento Jurídico* (antinomias) | peso por tipo na busca (D-25: IN 0,9; portaria 0,8): a norma superior responde primeiro |
| Critério **cronológico** (*lex posterior*): a lei posterior revoga a anterior quando expressamente o declare, quando seja com ela incompatível ou quando regule inteiramente a matéria | LINDB (Decreto-Lei 4.657/1942), art. 2º, § 1º | camada histórica (D-33): `vigente=false`, `revogada_por`, aresta `revoga`; "(dispositivo revogado)" |
| Critério de **especialidade** (*lex specialis*) | Bobbio, idem | IN 128 e Livros (normas procedimentais) aceitos como resposta quando detalham a lei (gabarito `aceitos`, D-29) |
| *Tempus regit actum*: vale a norma da data do fato | Súmula 340 do STJ (pensão por morte: lei vigente na data do óbito); LINDB, art. 6º (direito adquirido) | normas revogadas mantidas como referência e ativadas por pergunta sobre época passada (`vigencia.pede_historico`) |
| O **artigo** é a unidade básica de articulação; desdobra-se em parágrafos, incisos, alíneas e itens | LC 95/1998, art. 10 | chunk = artigo (D-02); trecho-sumário com os incisos do caput (D-31) |
| Alteração de lei por nova redação marcada "(NR)" | LC 95/1998, art. 12 | normas alteradoras (`papel = "alteradora"`, D-36) e notas "(Redação dada pela …)" como evidência |

## Hierarquia e força vinculante (dois eixos)
**Eixo 1 — hierarquia normativa** (`prev:nivelHierarquico`), para atos que criam ou detalham regra:

| Nível | Tipos | Natureza |
|---|---|---|
| 1 | Constituição, Emenda Constitucional | constitucional |
| 2 | Lei complementar, lei, medida provisória, decreto-lei, decreto legislativo | legal (primária) |
| 3 | Decreto | regulamentar |
| 4 | Instrução normativa, resolução de conselho (CNPS, CNAS) | infralegal normativa |
| 5 | Portaria, portaria conjunta | infralegal (os Livros se declaram complementares à IN 128) |
| 6 | Nota técnica, ofício-circular, memorando-circular, despacho (`prev:AtoInterno`) | interno/orientativo: não inova, orienta a aplicação |

**Eixo 2 — força vinculante** (`prev:forcaVinculante` + `prev:fundamentoForca`), para fontes **interpretativas**
(`prev:FonteInterpretativa`): não estão na pirâmide (não são normas no sentido de Kelsen), mas obrigam quem aplica.

| Fonte | Força | Fundamento |
|---|---|---|
| Súmula vinculante | Judiciário e administração pública (inclui o INSS) | CF, art. 103-A |
| ADI, ADC, ADPF (controle concentrado) | erga omnes e vinculante | CF, art. 102, § 2º; Lei 9.882/1999, art. 10, § 3º |
| Parecer da AGU aprovado pelo Presidente da República | administração federal | LC 73/1993, art. 40, § 1º |
| Tema de repercussão geral / recurso repetitivo | Judiciário; o INSS aplica por ato próprio | CPC, art. 927, III |
| Enunciado do CRPS | órgãos julgadores do recurso administrativo | Regimento Interno do CRPS |
| Decisão em ACP | cumprimento pelo INSS nos limites da decisão | decisão judicial (Livro XII) |
| Súmula não vinculante (STJ, TNU, TRFs); súmula da AGU | persuasiva; a da AGU vincula a advocacia pública federal | CPC, art. 927, IV; LC 73/1993, art. 43 |

**Material orientativo** (`prev:MaterialOrientativo`: guias, manuais, perguntas e respostas): não é ato normativo
nem fonte interpretativa — explica e orienta, fora da hierarquia; peso 0,5 na busca; registrar data/versão (envelhece
rápido). A regra citada deve vir do artigo da norma que o material menciona.
Fica **fora do grafo** (nem nó, nem aresta "cita"): embasa a resposta pela busca, mas não é norma (D-49).
Na resposta, a fonte citada é sempre a norma: o artigo que a orientação cita ou, sem citação, a norma recuperada
mais próxima; a orientação aparece como "material de apoio" nos detalhes (D-50).

As notas "(Vide ADI 2110)", "(Vide ADPF 662)" do Planalto criam o nó da decisão (`prev:DecisaoControleConcentrado`)
com a relação **`examina`** (decisão → dispositivo examinado pelo STF), com força vinculante e fundamento.

**Na busca** (D-38): o peso por tipo segue os dois eixos — infralegais abaixo da lei (IN/resolução 0,9; portaria
0,8; nota técnica 0,7; ofício/memorando-circular 0,6), súmula vinculante e controle concentrado em 1,0. O peso não
esconde o documento (ele aparece quando só ele responde) e não se aplica quando a pergunta o cita pelo nome.

Cuidados ao citar: em Kelsen a norma contrária à superior é **anulável** (vale até ser anulada), não "deixa de
existir" por si; e a relação entre lei complementar e lei ordinária é de **reserva de matéria**, não de hierarquia,
segundo o STF (tema com debate doutrinário). As citações literais devem ser conferidas na edição usada no relatório.

## Vocabulários reutilizados
- **LexML (URN)**: identificação oficial de normas brasileiras (`urn:lex:br:federal:lei:1991-07-24;8213`) em `dct:identifier`.
- **SKOS**: taxonomia de benefícios e conceitos (`prefLabel` = nome vigente, `altLabel` = sinônimos e nomes antigos).
- **PROV-O**: data de geração da relação. **Dublin Core**: título e identificador.
- Namespace próprio `prev:` (pequeno, ver `src/previdia/ontologia.py`).

## Modelo
```
prev:Norma ⊃ Lei, LeiComplementar, Decreto, EmendaConstitucional, InstrucaoNormativa, Portaria
prev:Artigo ⊂ prev:Dispositivo           prev:Beneficio, prev:Conceito  (skos:Concept)

Norma  --nivelHierarquico-->  1..6               (Constituição/EC=1; LC, lei, MP=2; decreto=3; IN=4; portaria=5; ato interno=6)
FonteInterpretativa --forcaVinculante/fundamentoForca-->  texto    (súmula vinculante, ADI/ADPF, parecer AGU, tema, enunciado CRPS)
DecisaoControleConcentrado  --examina-->  Artigo        (evidência: "(Vide ADPF 662)")
Norma  --temDispositivo-->  Artigo
Norma  --altera|revoga|inclui-->  Artigo        (evidência: "(Redação dada pela Lei nº 13.846, de 2019)")
Norma  --regulamenta|disciplina-->  Norma       (curadoria em data/fontes.toml, confiança 1.0)
Norma  --revoga-->  Norma                       (curadoria: revogada_por no fontes.toml, ex.: IN 128 -> IN 77)
Norma  --cita-->  Norma                         (menção "Lei nº 8.213, de 24 de julho de 1991", confiança 0.9)
Artigo --dispoeSobre-->  Beneficio/Conceito     (rótulo SKOS no texto: indício temático, não aresta jurídica)

prev:Relacao (n-ária): origem, destino, tipoRelacao, evidencia, ondeEvidencia (chunk), metodo, confianca,
                      dispositivoAfetado, alcance, prov:generatedAtTime
```

### Alcance: revogação parcial x integral
"X revoga Y" sozinho sugere que Y inteira foi revogada, o que quase nunca é verdade nas notas do Planalto. Por isso
toda relação de alteração guarda:

* `prev:dispositivoAfetado` — o dispositivo exato, lido da **posição da nota** no texto (`limpeza.localizar_notas`):
  `art. 16, inciso III`, `art. 32, § 1º`, `art. 11, inciso V, alínea f`, `art. 12, parágrafo único`, `art. 20-A (inteiro)`
  (nota na linha do próprio artigo, sem texto = artigo inteiro; com texto = `caput`);
* `prev:alcance` — `integral` (a norma toda: curadoria `revogada_por` no fontes.toml) ou `parcial` (só os dispositivos
  listados: notas "(Revogado pela...)", "(Redação dada...)", "(Incluído...)").

A agregação (`relacoes_entre_normas`) devolve `dispositivos`, `alcance` e uma `descricao` pronta, usada na aba
Ontologia, na ferramenta `relacoes_norma` do agente e no grafo:

    Lei 9.032/1995 revoga PARCIALMENTE Lei 8.213/1991 — só 12 dispositivo(s): art. 16, inciso III; art. 30 (inteiro); ...
    Instrução Normativa 128/2022 revoga INTEGRALMENTE Instrução Normativa 77/2015 (a norma inteira)
    Lei 13.846/2019 altera Lei 8.213/1991 (nova redação, sem revogar a norma) em 37 dispositivo(s): art. 15, inciso I; ...

Regenerar só a ontologia (sem refazer embeddings): `python scripts/construir_indice.py --so-ontologia`.

## Usos no sistema
1. **Expansão de consulta** (`Expansor`): "auxílio-doença" ↔ "auxílio por incapacidade temporária".
2. **Ferramenta de vigência** do agente (`historico_artigo`) e aba Ontologia do Gradio: mostra a evidência e pede
   confirmação na fonte oficial.
3. **Análise**: grafo de relações entre normas (`results/img/ontologia.png`), SPARQL livre (somente SELECT).
4. **Avaliação de tópicos**: rótulo de referência para comparar com o NMF (seção 10 do notebook).

## Vigência e papel (metadados dos trechos)
`vigente` (false = norma revogada ou "(dispositivo revogado)", fora da busca normal), `revogada_por`,
`vigencia_fim` e `papel` ("alteradora" = norma que só altera outra, peso menor na busca). Ver README e D-33/D-36.

## Limites
Não captura revogação tácita (incompatibilidade, regulação integral da matéria — LINDB art. 2º, § 1º), alterações por normas fora do corpus sem nota, nem relações em anexos sem numeração.
Evolução natural: granularidade por parágrafo/inciso, eventos de vigência com datas (modelo LexML/Akoma Ntoso) e
validação SHACL.

## Exemplos de SPARQL
```sparql
PREFIX prev: <http://previdia.local/ontologia#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
# quantos artigos de cada norma foram alterados por quem
SELECT ?quem ?alvo (COUNT(*) AS ?n) WHERE {
  ?r a prev:Relacao ; prev:tipoRelacao "altera" ; prev:origem ?o ; prev:destino ?d .
  ?o rdfs:label ?quem . ?n0 prev:temDispositivo ?d . ?n0 rdfs:label ?alvo .
} GROUP BY ?quem ?alvo ORDER BY DESC(?n)
```

```sparql
PREFIX prev: <http://previdia.local/ontologia#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
# normas do acervo por nível hierárquico (critério hierárquico)
SELECT ?nivel ?norma WHERE {
  ?n prev:nivelHierarquico ?nivel ; prev:noCorpus true ; rdfs:label ?norma .
} ORDER BY ?nivel ?norma
```
