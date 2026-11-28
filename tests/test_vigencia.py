"""Camada histórica: normas revogadas ficam no acervo como referência, fora da busca normal."""
import pytest

from previdia import chunking, corpus, ferramentas, ontologia, vigencia
from previdia.embeddings import CodificadorLSA
from previdia.indice import Buscador
from previdia.rag import RAG

TEXTO = ("Art. 1º O prazo para requerer a revisão administrativa é de dez anos contado do primeiro pagamento.\n"
         "Art. 2º O requerimento será feito nos canais de atendimento do instituto.\n"
         "Art. 3º Esta norma entra em vigor na data de sua publicação.\n")


def _doc(nid, tipo, numero, ano, texto, **extra):
    return {"norma_id": nid, "documento_id": f"{nid}__t", "tipo": tipo, "numero": numero, "ano": ano,
            "titulo": "t", "url": "", "tema": [], "paginas": [{"pagina": 1, "texto": texto}], **extra}


@pytest.fixture
def buscador():
    nova = _doc("IN-128-2022", "Instrução Normativa", "128", 2022, TEXTO)
    antiga = _doc("IN-77-2015", "Instrução Normativa", "77", 2015, TEXTO.replace("dez anos", "cinco anos"))
    fontes = [corpus.Fonte("IN-77-2015", "Instrução Normativa", "77", 2015, "IN 77", vigente=False,
                           revogada_por="IN-128-2022", vigencia_fim="2022-03-29")]
    docs = vigencia.aplicar_metadados([nova, antiga], fontes)
    return Buscador(chunking.gerar_chunks(docs), CodificadorLSA())


@pytest.mark.parametrize("pergunta,esperado", [
    ("Qual era o prazo de revisão em 2016?", True),
    ("Como era a regra antes da IN 128?", True),
    ("O que dizia a IN 77 sobre revisão?", True),
    ("Qual a redação anterior do artigo?", True),
    ("Qual o prazo de revisão?", False),
    ("Qual o prazo de revisão em 2024?", False),
    ("Quantas contribuições para aposentadoria por idade?", False),
])
def test_pede_historico(pergunta, esperado):
    assert vigencia.pede_historico(pergunta) is esperado


def test_busca_normal_exclui_revogada_e_historica_inclui(buscador):
    normal = {r.chunk.norma_id for r in buscador.buscar("prazo para requerer a revisão administrativa", 6)}
    assert normal == {"IN-128-2022"}
    hist = {r.chunk.norma_id for r in buscador.buscar("prazo para requerer a revisão administrativa em 2016", 6)}
    assert "IN-77-2015" in hist
    forcado = {r.chunk.norma_id for r in buscador.buscar("prazo para requerer a revisão", 6, historico=True)}
    assert "IN-77-2015" in forcado
    buscador.incluir_revogadas = True
    assert "IN-77-2015" in {r.chunk.norma_id for r in buscador.buscar("prazo para requerer a revisão", 6)}


def test_citacao_de_revogada_leva_aviso(buscador):
    rag = RAG(buscador, llm=None)
    r = rag.responder("revisão administrativa de cinco anos contado do primeiro pagamento", k=3, historico=True)
    assert [f for f in r.fontes if not f["vigente"]], "o trecho só da IN 77 deveria ser a fonte"
    assert "norma revogada pela IN 128/2022" in r.texto_final()
    texto, art = ferramentas.consultar_normas(buscador, "revisão administrativa cinco anos", 4, historico=True)
    assert "[REVOGADA pela IN-128-2022" in texto
    assert any(a["vigente"] is False and a["revogada_por"] == "IN-128-2022" for a in art)
    aviso = vigencia.aviso_revogada({"rotulo": "Instrução Normativa 77/2015, art. 1", "revogada_por": "IN-128-2022",
                                     "vigencia_fim": "2022-03-29"})
    assert "revogada pela IN 128/2022 em 2022-03-29" in aviso and "Referência histórica" in aviso


