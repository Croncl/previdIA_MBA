"""Formato do Portal IN do INSS (IN 128 e Livros das Normas Procedimentais) e downloads (navegador / PDF)."""
from previdia import chunking, corpus, ontologia
from previdia.limpeza import separar_notas

NOTA_IN = "(alterado pela Instrução Normativa PRES/INSS nº 170, de 4 de Julho de 2024)"


def _doc(texto):
    return {"norma_id": "PCONJ-94-2024", "documento_id": "PCONJ-94-2024__t", "tipo": "Portaria Conjunta",
            "numero": "94", "ano": 2024, "titulo": "Livro XII", "url": "", "tema": [],
            "paginas": [{"pagina": 1, "texto": texto}]}


TEXTO_LIVRO = """PORTARIA CONJUNTA DIRBEN/PFE/INSS Nº 94, DE 03 DE JUNHO DE 2024
Art. 1º Fica aprovado o Livro XII das Normas Procedimentais em Matéria de Benefícios.
Art. 2º Ficam revogados os normativos anteriores sobre o cumprimento de ações civis públicas.
CAPÍTULO I
DAS DISPOSIÇÕES GERAIS
Art. 3º Esta Portaria entra em vigor na data de sua publicação.
LIVRO XII
DO CUMPRIMENTO DAS AÇÕES CIVIS PÚBLICAS
Seção I
Ação Civil Pública nº 0004485-40.2016.4.01.3000 AC - SUSPENSA
Assunto: Pensão mensal vitalícia de seringueiro (soldado da borracha). Determinação judicial para afastar a
incidência do § 2º do art. 3º da Portaria, com efeitos para os requerimentos feitos no Estado do Acre.
Seção II
Ação Civil Pública nº 5043552-05.2015.4.04.7000/PR - VIGENTE
Assunto: Emissão de Certidão de Tempo de Contribuição com tempo especial aos professores da UFPR, para
períodos anteriores a 12 de dezembro de 1990, conforme a decisão transitada em julgado.
"""


def test_texto_fora_de_artigo_vira_anexo_com_hierarquia():
    cs = chunking.gerar_chunks([_doc(TEXTO_LIVRO)])
    anexos = [c for c in cs if c.estrategia == "anexo"]
    assert len(anexos) == 2
    assert "soldado da borracha" in anexos[0].texto and "Seção I" in anexos[0].hierarquia
    assert "Livro XII" in anexos[1].hierarquia and "UFPR" in anexos[1].texto
    assert len({c.chunk_id for c in cs}) == len(cs)


def test_titulo_comum_entre_artigos_nao_gera_anexo():
    cs = chunking.gerar_chunks([_doc(TEXTO_LIVRO.split("LIVRO XII")[0])])
    assert not [c for c in cs if c.estrategia == "anexo"]
    assert [c.artigo for c in cs if c.artigo] == ["1", "2", "3"]


def test_nota_do_portal_in_sai_do_texto_e_vira_aresta():
    limpo, notas = separar_notas(f"Art. 1º Esta Instrução Normativa disciplina as regras. {NOTA_IN}")
    assert notas == [NOTA_IN] and "alterado" not in limpo
    m = ontologia.RX_NOTA.search(NOTA_IN)
    assert ontologia.ACAO_REL[m.group("acao").lower()] == "altera"
    assert ontologia.norma_id_de(m.group("tipo"), m.group("num"), m.group("ano")) == "IN-170-2024"
    m = ontologia.RX_NOTA.search("(revogado pela Portaria Conjunta DIRBEN/PFE/INSS nº 94, de 3 de junho de 2024)")
    assert ontologia.norma_id_de(m.group("tipo"), m.group("num"), m.group("ano")) == "PCONJ-94-2024"


def test_html_do_portal_remove_redacao_antiga(tmp_path):
    arq = tmp_path / "in.htm"
    arq.write_text(f"""<html><body><p id="1"><del> Art. 1º Disciplinar as regras antigas. </del> {NOTA_IN}
        <br><a href="/in">Art. 1º</a> Esta Instrução Normativa disciplina as regras atuais.</p></body></html>""",
                   encoding="utf-8")
    pags, meta = corpus.extrair_html(arq)
    assert meta["trechos_revogados_removidos"] == 1
    assert "antigas" not in pags[0]["texto"] and "Art. 1º Esta Instrução" in pags[0]["texto"]


