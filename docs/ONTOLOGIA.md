# Ontologia das normas

## Objetivo
Relacionar normas e dispositivos de forma **rastreável**: toda relação jurídica (altera, revoga, inclui) nasce de uma
evidência literal no texto oficial, nunca de inferência do LLM.

## Vocabulários reutilizados
- **LexML (URN)**: identificação oficial de normas brasileiras (`urn:lex:br:federal:lei:1991-07-24;8213`) em `dct:identifier`.
- **SKOS**: taxonomia de benefícios e conceitos (`prefLabel` = nome vigente, `altLabel` = sinônimos e nomes antigos).
- **PROV-O**: data de geração da relação. **Dublin Core**: título e identificador.
- Namespace próprio `prev:` (pequeno, ver `src/previdia/ontologia.py`).

## Modelo
```
prev:Norma ⊃ Lei, LeiComplementar, Decreto, EmendaConstitucional, InstrucaoNormativa, Portaria
prev:Artigo ⊂ prev:Dispositivo           prev:Beneficio, prev:Conceito  (skos:Concept)

Norma  --temDispositivo-->  Artigo
Norma  --altera|revoga|inclui-->  Artigo        (evidência: "(Redação dada pela Lei nº 13.846, de 2019)")
Norma  --regulamenta|disciplina-->  Norma       (curadoria em data/fontes.toml, confiança 1.0)
Norma  --cita-->  Norma                         (menção "Lei nº 8.213, de 24 de julho de 1991", confiança 0.9)
Artigo --dispoeSobre-->  Beneficio/Conceito     (rótulo SKOS no texto: indício temático, não aresta jurídica)

prev:Relacao (n-ária): origem, destino, tipoRelacao, evidencia, ondeEvidencia (chunk), metodo, confianca, prov:generatedAtTime
```

## Usos no sistema
1. **Expansão de consulta** (`Expansor`): "auxílio-doença" ↔ "auxílio por incapacidade temporária".
2. **Ferramenta de vigência** do agente (`historico_artigo`) e aba Ontologia do Gradio: mostra a evidência e pede
   confirmação na fonte oficial.
3. **Análise**: grafo de relações entre normas (`results/img/ontologia.png`), SPARQL livre (somente SELECT).
4. **Avaliação de tópicos**: rótulo de referência para comparar com o NMF (seção 10 do notebook).

## Limites
Não captura revogação tácita, alterações por normas fora do corpus sem nota, nem relações em anexos sem numeração.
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