def test_ontologia_registra_revogacao_curada(buscador):
    f = corpus.Fonte("IN-77-2015", "Instrução Normativa", "77", 2015, "IN 77", vigente=False,
                     revogada_por="IN-128-2022", vigencia_fim="2022-03-29")
    g = ontologia.construir(buscador.chunks, [f])
    rel = [r for r in ontologia.relacoes_entre_normas(g) if r["tipo"] == "revoga"]
    assert any("77" in r["destino"] and "128" in r["origem"] for r in rel)


def test_vigente_em():
    assert vigencia.vigente_em("2015-01-22", "2022-03-29", __import__("datetime").date(2016, 5, 1))
    assert not vigencia.vigente_em("2015-01-22", "2022-03-29", __import__("datetime").date(2023, 1, 1))


def test_bm25_dos_vigentes_nao_muda_com_revogadas_no_acervo():
    vig = chunking.gerar_chunks([_doc("IN-128-2022", "Instrução Normativa", "128", 2022, TEXTO)])
    rev = chunking.gerar_chunks(vigencia.aplicar_metadados(
        [_doc("IN-77-2015", "Instrução Normativa", "77", 2015, TEXTO * 3)],
        [corpus.Fonte("IN-77-2015", "Instrução Normativa", "77", 2015, "t", vigente=False)]))
    so = Buscador(vig, CodificadorLSA()).lexical("prazo revisão administrativa", 5)
    com = Buscador(vig + rev, CodificadorLSA()).lexical("prazo revisão administrativa", 5, so_vigentes=True)
    assert [(i, round(s, 6)) for i, s in so] == [(i, round(s, 6)) for i, s in com]


def test_citar_norma_revogada_pelo_numero_liga_o_historico():
    nova = _doc("PORT-900-2022", "Portaria", "900", 2022, TEXTO)
    antiga = _doc("PORT-5-2001", "Portaria", "5", 2001, TEXTO.replace("dez anos", "cinco anos"))
    docs = vigencia.aplicar_metadados([nova, antiga], [corpus.Fonte("PORT-5-2001", "Portaria", "5", 2001, "t",
                                                                    vigente=False, revogada_por="PORT-900-2022")])
    b = Buscador(chunking.gerar_chunks(docs), CodificadorLSA())
    assert not vigencia.pede_historico("O que diz a Portaria 5 sobre revisão?")  # o regex não conhece a 5...
    assert "PORT-5-2001" in {r.chunk.norma_id for r in b.buscar("O que diz a Portaria 5 sobre revisão?", 6)}
    assert "PORT-5-2001" not in {r.chunk.norma_id for r in b.buscar("prazo de revisão administrativa", 6)}