def test_baixar_com_navegador_e_pdf_por_content_type(tmp_path, monkeypatch):
    monkeypatch.setattr(corpus, "baixar_renderizado", lambda url, **k: "<html><p>Art. 1º Renderizado.</p></html>")
    f = corpus.Fonte("IN-128-2022", "Instrução Normativa", "128", 2022, "IN", url="https://portalin.inss.gov.br/in",
                     navegador=True)
    assert corpus.baixar(f, tmp_path).name == "IN-128-2022.htm"

    class Resp:
        content, headers = b"%PDF-1.7", {"content-type": "application/pdf"}

        def raise_for_status(self):
            pass

    monkeypatch.setattr(corpus, "sessao_http", lambda: type("S", (), {"get": lambda self, *a, **k: Resp()})())
    f = corpus.Fonte("PCONJ-34-2025", "Portaria Conjunta", "34", 2025, "BPC",
                     url="https://www.gov.br/inss/x/ptcj34mds-inss.pdf/view")
    assert corpus.baixar(f, tmp_path).suffix == ".pdf"


def test_fontes_toml_valido():
    fontes = corpus.carregar_fontes()
    ids = [f.norma_id for f in fontes]
    assert len(ids) == len(set(ids))
    # branch correicional: núcleo que prevalece (Lei 8.112, Lei 9.784, CP, Lei 12.846 + IN 128, Dec 3.048, Lei 8.213)
    assert {"IN-128-2022", "DEC-3048-1999", "LEI-8213-1991", "LEI-8112-1990", "LEI-9784-1999", "DL-2848-1940",
            "LEI-12846-2013", "DEC-11129-2022"} <= set(ids)
    assert all(f.url or f.obs or f.dou for f in fontes)


def test_frase_quebrada_com_secao_nao_corta_artigo():
    texto = ("Art. 1º Texto inicial da norma de teste.\nArt. 2º Texto do segundo artigo de teste.\n"
             "Art. 44. A aposentadoria por invalidez consiste numa renda mensal, observado o disposto na\n"
             "Seção III, especialmente no art. 33 desta Lei.\n"
             "§ 2º Quando o acidentado estiver em gozo de auxílio, o valor será igual ao do auxílio.\n"
             "Seção Única\nDas disposições finais\nArt. 45. Fim.\n")
    cs = chunking.gerar_chunks([_doc(texto)])
    art44 = next(c for c in cs if c.artigo == "44")
    assert "§ 2º Quando o acidentado" in art44.texto
    assert next(c for c in cs if c.artigo == "45").hierarquia.startswith("Seção Única")


def test_artigo_colado_no_titulo_do_pdf():
    texto = ("Art. 1º Objeto da portaria de teste.\nCAPÍTULO I\nDAS ETAPAS DE OPERACIONALIZAÇÃO DO BPC Art. 2º "
             "Constituem etapas:\nI - requerimento;\nArt. 3º Outra regra de teste.\n")
    cs = chunking.gerar_chunks([_doc(texto)])
    assert [c.artigo for c in cs if c.artigo] == ["1", "2", "3"]
    assert not [c for c in cs if c.estrategia == "anexo"]


def test_peso_por_tipo_reordena_lei_antes_de_portaria(chunks):
    from dataclasses import replace

    from previdia.embeddings import CodificadorLSA
    from previdia.indice import Buscador

    lei = chunks[2]
    portaria = replace(lei, chunk_id=lei.chunk_id + "-port", tipo="Portaria", norma_id="PORT-1-2022")
    b = Buscador([portaria, lei] + chunks[3:], CodificadorLSA())
    sem = [r.chunk.tipo for r in b.buscar(lei.texto[:80], 2, expandir=False)]
    b.pesos_tipo = {"Portaria": 0.5}
    com = [r.chunk.tipo for r in b.buscar(lei.texto[:80], 2, expandir=False)]
    assert com[0] == lei.tipo and "Portaria" in sem


