"""Ontologia das normas (RDF/OWL + SKOS + PROV-O), gerada a partir do corpus. Sem banco de grafos: rdflib + Turtle.

Para que serve no RAG:
  1. Relacionar normas e dispositivos: altera, revoga, inclui, regulamenta, disciplina, cita.
  2. Vigência com evidência: cada relação guarda o TRECHO LITERAL que a sustenta ("(Redação dada pela Lei nº
     13.846, de 2019)"), o método, a confiança e a data (princípio do LegIA0ff: aresta jurídica só com evidência
     literal, nunca por inferência do LLM). A resposta sempre pede confirmação na fonte oficial.
  3. Expansão de consulta por sinônimos SKOS: a EC 103/2019 renomeou benefícios ("auxílio-doença" virou "auxílio
     por incapacidade temporária"); o usuário pergunta com o nome antigo e a norma usa o novo (ou o contrário).

Identificadores: URN LexML (padrão brasileiro) em dcterms:identifier; IRIs locais em http://previdia.local/.
Modelo n-ário para relações com proveniência: prev:Relacao (origem, destino, tipo, evidência, método, confiança).
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

from rdflib import RDF, RDFS, BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, PROV, SKOS, XSD

from .chunking import Chunk
from .indice import sem_acento

PREV = Namespace("http://previdia.local/ontologia#")
RES = Namespace("http://previdia.local/recurso/")

CLASSE_TIPO = {
    "Lei": "Lei", "Lei Complementar": "LeiComplementar", "Decreto": "Decreto",
    "Emenda Constitucional": "EmendaConstitucional", "Instrução Normativa": "InstrucaoNormativa",
    "Portaria": "Portaria", "Medida Provisória": "MedidaProvisoria", "Portaria Conjunta": "Portaria",
    "Decreto-Lei": "DecretoLei", "Decreto Legislativo": "DecretoLegislativo", "Resolução": "Resolucao",
    # atos internos orientativos (não inovam: orientam a aplicação)
    "Nota Técnica": "AtoInterno", "Ofício-Circular": "AtoInterno", "Memorando-Circular": "AtoInterno",
    "Despacho": "AtoInterno",
    # fontes interpretativas (fora da pirâmide normativa; ver FORCA_VINCULANTE)
    "Súmula Vinculante": "Sumula", "Súmula": "Sumula", "Enunciado": "Sumula", "Parecer": "Parecer",
    # material orientativo (não é ato normativo nem fonte interpretativa: explica e orienta; a regra está na norma)
    "Guia": "MaterialOrientativo", "Perguntas e Respostas": "MaterialOrientativo", "Manual": "MaterialOrientativo",
    "Tema": "Precedente", "ADI": "DecisaoControleConcentrado", "ADC": "DecisaoControleConcentrado",
    "ADPF": "DecisaoControleConcentrado", "ADO": "DecisaoControleConcentrado", "ACP": "DecisaoJudicial",
}
SIGLA_TIPO = {"lei complementar": "LC", "lei": "LEI", "decreto": "DEC", "medida provisória": "MP",
              "medida provisoria": "MP", "emenda constitucional": "EC", "instrução normativa": "IN",
              "portaria": "PORT", "portaria conjunta": "PCONJ", "decreto-lei": "DL", "decreto legislativo": "DLG",
              "resolução": "RES", "nota técnica": "NT", "ofício-circular": "OFC", "memorando-circular": "MEMC",
              "despacho": "DESP", "súmula vinculante": "SV", "súmula": "SUM", "enunciado": "ENUN",
              "parecer": "PAR", "tema": "TEMA", "adi": "ADI", "adc": "ADC", "adpf": "ADPF", "ado": "ADO",
              "acp": "ACP", "guia": "GUIA", "perguntas e respostas": "FAQ", "manual": "MAN"}

# Taxonomia SKOS de benefícios e conceitos. pref = nome vigente; alt = sinônimos e nomes anteriores à EC 103.
TAXONOMIA = {
    "aposentadorias": {"pref": "aposentadorias", "alt": [], "broader": None},
    "aposentadoria_programada": {"pref": "aposentadoria programada", "broader": "aposentadorias",
                                 "alt": ["aposentadoria por idade", "aposentadoria voluntária"]},
    "aposentadoria_tempo_contribuicao": {"pref": "aposentadoria por tempo de contribuição", "broader": "aposentadorias",
                                         "alt": ["ATC", "aposentadoria por tempo de serviço"]},
    "aposentadoria_incapacidade_permanente": {"pref": "aposentadoria por incapacidade permanente",
                                              "broader": "aposentadorias", "alt": ["aposentadoria por invalidez"]},
    "aposentadoria_especial": {"pref": "aposentadoria especial", "broader": "aposentadorias",
                               "alt": ["atividade especial", "agentes nocivos"]},
    "aposentadoria_pcd": {"pref": "aposentadoria da pessoa com deficiência", "broader": "aposentadorias",
                          "alt": ["aposentadoria do deficiente", "LC 142"]},
    "auxilios": {"pref": "auxílios", "alt": [], "broader": None},
    "auxilio_incapacidade_temporaria": {"pref": "auxílio por incapacidade temporária", "broader": "auxilios",
                                        "alt": ["auxílio-doença", "auxílio doença", "benefício por incapacidade"]},
    "auxilio_acidente": {"pref": "auxílio-acidente", "broader": "auxilios", "alt": ["auxílio acidente"]},
    "salario_maternidade": {"pref": "salário-maternidade", "broader": "auxilios",
                            "alt": ["salário maternidade", "licença-maternidade"]},
    "salario_familia": {"pref": "salário-família", "broader": "auxilios", "alt": ["salário família"]},
    "dependentes": {"pref": "benefícios aos dependentes", "alt": [], "broader": None},
    "pensao_morte": {"pref": "pensão por morte", "broader": "dependentes", "alt": ["pensão"]},
    "auxilio_reclusao": {"pref": "auxílio-reclusão", "broader": "dependentes", "alt": ["auxílio reclusão"]},
    "assistencial": {"pref": "benefícios assistenciais", "alt": [], "broader": None},
    "bpc": {"pref": "benefício de prestação continuada", "broader": "assistencial",
            "alt": ["BPC", "LOAS", "amparo assistencial", "BPC/LOAS"]},
    # conceitos transversais (relacionados aos benefícios, não são benefícios)
    "carencia": {"pref": "carência", "alt": ["período de carência", "contribuições mensais mínimas"],
                 "broader": None, "conceito": True},
    "qualidade_segurado": {"pref": "qualidade de segurado", "alt": ["período de graça", "manutenção da qualidade"],
                           "broader": None, "conceito": True},
    "salario_beneficio": {"pref": "salário de benefício", "alt": ["cálculo do benefício", "renda mensal inicial",
                                                                  "RMI", "média dos salários de contribuição"],
                          "broader": None, "conceito": True},
    "dependente": {"pref": "dependente", "alt": ["beneficiário", "cônjuge", "companheiro", "filho"],
                   "broader": None, "conceito": True},
    "der": {"pref": "data de entrada do requerimento", "alt": ["DER"], "broader": None, "conceito": True},
    "cnis": {"pref": "Cadastro Nacional de Informações Sociais", "alt": ["CNIS"], "broader": None, "conceito": True},
    "decadencia": {"pref": "decadência", "alt": ["prazo decadencial", "revisão do ato de concessão"],
                   "broader": None, "conceito": True},
    "regras_transicao": {"pref": "regras de transição", "alt": ["transição da reforma", "pedágio",
                                                                "pontuação", "EC 103"], "broader": None,
                         "conceito": True},
}

# "(Redação dada pela Lei nº 13.846, de 2019)" / "(Revogado pelo Decreto nº 10.410, de 2020)" / "(Incluído pela ...)"
# Portal IN (INSS): "(alterado pela Instrução Normativa PRES/INSS nº 170, de 4 de Julho de 2024)"
TIPOS_NOTA = (r"Lei Complementar|Lei|Decreto|Medida Provis[óo]ria|Emenda Constitucional|Instru[çc][ãa]o Normativa|"
              r"Portaria Conjunta|Portaria|ADPF|ADI|ADC|ADO")
RX_NOTA = re.compile(
    r"\(\s*(?P<acao>Reda[çc][ãa]o\s+dada|Inclu[íi]d[oa]|Alterad[oa]|Acrescid[oa]|Revogad[oa]|Vide)\s*"
    rf"(?:pel[oa]s?|n[ao]s?)?\s*(?P<tipo>{TIPOS_NOTA})"
    r"(?:\s+[A-Z][A-Za-z]*(?:\s*[/-]\s*[A-Z][A-Za-z]*)+|\s+[A-Z]{2,})?"  # órgão emissor: PRES/INSS, DIRBEN/PFE/INSS
    r"\s*(?:n[º°o.]*\s*)?(?P<num>\d[\d.]*)\s*,?\s*(?:de\s*(?:\d{1,2}[^,)]*?)?(?P<ano>\d{4}))?", re.IGNORECASE)
RX_CITA = re.compile(
    r"\b(?P<tipo>Lei Complementar|Lei|Decreto|Medida Provis[óo]ria|Emenda Constitucional)\s*n[º°o.]*\s*"
    r"(?P<num>\d{1,3}(?:\.\d{3})*|\d+)\s*,\s*de\s*(?:\d{1,2}[º°]?\s*de\s*\w+\s*de\s*)?(?P<ano>\d{4})",
    re.IGNORECASE)
ACAO_REL = {"redação dada": "altera", "redacao dada": "altera", "incluído": "inclui", "incluido": "inclui",
            "incluída": "inclui", "incluida": "inclui", "acrescido": "inclui", "acrescida": "inclui",
            "alterado": "altera", "alterada": "altera", "revogado": "revoga", "revogada": "revoga", "vide": "cita"}


CANON = {"lei": "Lei", "lei complementar": "Lei Complementar", "decreto": "Decreto",
         "emenda constitucional": "Emenda Constitucional", "medida provisória": "Medida Provisória",
         "medida provisoria": "Medida Provisória", "instrução normativa": "Instrução Normativa",
         "portaria": "Portaria", "portaria conjunta": "Portaria Conjunta",
         "instrucao normativa": "Instrução Normativa", "decreto-lei": "Decreto-Lei",
         "decreto legislativo": "Decreto Legislativo", "resolução": "Resolução", "resolucao": "Resolução",
         "nota técnica": "Nota Técnica", "nota tecnica": "Nota Técnica", "ofício-circular": "Ofício-Circular",
         "oficio-circular": "Ofício-Circular", "memorando-circular": "Memorando-Circular", "despacho": "Despacho",
         "súmula vinculante": "Súmula Vinculante", "sumula vinculante": "Súmula Vinculante", "súmula": "Súmula",
         "sumula": "Súmula", "enunciado": "Enunciado", "parecer": "Parecer", "tema": "Tema", "adi": "ADI",
         "adc": "ADC", "adpf": "ADPF", "ado": "ADO", "acp": "ACP", "guia": "Guia",
         "perguntas e respostas": "Perguntas e Respostas", "manual": "Manual"}


def canon(tipo: str) -> str:
    return CANON.get(re.sub(r"\s+", " ", tipo.strip().lower()), tipo.strip())


def norma_id_de(tipo: str, numero: str, ano: str | int | None) -> str:
    sigla = SIGLA_TIPO.get(canon(tipo).lower(), tipo[:3].upper())
    return f"{sigla}-{numero.replace('.', '')}-{ano}" if ano else f"{sigla}-{numero.replace('.', '')}"


def _iri_norma(nid: str) -> URIRef:
    return RES[f"norma/{nid}"]


def _iri_disp(did: str) -> URIRef:
    return RES[f"dispositivo/{did.replace('#', '/')}"]


def esquema(g: Graph) -> None:
    """TBox: classes e propriedades (pequeno, legível; ver docs/ONTOLOGIA.md)."""
    g.bind("prev", PREV), g.bind("res", RES), g.bind("skos", SKOS), g.bind("prov", PROV), g.bind("dct", DCTERMS)
    g.add((PREV.Norma, RDF.type, OWL.Class))
    for c in set(CLASSE_TIPO.values()):
        g.add((PREV[c], RDF.type, OWL.Class))
        g.add((PREV[c], RDFS.subClassOf, PREV.Norma))
    for c in ("Dispositivo", "Relacao", "Beneficio", "Conceito"):
        g.add((PREV[c], RDF.type, OWL.Class))
    g.add((PREV.Artigo, RDFS.subClassOf, PREV.Dispositivo))
    props = {"temDispositivo": ("Norma", "Dispositivo"), "altera": ("Norma", "Dispositivo"),
             "revoga": ("Norma", "Dispositivo"), "inclui": ("Norma", "Dispositivo"),
             "regulamenta": ("Norma", "Norma"), "disciplina": ("Norma", "Norma"), "cita": ("Norma", "Norma"),
             "dispoeSobre": ("Dispositivo", "Beneficio"),
             "examina": ("DecisaoControleConcentrado", "Dispositivo")}
    for p, (d, r) in props.items():
        g.add((PREV[p], RDF.type, OWL.ObjectProperty))
        g.add((PREV[p], RDFS.domain, PREV[d]))
        g.add((PREV[p], RDFS.range, PREV[r]))
    g.add((PREV.Relacao, RDFS.comment, Literal("Relação n-ária com proveniência: origem, destino, tipo, "
                                               "evidência literal, método e confiança.", lang="pt")))
    for c in ("AtoInterno", "Sumula", "Parecer", "Precedente", "DecisaoControleConcentrado", "DecisaoJudicial",
              "MaterialOrientativo"):
        g.add((PREV[c], RDF.type, OWL.Class))
    g.add((PREV.MaterialOrientativo, RDFS.comment, Literal(
        "Guias, manuais e perguntas e respostas: explicam e orientam, não são norma; fora da hierarquia normativa. "
        "Na citação, a regra deve vir do artigo da norma.", lang="pt")))
    g.add((PREV.FonteInterpretativa, RDF.type, OWL.Class))
    for c in ("Sumula", "Parecer", "Precedente", "DecisaoControleConcentrado", "DecisaoJudicial"):
        g.add((PREV[c], RDFS.subClassOf, PREV.FonteInterpretativa))
    for p_ in ("forcaVinculante", "fundamentoForca"):
        g.add((PREV[p_], RDF.type, OWL.DatatypeProperty))
    g.add((PREV.nivelHierarquico, RDF.type, OWL.DatatypeProperty))
    g.add((PREV.nivelHierarquico, RDFS.domain, PREV.Norma))
    g.add((PREV.nivelHierarquico, RDFS.comment, Literal(
        "Posição na hierarquia normativa (1 = Constituição/EC; 2 = lei complementar, lei, MP; 3 = decreto; "
        "4 = instrução normativa; 5 = portaria). Critério hierárquico para conflito entre normas.", lang="pt")))


def taxonomia(g: Graph) -> None:
    esq = RES["taxonomia/beneficios"]
    g.add((esq, RDF.type, SKOS.ConceptScheme))
    g.add((esq, SKOS.prefLabel, Literal("Benefícios e conceitos do RGPS/BPC", lang="pt")))
    for cid, d in TAXONOMIA.items():
        c = RES[f"conceito/{cid}"]
        g.add((c, RDF.type, SKOS.Concept))
        g.add((c, RDF.type, PREV.Conceito if d.get("conceito") else PREV.Beneficio))
        g.add((c, SKOS.inScheme, esq))
        g.add((c, SKOS.prefLabel, Literal(d["pref"], lang="pt")))
        for a in d["alt"]:
            g.add((c, SKOS.altLabel, Literal(a, lang="pt")))
        if d["broader"]:
            g.add((c, SKOS.broader, RES[f"conceito/{d['broader']}"]))


def _relacao(g: Graph, origem: URIRef, destino: URIRef, tipo: str, evidencia: str, metodo: str,
             confianca: float, onde: str = "") -> None:
    """Grava a aresta direta (para consultas simples) e o nó n-ário com a proveniência."""
    g.add((origem, PREV[tipo], destino))
    r = BNode()
    g.add((r, RDF.type, PREV.Relacao))
    g.add((r, PREV.origem, origem))
    g.add((r, PREV.destino, destino))
    g.add((r, PREV.tipoRelacao, Literal(tipo)))
    g.add((r, PREV.evidencia, Literal(evidencia[:400], lang="pt")))
    g.add((r, PREV.ondeEvidencia, Literal(onde)))
    g.add((r, PREV.metodo, Literal(metodo)))
    g.add((r, PREV.confianca, Literal(confianca, datatype=XSD.decimal)))
    g.add((r, PROV.generatedAtTime, Literal(time.strftime("%Y-%m-%dT%H:%M:%S"), datatype=XSD.dateTime)))


# Hierarquia normativa (Kelsen: "construção escalonada"; critério hierárquico de Bobbio para antinomias). 1 = topo.
# Lei complementar e lei ordinária no mesmo nível: para o STF não há hierarquia entre elas, há reserva de matéria.
# Portaria abaixo de IN no INSS porque os próprios Livros se declaram "complementares à IN 128" (subordinação
# declarada no ato, não regra geral do direito administrativo). Ver docs/ONTOLOGIA.md, "Fundamentos".
NIVEL_HIERARQUICO = {"Constituição": 1, "Emenda Constitucional": 1, "Lei Complementar": 2, "Lei": 2,
                     "Medida Provisória": 2, "Decreto-Lei": 2, "Decreto Legislativo": 2, "Decreto": 3,
                     "Instrução Normativa": 4, "Resolução": 4, "Portaria": 5, "Portaria Conjunta": 5,
                     # atos internos orientativos: não inovam na ordem jurídica, orientam a aplicação
                     "Nota Técnica": 6, "Ofício-Circular": 6, "Memorando-Circular": 6, "Despacho": 6}
CONTROLE_CONCENTRADO = {"ADI", "ADC", "ADPF", "ADO"}
# Fontes interpretativas NÃO entram na pirâmide (não são normas no sentido de Kelsen), mas obrigam quem aplica:
# eixo separado, prev:forcaVinculante + fundamento. Ver docs/ONTOLOGIA.md, "Hierarquia e força vinculante".
FORCA_VINCULANTE = {
    "Súmula Vinculante": ("vinculante para Judiciário e administração pública (inclui o INSS)", "CF, art. 103-A"),
    "ADI": ("vinculante e erga omnes para Judiciário e administração pública", "CF, art. 102, § 2º"),
    "ADC": ("vinculante e erga omnes para Judiciário e administração pública", "CF, art. 102, § 2º"),
    "ADPF": ("vinculante e erga omnes para Judiciário e administração pública", "Lei 9.882/1999, art. 10, § 3º"),
    "ADO": ("vinculante para os poderes e órgãos destinatários", "CF, art. 103, § 2º"),
    "Parecer": ("vincula a administração federal quando aprovado pelo Presidente da República e publicado",
                "LC 73/1993, art. 40, § 1º"),
    "Tema": ("vinculante para o Judiciário (repercussão geral / repetitivo); o INSS aplica por ato próprio",
             "CPC, art. 927, III"),
    "Enunciado": ("vincula os órgãos julgadores do CRPS (recurso administrativo)", "Regimento Interno do CRPS"),
    "ACP": ("cumprimento obrigatório pelo INSS nos limites da decisão", "decisão judicial (Livro XII)"),
    "Súmula": ("persuasiva (orienta, não vincula) — salvo súmula da AGU, que vincula a advocacia pública federal",
               "CPC, art. 927, IV; LC 73/1993, art. 43"),
}


def _garantir_norma(g: Graph, nid: str, tipo: str, numero: str, ano, no_corpus: bool, titulo: str = "",
                    urn: str = "") -> URIRef:
    n = _iri_norma(nid)
    if (n, RDF.type, None) not in g:
        tipo = canon(tipo)
        g.add((n, RDF.type, PREV[CLASSE_TIPO.get(tipo, "Norma")]))
        g.add((n, RDFS.label, Literal(f"{tipo} {numero}/{ano}" if ano else f"{tipo} {numero}", lang="pt")))
        g.add((n, PREV.noCorpus, Literal(no_corpus)))
        if ano:
            g.add((n, PREV.ano, Literal(int(ano))))
        if tipo in NIVEL_HIERARQUICO:
            g.add((n, PREV.nivelHierarquico, Literal(NIVEL_HIERARQUICO[tipo])))
        if tipo in FORCA_VINCULANTE:
            forca, base = FORCA_VINCULANTE[tipo]
            g.add((n, PREV.forcaVinculante, Literal(forca, lang="pt")))
            g.add((n, PREV.fundamentoForca, Literal(base, lang="pt")))
    if titulo:
        g.set((n, DCTERMS.title, Literal(titulo, lang="pt")))
    if urn:
        g.set((n, DCTERMS.identifier, Literal(urn)))
    if no_corpus:
        g.set((n, PREV.noCorpus, Literal(True)))
    return n


def _rotulos_conceitos() -> list[tuple[str, str]]:
    """(rótulo normalizado, id do conceito), rótulos mais longos primeiro (evita casar 'pensão' antes de 'pensão por morte')."""
    pares = [(sem_acento(r.lower()), cid) for cid, d in TAXONOMIA.items() for r in [d["pref"], *d["alt"]]
             if len(r) >= 3]
    return sorted(pares, key=lambda x: -len(x[0]))


def conceitos_do_texto(texto: str) -> set[str]:
    t = sem_acento(texto.lower())
    achados = set()
    for rot, cid in _rotulos_conceitos():
        if re.search(rf"(?<![a-z]){re.escape(rot)}(?![a-z])", t):
            achados.add(cid)
    return achados


def orientativo(tipo: str) -> bool:
    """Guias, manuais e perguntas e respostas: embasam a resposta na busca, mas não são norma."""
    return CLASSE_TIPO.get(canon(tipo or "")) == "MaterialOrientativo"


def construir(chunks: list[Chunk], fontes: list | None = None) -> Graph:
    """Grafo dos normativos. Material orientativo fica de fora (nem nó, nem aresta): só entra no índice de busca."""
    g = Graph()
    esquema(g)
    taxonomia(g)
    fontes = [f for f in fontes or [] if not orientativo(f.tipo)]
    chunks = [c for c in chunks if not orientativo(c.tipo)]
    for f in fontes:  # relações curadas (metadado da fonte): confiança 1.0
        n = _garantir_norma(g, f.norma_id, f.tipo, f.numero, f.ano, True, f.titulo, f.urn)
        for alvo in f.regulamenta or []:
            _relacao(g, n, _iri_norma(alvo), "regulamenta", f"fontes.toml: {f.norma_id} regulamenta {alvo}",
                     "curadoria", 1.0, "data/fontes.toml")
        for alvo in f.disciplina or []:
            _relacao(g, n, _iri_norma(alvo), "disciplina", f"fontes.toml: {f.norma_id} disciplina {alvo}",
                     "curadoria", 1.0, "data/fontes.toml")
        if getattr(f, "revogada_por", ""):  # camada histórica: quem revogou esta norma
            _relacao(g, _iri_norma(f.revogada_por), n, "revoga",
                     f"fontes.toml: {f.revogada_por} revoga {f.norma_id}"
                     + (f" (vigência até {f.vigencia_fim})" if getattr(f, "vigencia_fim", "") else ""),
                     "curadoria", 1.0, "data/fontes.toml")
    for c in chunks:
        n = _garantir_norma(g, c.norma_id, c.tipo, c.numero, c.ano, True)
        alvo = n
        if c.dispositivo_id:
            alvo = _iri_disp(c.dispositivo_id)
            g.add((alvo, RDF.type, PREV.Artigo))
            g.add((alvo, RDFS.label, Literal(c.rotulo(), lang="pt")))
            g.add((n, PREV.temDispositivo, alvo))
            g.add((alvo, PREV.chunk, Literal(c.chunk_id)))
        for nota in c.notas:  # evidência literal de alteração
            m = RX_NOTA.search(nota)
            if not m:
                continue
            tipo_rel = ACAO_REL.get(" ".join(m.group("acao").lower().split()), "cita")
            if canon(m.group("tipo")) in CONTROLE_CONCENTRADO:  # "(Vide ADI 2110)": o STF examinou o dispositivo
                tipo_rel = "examina"
            nid = norma_id_de(m.group("tipo"), m.group("num"), m.group("ano"))
            origem = _garantir_norma(g, nid, m.group("tipo"), m.group("num"), m.group("ano"), False)
            _relacao(g, origem, alvo, tipo_rel, nota, "regex-nota-planalto", 0.95, c.chunk_id)
        for m in RX_CITA.finditer(c.texto):  # menção a outra norma no texto
            nid = norma_id_de(m.group("tipo"), m.group("num"), m.group("ano"))
            if nid == c.norma_id:
                continue
            destino = _garantir_norma(g, nid, m.group("tipo"), m.group("num"), m.group("ano"), False)
            _relacao(g, n, destino, "cita", m.group(0), "regex-citacao", 0.9, c.chunk_id)
        if c.dispositivo_id:
            for cid in conceitos_do_texto(c.texto):  # rótulo SKOS no texto: indício temático, NÃO aresta jurídica
                g.add((alvo, PREV.dispoeSobre, RES[f"conceito/{cid}"]))
    # normas citadas fora do corpus ficam como nós externos (noCorpus=false): mostram a fronteira do acervo
    return g


def salvar(g: Graph, caminho: Path) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(caminho, format="turtle")
    return caminho


def carregar(caminho: Path) -> Graph:
    g = Graph()
    g.parse(caminho, format="turtle")
    return g


# ---------------------------------------------------------------- consultas (SPARQL)
PREFIXOS = """PREFIX prev: <http://previdia.local/ontologia#>
PREFIX res: <http://previdia.local/recurso/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dct: <http://purl.org/dc/terms/>
"""


def relacoes_entre_normas(g: Graph) -> list[dict]:
    """Agrega por norma: quem altera/revoga/inclui dispositivos de quem, quem regulamenta/cita quem."""
    q = PREFIXOS + """
    SELECT ?ol ?tipo ?dl (COUNT(*) AS ?n) WHERE {
      ?r a prev:Relacao ; prev:origem ?o ; prev:destino ?x ; prev:tipoRelacao ?tipo .
      OPTIONAL { ?dn prev:temDispositivo ?x }
      BIND(COALESCE(?dn, ?x) AS ?dd)
      ?o rdfs:label ?ol . ?dd rdfs:label ?dl .
    } GROUP BY ?ol ?tipo ?dl ORDER BY DESC(?n)"""
    return [{"origem": str(r.ol), "tipo": str(r.tipo), "destino": str(r.dl), "n": int(r.n)} for r in g.query(q)]


def historico_dispositivo(g: Graph, dispositivo_id: str) -> list[dict]:
    """Alterações registradas para um artigo, com a evidência literal (base da ferramenta de vigência)."""
    q = PREFIXOS + f"""
    SELECT ?ol ?tipo ?ev ?metodo ?conf WHERE {{
      ?r a prev:Relacao ; prev:destino <{_iri_disp(dispositivo_id)}> ; prev:origem ?o ;
         prev:tipoRelacao ?tipo ; prev:evidencia ?ev ; prev:metodo ?metodo ; prev:confianca ?conf .
      ?o rdfs:label ?ol .
    }}"""
    return [{"norma": str(r.ol), "tipo": str(r.tipo), "evidencia": str(r.ev), "metodo": str(r.metodo),
             "confianca": float(r.conf)} for r in g.query(q)]


def dispositivos_sobre(g: Graph, conceito_id: str, limite: int = 30) -> list[str]:
    q = PREFIXOS + f"""
    SELECT ?l WHERE {{
      ?c skos:broader* <{RES[f"conceito/{conceito_id}"]}> .
      ?d prev:dispoeSobre ?c ; rdfs:label ?l .
    }} LIMIT {limite}"""
    return sorted({str(r.l) for r in g.query(q)})


class Expansor:
    """Acrescenta à consulta os sinônimos SKOS dos conceitos citados na pergunta."""

    def __init__(self):
        self.rotulos = _rotulos_conceitos()

    def termos(self, pergunta: str) -> list[str]:
        extras = []
        for cid in sorted(conceitos_do_texto(pergunta)):  # ordem fixa: o texto da consulta (e o embedding) não varia
            d = TAXONOMIA[cid]
            extras += [d["pref"], *d["alt"]]
        return list(dict.fromkeys(extras))

    def __call__(self, pergunta: str) -> str:
        t = self.termos(pergunta)
        return f"{pergunta} ({'; '.join(t)})" if t else pergunta


def grafo_networkx(g: Graph, so_corpus: bool = False):
    import networkx as nx

    G = nx.MultiDiGraph()
    for r in relacoes_entre_normas(g):
        if r["origem"] == r["destino"]:
            continue
        G.add_edge(r["origem"], r["destino"], tipo=r["tipo"], peso=r["n"])
    if so_corpus:
        rotulos_corpus = {str(l) for n, l in g.subject_objects(RDFS.label)
                          if (n, PREV.noCorpus, Literal(True)) in g}
        G = G.subgraph([n for n in G if n in rotulos_corpus]).copy()
    return G


def desenhar(g: Graph, destino: Path, so_corpus: bool = False, max_nos: int = 25) -> Path | None:
    import math

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import networkx as nx
    from matplotlib.lines import Line2D

    G = grafo_networkx(g, so_corpus)
    if G.number_of_nodes() == 0:
        return None
    grau = dict(G.degree(weight="peso"))
    manter = sorted(grau, key=lambda n: -grau[n])[:max_nos]
    G = G.subgraph(manter).copy()
    cores = {"altera": "#d97706", "revoga": "#dc2626", "inclui": "#2563eb", "regulamenta": "#059669",
             "disciplina": "#7c3aed", "cita": "#9ca3af"}
    cores_no = {"Lei": "#bfdbfe", "Decreto": "#bbf7d0", "Instrução": "#fde68a", "Portaria": "#fbcfe8"}
    # tamanho em escala log e com teto: uma norma muito citada não cobre as outras
    gmax = max(math.log1p(grau[n]) for n in G) or 1
    tam = [350 + 1100 * math.log1p(grau[n]) / gmax for n in G]
    cor_no = [next((c for k, c in cores_no.items() if n.startswith(k)), "#e5e7eb") for n in G]
    pos = nx.kamada_kawai_layout(nx.Graph(G))  # espalha melhor que o spring com poucos nós
    fig, ax = plt.subplots(figsize=(15, 10))
    for tipo, cor in cores.items():
        arestas = [(u, v) for u, v, d in G.edges(data=True) if d["tipo"] == tipo]
        larg = [0.5 + 0.6 * math.log1p(d["peso"]) for u, v, d in G.edges(data=True) if d["tipo"] == tipo]
        if arestas:
            nx.draw_networkx_edges(G, pos, edgelist=arestas, edge_color=cor, width=larg, alpha=0.7, arrows=True,
                                   arrowsize=10, node_size=tam, connectionstyle="arc3,rad=0.08", ax=ax)
    nx.draw_networkx_nodes(G, pos, node_size=tam, node_color=cor_no, edgecolors="#374151", linewidths=0.8, ax=ax)
    nx.draw_networkx_labels(G, pos, font_size=7.5, ax=ax,
                            bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.75})
    presentes = {d["tipo"] for _, _, d in G.edges(data=True)}
    leg = [Line2D([0], [0], color=c, lw=2, label=t) for t, c in cores.items() if t in presentes]
    leg += [Line2D([0], [0], marker="o", color="w", markerfacecolor=c, markeredgecolor="#374151", markersize=9,
                   label=k) for k, c in cores_no.items()]
    ax.legend(handles=leg, title="relação (espessura = nº de dispositivos) · tipo de norma",
              loc="best", fontsize=8, framealpha=0.9)
    ax.set_title("Ontologia: relações entre normas extraídas com evidência literal")
    ax.axis("off")
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(destino, dpi=130)
    plt.close(fig)
    return destino


CORES_RELACAO = {"altera": "#d97706", "revoga": "#dc2626", "inclui": "#2563eb", "regulamenta": "#059669",
                 "disciplina": "#7c3aed", "cita": "#9ca3af"}


def html_interativo(g: Graph, so_corpus: bool = False, max_nos: int = 60, filtro: str = "",
                    altura: str = "600px") -> str | None:
    """Grafo navegável (pyvis/vis-network) das relações entre normas. JS embutido no HTML (cdn_resources=in_line):
    abre sem internet. `filtro` = rótulo de uma norma: mostra só ela e as vizinhas."""
    from pyvis.network import Network

    G = grafo_networkx(g, so_corpus)
    if filtro and filtro in G:
        G = G.subgraph({filtro} | set(G.predecessors(filtro)) | set(G.successors(filtro))).copy()
    if G.number_of_nodes() == 0:
        return None
    grau = dict(G.degree(weight="peso"))
    G = G.subgraph(sorted(grau, key=lambda n: -grau[n])[:max_nos]).copy()
    net = Network(height=altura, width="100%", directed=True, cdn_resources="in_line", notebook=False)
    net.barnes_hut(gravity=-6000, spring_length=160)
    for n in G:
        net.add_node(n, label=n, title=f"{n} · grau ponderado {grau[n]}", size=min(30, 10 + 4 * math.log1p(grau[n])),  # log + teto: hubs com centenas de dispositivos não dominam
                     color="#f59e0b" if n == filtro else "#cbd5e1")
    for u, v, d in G.edges(data=True):
        net.add_edge(u, v, title=f"{d['tipo']} ({d['peso']} dispositivos)", label=d["tipo"],
                     color=CORES_RELACAO.get(d["tipo"], "#9ca3af"), width=0.6 + min(d["peso"], 30) ** 0.5)
    return net.generate_html(notebook=False)