def test_aviso_de_chave_faltando_no_env(tmp_path):
    from previdia.config import chaves_faltando
    (tmp_path / ".env").write_text("A=1\n# B=2\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("A=1\nB=2\nC=3\n", encoding="utf-8")
    assert chaves_faltando(tmp_path / ".env", tmp_path / ".env.example") == ["B", "C"]


def test_dispositivo_revogado_fica_na_camada_historica():
    texto = ("Art. 1º Primeiro artigo vigente da norma de teste.\nArt. 2º Segundo artigo vigente.\n"
             "Art. 3º Terceiro.\nArt. 4º.\n(Revogado pela Lei nº 1.234, de 2001)\nArt. 5º Quinto vigente.\n")
    cs = chunking.gerar_chunks([_doc("LEI-9-2000", "Lei", "9", 2000, texto)])
    a4 = next(c for c in cs if c.artigo == "4")
    assert a4.vigente is False and "revogado" in a4.texto
    b = Buscador(cs, CodificadorLSA())
    assert "4" not in {r.chunk.artigo for r in b.buscar("artigo quarto", 6)}
    assert "4" in {r.chunk.artigo for r in b.buscar("o art. 4 foi revogado?", 6)}
    assert "dispositivo revogado" in vigencia.aviso_revogada({"rotulo": "Lei 9/2000, art. 4"})


def test_ontologia_registra_nivel_hierarquico():
    from rdflib import Literal
    cs = chunking.gerar_chunks([_doc("IN-128-2022", "Instrução Normativa", "128", 2022, TEXTO),
                                _doc("LEI-8213-1991", "Lei", "8.213", 1991, TEXTO)])
    g = ontologia.construir(cs)
    assert (ontologia.RES["norma/IN-128-2022"], ontologia.PREV.nivelHierarquico, Literal(4)) in g
    assert (ontologia.RES["norma/LEI-8213-1991"], ontologia.PREV.nivelHierarquico, Literal(2)) in g


def test_alteradora_rebaixada_exceto_quando_citada():
    base = _doc("LEI-8742-1993", "Lei", "8.742", 1993, TEXTO)
    alt = _doc("LEI-14176-2021", "Lei", "14.176", 2021, TEXTO, papel="alteradora")
    b = Buscador(chunking.gerar_chunks([base, alt]), CodificadorLSA())
    b.peso_alteradora = 0.2
    assert b.buscar("prazo para requerer a revisão administrativa", 1)[0].chunk.norma_id == "LEI-8742-1993"
    assert b.buscar("o que diz a Lei 14.176 sobre o prazo de revisão administrativa", 1)[0].chunk.norma_id == \
        "LEI-14176-2021"


def test_fontes_interpretativas_e_atos_internos_na_ontologia():
    from rdflib import Literal
    assert ontologia.NIVEL_HIERARQUICO["Nota Técnica"] == 6 > ontologia.NIVEL_HIERARQUICO["Portaria"]
    assert "Súmula Vinculante" not in ontologia.NIVEL_HIERARQUICO  # fonte interpretativa: fora da pirâmide
    m = ontologia.RX_NOTA.search("(Vide ADPF 662)")
    assert m and ontologia.norma_id_de(m.group("tipo"), m.group("num"), m.group("ano")) == "ADPF-662"
    texto = "Art. 1º Primeiro.\nArt. 2º Segundo.\nArt. 3º O critério é 1/4 do salário-mínimo. (Vide ADPF 662)\n"
    g = ontologia.construir(chunking.gerar_chunks([_doc("LEI-8742-1993", "Lei", "8.742", 1993, texto)]))
    adpf = ontologia.RES["norma/ADPF-662"]
    assert (adpf, ontologia.RDF.type, ontologia.PREV.DecisaoControleConcentrado) in g
    assert "vinculante" in str(g.value(adpf, ontologia.PREV.forcaVinculante))
    assert str(g.value(adpf, ontologia.PREV.fundamentoForca)).startswith("Lei 9.882/1999")
    assert any(r["tipo"] == "examina" and "ADPF" in r["origem"] for r in ontologia.relacoes_entre_normas(g))
    assert ontologia.RX_NOTA.search("( Vide ADPF 662)")


def test_infralegal_abaixo_da_lei_e_sem_desconto_quando_citado():
    from previdia.config import CFG
    lei = _doc("LEI-8213-1991", "Lei", "8.213", 1991, TEXTO)
    nt = _doc("NT-45-2023", "Nota Técnica", "45", 2023, TEXTO)
    b = Buscador(chunking.gerar_chunks([lei, nt]), CodificadorLSA())
    b.pesos_tipo = CFG.pesos_tipo
    assert CFG.pesos_tipo["Nota Técnica"] < CFG.pesos_tipo["Portaria"] < CFG.pesos_tipo["Instrução Normativa"] < 1
    assert b.buscar("prazo para requerer a revisão administrativa", 1)[0].chunk.norma_id == "LEI-8213-1991"
    assert b.buscar("segundo a Nota Técnica 45, qual o prazo para requerer a revisão", 1)[0].chunk.norma_id == \
        "NT-45-2023"
    from previdia.indice import referencias
    sum340 = _doc("SUM-STJ-340-2007", "Súmula", "340", 2007, TEXTO)
    l340 = _doc("LEI-340-1990", "Lei", "340", 1990, TEXTO)
    cs = chunking.gerar_chunks([sum340, l340])
    assert referencias("o que diz a Súmula 340?", cs)[0] == {"SUM-STJ-340-2007"}
    assert referencias("o que diz a Lei 340?", cs)[0] == {"LEI-340-1990"}


def test_apelido_de_norma_e_pergunta_de_vigencia():
    from previdia.indice import referencias
    cs = chunking.gerar_chunks([_doc("LEI-8742-1993", "Lei", "8.742", 1993, TEXTO),
                                _doc("LEI-8213-1991", "Lei", "8.213", 1991, TEXTO)])
    assert referencias("o art. 38 da LOAS ainda está em vigor?", cs) == ({"LEI-8742-1993"}, "38")
    assert referencias("Quem tem direito ao BPC/LOAS?", cs)[0] == set()
    assert vigencia.pede_historico("O art. 38 da LOAS ainda está em vigor?")
    assert vigencia.pede_historico("esse artigo ainda vale?") and not vigencia.pede_historico("qual a carência?")
    assert not vigencia.pede_historico("qual a regra vigente de carência?")


def test_notas_do_dispositivo_vao_para_o_contexto_do_llm():
    from previdia.rag import contexto
    texto = "Art. 1º Primeiro.\nArt. 2º Segundo.\nArt. 26-A. Terá direito ao auxílio-inclusão. (Incluído pela Lei nº 14.176, de 2021)\n"
    cs = chunking.gerar_chunks([_doc("LEI-8742-1993", "Lei", "8.742", 1993, texto)])
    b = Buscador(cs, CodificadorLSA())
    ctx = contexto([r for r in b.buscar("auxílio-inclusão", 3, expandir=False) if r.chunk.artigo == "26-A"])
    assert "Histórico do dispositivo: (Incluído pela Lei nº 14.176, de 2021)" in ctx
    assert "14.176" not in next(c for c in cs if c.artigo == "26-A").texto_indexado  # fora do embedding


def test_referencia_sem_norma_prefere_lei_e_ordem_estavel():
    lei = _doc("LEI-8213-1991", "Lei", "8.213", 1991, TEXTO)
    port = _doc("PORT-991-2022", "Portaria", "991", 2022, TEXTO)
    cs = chunking.gerar_chunks([port, lei])
    b = Buscador(cs, CodificadorLSA())
    b.pesos_tipo = {"Portaria": 0.8}
    ordem = [b.chunks[i].norma_id for i, _ in b.por_referencia("o que diz o art. 2?")]
    assert ordem[0] == "LEI-8213-1991" and ordem == [b.chunks[i].norma_id for i, _ in b.por_referencia("o art. 2?")]


def test_sinonimos_nao_abafam_termo_raro_no_bm25():
    texto = ("Art. 1º O benefício de prestação continuada BPC LOAS é revisto. O benefício de prestação continuada "
             "BPC LOAS tem regras próprias de revisão.\nArt. 2º A reavaliação pode ser feita por telemedicina.\n"
             "Art. 3º Esta norma entra em vigor na data de sua publicação.\nArt. 4º Revogam-se as disposições.\n")
    b = Buscador(chunking.gerar_chunks([_doc("PCONJ-33-2025", "Portaria Conjunta", "33", 2025, texto)]),
                 CodificadorLSA())
    sinonimos = "benefício de prestação continuada; BPC; LOAS"  # como o Expansor gera (cada um uma vez)
    peso_total = b.lexical("reavaliação por telemedicina", 1, extras=sinonimos, peso_extras=1.0)
    peso_menor = b.lexical("reavaliação por telemedicina", 1, extras=sinonimos)
    assert b.chunks[peso_total[0][0]].artigo == "1"   # comportamento antigo: os sinônimos dominavam
    assert b.chunks[peso_menor[0][0]].artigo == "2"   # agora o termo raro decide