PAGINA_DOU = """Documento assinado digitalmente conforme MP nº 2.200-2 de 24/08/2001,
que institui a Infraestrutura de Chaves Públicas Brasileira - ICP-Brasil.
Este documento pode ser verificado no endereço eletrônico
http://www.in.gov.br/autenticidade.html, pelo código 05152025080700017
17
Nº 148, quinta-feira, 7 de agosto de 2025
ISSN 1677-7042
Seção 1
PORTARIA MDS Nº 1.100, DE 1º DE AGOSTO DE 2025
Art. 1º Ato anterior, que não interessa.
PORTARIA CONJUNTA MDS/MPS/INSS Nº 33, DE 5 DE AGOSTO DE 2025
Estabelece diretrizes para a reavaliação.
Art. 1º Ficam estabelecidas as diretrizes da reavaliação biopsicossocial.
Art. 2º A reavaliação será feita em duas etapas, observado o disposto
"""
PAGINA_DOU_2 = """Documento assinado digitalmente conforme MP nº 2.200-2 de 24/08/2001,
http://www.in.gov.br/autenticidade.html, pelo código 05152025080700018
18
Nº 148, quinta-feira, 7 de agosto de 2025
ISSN 1677-7042
Seção 1
no Regulamento anexo ao Decreto nº 6.214, de 2007.
Art. 3º Esta Portaria entra em vigor na data de sua publicação.
FULANO DE TAL
Ministro de Estado
Ministério do Desenvolvimento,
SECRETARIA DE DESENVOLVIMENTO INDUSTRIAL
PORTARIA SDI Nº 7, DE 6 DE AGOSTO DE 2025
Art. 1º Outro ato.
"""


def test_recorte_do_ato_no_dou_atravessa_paginas():
    ato = corpus.recortar_ato_dou(PAGINA_DOU + PAGINA_DOU_2, "PORTARIA CONJUNTA MDS/MPS/INSS Nº 33")
    assert ato.startswith("PORTARIA CONJUNTA MDS/MPS/INSS Nº 33") and ato.endswith("Ministro de Estado")
    assert "Ato anterior" not in ato and "Outro ato" not in ato and "SECRETARIA" not in ato
    assert "ISSN" not in ato and "observado o disposto\nno Regulamento" in ato


def test_baixar_dou_por_paginas(tmp_path, monkeypatch):
    import fitz

    def pdf(texto):
        doc = fitz.open()
        doc.new_page().insert_text((40, 40), texto, fontsize=6)
        return doc.tobytes()

    paginas = {17: pdf(PAGINA_DOU), 18: pdf(PAGINA_DOU_2)}
    pedidas = []
    monkeypatch.setattr(corpus, "_pdf_pagina_dou", lambda data, pag, jornal=515: pedidas.append(pag) or paginas[pag])
    f = corpus.Fonte("PCONJ-33-2025", "Portaria Conjunta", "33", 2025, "BPC", url="",
                     dou={"data": "07/08/2025", "paginas": [17, 18], "ancora": "PORTARIA CONJUNTA MDS/MPS/INSS Nº 33"})
    arq = corpus.baixar(f, tmp_path)
    assert arq.suffix == ".txt" and pedidas == [17, 18]
    txt = arq.read_text(encoding="utf-8")
    assert "Art. 3º Esta Portaria entra em vigor" in txt and "PORTARIA SDI" not in txt


def test_limite_por_norma_abre_espaco_para_outras(chunks):
    from previdia.embeddings import CodificadorLSA
    from previdia.indice import Buscador

    b = Buscador(list(chunks), CodificadorLSA())
    q = chunks[2].texto[:80]
    b.max_por_norma = 1
    res = b.buscar(q, 3, expandir=False)
    assert len(res) == 3  # completa com o resto quando só há uma norma no corpus de teste
    assert res[0].chunk.chunk_id == Buscador(list(chunks), b.cod, b.vetores).buscar(q, 1, expandir=False)[0].chunk.chunk_id



def test_com_retry_repete_com_espera_crescente_e_desiste():
    esperas, chamadas = [], []

    def falha_duas_vezes():
        chamadas.append(1)
        if len(chamadas) < 3:
            raise ConnectionError("rede caiu")
        return "ok"

    assert corpus.com_retry(falha_duas_vezes, descricao="t", tentativas=4, espera=5, dormir=esperas.append) == "ok"
    assert len(chamadas) == 3 and len(esperas) == 2 and 4 <= esperas[0] <= 6 and 8 <= esperas[1] <= 12
    import pytest
    with pytest.raises(TimeoutError):
        corpus.com_retry(lambda: (_ for _ in ()).throw(TimeoutError("x")), descricao="t", tentativas=3,
                         espera=1, dormir=esperas.append)


def test_com_retry_nao_repete_erro_permanente():
    import pytest
    chamadas = []

    def captcha():
        chamadas.append(1)
        raise corpus.ErroPermanente("captcha")

    with pytest.raises(corpus.ErroPermanente):
        corpus.com_retry(captcha, descricao="t", tentativas=5, espera=0, dormir=lambda t: None)
    assert len(chamadas) == 1


def test_baixar_tenta_de_novo_quando_a_rede_falha(tmp_path, monkeypatch):
    class Resp:
        content, headers = b"<html><p>Art. 1. ok</p></html>", {"content-type": "text/html"}

        def raise_for_status(self):
            pass

    falhas = [ConnectionError("reset"), TimeoutError("lento")]

    def get(self, *a, **k):
        if falhas:
            raise falhas.pop(0)
        return Resp()

    monkeypatch.setattr(corpus, "sessao_http", lambda: type("S", (), {"get": get})())
    monkeypatch.setattr(corpus.time, "sleep", lambda t: None)
    f = corpus.Fonte("LEI-1-2000", "Lei", "1", 2000, "t", url="https://www.planalto.gov.br/x.htm")
    assert corpus.baixar(f, tmp_path, tentativas=3).name == "LEI-1-2000.htm" and not falhas


def test_artigo_longo_ganha_sumario_com_todos_os_incisos():
    incisos = ["como empregado", "como empregado doméstico", "como contribuinte individual",
               "como trabalhador avulso", "como segurado especial"]
    corpo = "\n".join(f"{r} - {t}: " + "texto longo de detalhamento do inciso. " * 12
                      for r, t in zip(["I", "II", "V", "VI", "VII"], incisos))
    texto = ("Art. 1º Primeiro.\nArt. 2º Segundo artigo da norma.\n"
             f"Art. 11. São segurados obrigatórios da Previdência Social as seguintes pessoas físicas:\n{corpo}\n"
             "Art. 12. Fim.\n")
    cs = chunking.gerar_chunks([_doc(texto)])
    partes = [c for c in cs if c.artigo == "11" and c.estrategia == "artigo"]
    sumario = [c for c in cs if c.artigo == "11" and c.estrategia == "sumario"]
    assert len(partes) > 1 and len(sumario) == 1
    assert all(t in sumario[0].texto for t in incisos) and sumario[0].texto.startswith("Art. 11. São segurados")
    assert len({c.chunk_id for c in cs}) == len(cs)
    assert not [c for c in cs if c.artigo == "2" and c.estrategia == "sumario"]  # curto: sem sumário


def test_limite_por_artigo_nao_repete_partes_do_mesmo_artigo():
    incisos = "\n".join(f"{r} - como categoria {r}: " + "detalhamento extenso do inciso de teste. " * 14
                        for r in ["I", "II", "III", "IV", "V"])
    texto = (f"Art. 1º Primeiro artigo de teste.\nArt. 2º Segundo artigo de teste.\n"
             f"Art. 11. São segurados obrigatórios as seguintes categorias:\n{incisos}\nArt. 12. Fim de teste.\n")
    from previdia.embeddings import CodificadorLSA
    from previdia.indice import Buscador
    cs = chunking.gerar_chunks([_doc(texto)])
    b = Buscador(cs, CodificadorLSA())
    q = "detalhamento extenso do inciso de teste categoria"
    sem = [r.chunk.dispositivo_id for r in b.buscar(q, 3, expandir=False)]
    b.max_por_artigo = 1
    com = [r.chunk.dispositivo_id for r in b.buscar(q, 3, expandir=False)]
    assert sem.count(sem[0]) > 1 and len(set(com)) == 3


def test_texto_riscado_por_css_do_planalto_sai(tmp_path):
    arq = tmp_path / "lei.htm"
    arq.write_text("""<html><body>
<p>§ 3º Observados os demais critérios, terão direito ao benefício a pessoa com renda igual ou inferior a 1/4.
<a>(Redação dada pela Lei nº 14.176, de 2021)</a></p>
<p class="Artart"><span style="color:black; text-decoration:line-through">§ 3o Considera-se incapaz de prover
a manutenção a família cuja renda seja inferior a 1/4 (um quarto) do salário-mínimo.</span></p>
<p><strike>Texto antigo em strike.</strike> Texto vigente.</p>
</body></html>""", encoding="utf-8")
    pags, meta = corpus.extrair_html(arq)
    t = pags[0]["texto"]
    assert "Considera-se incapaz" not in t and "Texto antigo" not in t
    assert "Observados os demais critérios" in t and "Texto vigente" in t
    assert meta["trechos_revogados_removidos"] == 2


def test_documento_de_extrator_antigo_e_reprocessado(tmp_path):
    import json
    base = tmp_path / "normativos"
    orig = base / "LEI-1-2000" / "originais"
    orig.mkdir(parents=True)
    (orig / "LEI-1-2000.htm").write_text("<p>Art. 1º Texto.</p><p><span style='text-decoration: line-through'>"
                                        "velho</span></p>", encoding="utf-8")
    f = corpus.Fonte("LEI-1-2000", "Lei", "1", 2000, "t")
    corpus.ingerir_fonte(f, baixar_se_faltar=False, base=base)
    doc = next((base / "LEI-1-2000" / "documentos").glob("*.json"))
    d = json.loads(doc.read_text(encoding="utf-8"))
    assert d["extrator_versao"] == corpus.EXTRATOR_VERSAO
    d["extrator_versao"] = 1
    d["paginas"] = [{"pagina": 1, "texto": "velho"}]
    doc.write_text(json.dumps(d), encoding="utf-8")
    r = corpus.ingerir_fonte(f, baixar_se_faltar=False, base=base)
    assert r[0]["status"] == "processado"
    assert "velho" not in json.loads(doc.read_text(encoding="utf-8"))["paginas"][0]["texto"]


def test_artigo_inteiro_riscado_mantem_rotulo_e_a_nota_nao_gruda_no_anterior(tmp_path):
    arq = tmp_path / "lei.htm"
    arq.write_text("""<html><body>
<p>Art. 1º Primeiro artigo vigente.</p><p>Art. 2º Segundo artigo vigente.</p>
<p>Art. 28. Constitui receita do Fundo o que a lei define.</p>
<p><span style="text-decoration:line-through">Art. 28-A. Constitui receita do Fundo o produto da alienação de bens.</span>
<a>(Revogado pela Lei nº 13.813, de 2019)</a></p>
<p>Art. 29. Os recursos serão automaticamente repassados.</p>
</body></html>""", encoding="utf-8")
    pags, _ = corpus.extrair_html(arq)
    assert "alienação" not in pags[0]["texto"] and "Art. 28-A." in pags[0]["texto"]
    cs = chunking.gerar_chunks([_doc(pags[0]["texto"])])
    por_art = {c.artigo: c for c in cs}
    assert "28-A" in por_art and "revogado" in por_art["28-A"].texto
    assert any("Revogado" in n for n in por_art["28-A"].notas)
    assert not any("Revogado" in n for n in por_art["28"].notas)


def test_artigo_revogado_e_recriado_fica_so_a_versao_nova(tmp_path):
    arq = tmp_path / "lei.htm"
    arq.write_text("""<html><body><p>Art. 1º Primeiro.</p><p>Art. 2º Segundo artigo.</p><p>Art. 30. Trinta vigente.</p>
<p><strike>Art. 31. Todos os salários-de-contribuição serão ajustados.</strike> (Revogado pela Lei nº 8.880, de 1994)</p>
<p>Art. 31. O valor mensal do auxílio-acidente integra o salário-de-contribuição.</p></body></html>""",
                   encoding="utf-8")
    pags, _ = corpus.extrair_html(arq)
    cs = chunking.gerar_chunks([_doc(pags[0]["texto"])])
    a31 = [c for c in cs if c.artigo == "31"]
    assert len(a31) == 1 and "auxílio-acidente" in a31[0].texto and a31[0].dispositivo_id.endswith("#art31")


def test_varias_redacoes_riscadas_viram_um_so_revogado(tmp_path):
    arq = tmp_path / "lei.htm"
    arq.write_text("""<html><body><p>Art. 1º Primeiro.</p><p>Art. 2º Segundo artigo.</p><p>Art. 37. Trinta e sete vigente.</p>
<p><strike>Art. 38. Redação de 1993 da idade.</strike></p>
<p><strike>Art. 38. Redação de 1998 da idade.</strike> (Revogado pela Lei nº 12.435, de 2011)</p>
<p>Art. 39. Trinta e nove vigente.</p></body></html>""", encoding="utf-8")
    pags, _ = corpus.extrair_html(arq)
    cs = chunking.gerar_chunks([_doc(pags[0]["texto"])])
    a38 = [c for c in cs if c.artigo == "38"]
    assert len(a38) == 1 and a38[0].dispositivo_id.endswith("#art38") and "revogado" in a38[0].texto
    assert any("12.435" in n for n in a38[0].notas)
    assert not any("Revogado" in n for c in cs if c.artigo == "37" for n in c.notas)


def test_alteradora_nao_cria_artigo_falso_com_texto_citado():
    texto = ("LEI Nº 14.176, DE 22 DE JUNHO DE 2021\n"
             "Art. 1º A Lei nº 8.742, de 7 de dezembro de 1993, passa a vigorar com as seguintes alterações:\n"
             "Art. 20. ....................\n§ 3º Observados os demais critérios de elegibilidade, a renda de 1/4.\n"
             "Art. 26-A. Terá direito à concessão do auxílio-inclusão a pessoa com deficiência. (NR)\n"
             "Art. 2º O Poder Executivo regulamentará esta Lei.\nArt. 3º Esta Lei entra em vigor na data da publicação.\n")
    doc = {**_doc(texto), "norma_id": "LEI-14176-2021", "documento_id": "LEI-14176-2021__t", "papel": "alteradora"}
    cs = chunking.gerar_chunks([doc])
    assert sorted({c.artigo for c in cs if c.artigo}) == ["1", "2", "3"]
    art1 = " ".join(c.texto for c in cs if c.artigo == "1")
    assert "auxílio-inclusão" in art1 and "26-A" in art1


def test_alteradora_sem_artigos_cai_em_paragrafos():
    doc = {**_doc("Texto corrido sem artigo nenhum, apenas um parágrafo longo de teste sobre benefícios. " * 5),
           "papel": "alteradora"}
    cs = chunking.gerar_chunks([doc])
    assert cs and all(c.estrategia == "paragrafos" for c in cs)


def test_perguntas_e_respostas_um_trecho_por_questao():
    texto = ("QUESTÃO 1 – Como se comprova a união estável para a pensão por morte?\n"
             "RESPOSTA DIRBEN (2023-06) – Conforme o artigo 16, § 6º-A, do RPS, por início de prova material.\n\n"
             "QUESTÃO 2 – O salário-maternidade é devido na ação trabalhista em curso?\n"
             "RESPOSTA DIRBEN (2023-06) – Não há dispositivo que exija consulta a ações judiciais.\n")
    doc = {**_doc(texto), "norma_id": "FAQ-PENSAOMORTE-2023", "documento_id": "FAQ-PENSAOMORTE-2023__t",
           "tipo": "Perguntas e Respostas", "numero": "PensaoMorte", "ano": 2023}
    cs = chunking.gerar_chunks([doc])
    assert [c.artigo for c in cs] == ["1", "2"] and all(c.estrategia == "pergunta_resposta" for c in cs)
    assert cs[0].rotulo() == "Perguntas e Respostas – PensaoMorte (2023), questão 1"
    assert cs[0].dispositivo_id is None and "artigo 16" in cs[0].texto and len({c.chunk_id for c in cs}) == 2


def test_perguntas_e_respostas_fora_do_grafo():
    texto = ("QUESTÃO 1 – Como se comprova a união estável?\n"
             "RESPOSTA DIRBEN (2023-06) – Conforme a Lei nº 8.213, de 1991, por início de prova material.\n")
    doc = {**_doc(texto), "norma_id": "FAQ-PENSAOMORTE-2023", "documento_id": "FAQ-PENSAOMORTE-2023__t",
           "tipo": "Perguntas e Respostas", "numero": "PensaoMorte", "ano": 2023}
    cs = chunking.gerar_chunks([doc])
    g = ontologia.construir(cs)
    rotulos = {str(r["origem"]) for r in ontologia.relacoes_entre_normas(g)}
    assert cs and not any("FAQ" in str(s) for s in g.subjects()) and not rotulos
