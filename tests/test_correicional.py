"""Branch correicional: taxonomia de procedimentos, Base de Conhecimento da CGU, DOU e ferramentas."""
from pathlib import Path

from previdia import cgu, dominio, dou, ontologia

FIX = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------- taxonomia: precisão entre procedimentos
def test_procedimentos_nao_se_misturam():
    c = ontologia.conceitos_do_texto
    assert c("qual o prazo do pad?") == {"pad_ordinario"}
    assert c("prazo da sindicância acusatória") == {"sindicancia_acusatoria"}
    assert c("abandono de cargo") == {"abandono_cargo"}   # hipótese do rito sumário: conceito próprio, não sinônimo
    assert c("rito sumário") == {"pad_sumario"}
    assert "ips" in c("instaurar IPS") and "pad_ordinario" not in c("instaurar IPS")
    assert c("a par disso, nada") == set()          # "par" minúsculo é palavra comum
    assert c("instaurar PAR contra a empresa") == {"par"}


def test_expansao_so_com_sinonimos_do_proprio_procedimento():
    t = ontologia.Expansor().termos("sindicância acusatória")
    assert "SINAC" in t and not any(x in t for x in ("PAD", "IPS", "sindicância investigativa"))


def test_quadro_procedimentos_natureza():
    q = {p["id"]: p for p in dominio.procedimentos()}
    assert q["ips"]["natureza"].startswith("investigativo")
    assert q["sindicancia_acusatoria"]["natureza"].startswith("acusatório")
    assert q["par"]["base"] == "Lei 12.846/2013" and "PAR" in q["par"]["siglas"]


def test_taxonomia_na_ontologia_com_classe():
    from rdflib import RDF
    g = ontologia.construir([])
    assert (ontologia.RES["conceito/pad_sumario"], RDF.type, ontologia.PREV.Procedimento) in g
    assert (ontologia.RES["conceito/demissao"], RDF.type, ontologia.PREV.Penalidade) in g


# ---------------------------------------------------------------- Base de Conhecimento da CGU
def _item(titulo, tipo_dc, handle="1/123", data="2020-03", colecao="Instruções", refs=()):
    return cgu.ItemCGU(uuid="u", handle=handle, titulo=titulo, tipo_dc=tipo_dc, data=data, uri="", colecao=colecao,
                       referencias=list(refs), tema="sistema_correicao")


def test_cgu_titulo_para_fonte():
    usados = set()
    f = cgu.para_fonte(_item("Instrução Normativa n. 2, de 30 de maio de 2017 [revogada]", "Instrução Normativa"),
                       usados)
    assert f["norma_id"] == "IN-2-2017" and f["tipo"] == "Instrução Normativa" and f["vigente"] is False
    f = cgu.para_fonte(_item("Parecer n. 00153/2024/CONJUR-CGU/CGU/AGU", "Parecer"), usados)
    assert f["norma_id"] == "PARC-153-2024"  # não "PAR-": PAR é o processo de responsabilização
    f = cgu.para_fonte(_item("Manual de Processo Administrativo Disciplinar [2025]", "Manual", "1/21964"), usados)
    assert f["norma_id"] == "MAN-H21964" and ontologia.orientativo(f["tipo"])
    f = cgu.para_fonte(_item("Lei n. 9.784, de 29 janeiro de 1999", "Lei / Medida Provisória",
                             refs=["http://www.planalto.gov.br/ccivil_03/leis/L9784.htm"]), usados)
    assert f["norma_id"] == "LEI-9784-1999" and "planalto" in f["url"]


def test_cgu_edicoes_anteriores_viram_historico():
    usados = set()
    pares = [(it, cgu.para_fonte(it, usados)) for it in (
        _item("Manual de PAD [versão até 2017]", "Manual", "1/1", "2017-09"),
        _item("Manual de PAD [versão até 2025]", "Manual", "1/2", "2025-11-18"))]
    assert cgu.marcar_edicoes_anteriores(pares) == 1
    assert pares[0][1]["vigente"] is False and pares[0][1]["revogada_por"] == "MAN-H2"
    assert "vigente" not in pares[1][1]


def test_cgu_toml_gerado_e_lido(tmp_path):
    import tomllib
    f = cgu.para_fonte(_item('Nota Técnica n. 93/2024/CGUNE/CRG "assédio"', "Nota Técnica"), set())
    p = cgu.gravar_fontes([f], tmp_path / "fontes_cgu.toml")
    assert tomllib.loads(p.read_text())["norma"][0]["norma_id"] == "NT-93-2024"


# ---------------------------------------------------------------- DOU
def test_dou_interpretar_resultado():
    total, pubs = dou.interpretar((FIX / "dou_resultado.html").read_text(encoding="utf-8"))
    assert total == 85 and len(pubs) == 10
    p = pubs[0]
    assert p.secao == "2" and p.data == "28/11/2025" and p.pagina == 67 and p.jornal == 529
    assert "SEGURO SOCIAL" in p.trecho and p.link.startswith("https://pesquisa.in.gov.br/")


def test_dou_desligado(monkeypatch):
    import dataclasses

    import pytest
    monkeypatch.setattr(dou, "CFG", dataclasses.replace(dou.CFG, dou_busca=False))
    with pytest.raises(dou.DOUDesligado):
        dou.buscar("demissão")


def test_dou_formatar_vazio_sugere_portal():
    r = {"termos": "x", "secao": "2", "ano": 2025, "periodo": "01/01 a 31/12", "publicacoes": [],
         "portal": dou.link_portal("x")}
    assert "in.gov.br" in dou.formatar(r)


# ---------------------------------------------------------------- documentos não normativos
NOTA = """CONTROLADORIA-GERAL DA UNIÃO
NOTA TÉCNICA Nº 93/2024/CGUNE/CRG
1.
ASSUNTO
1.1.
Enquadramento disciplinar do assédio moral.
2.
REFERÊNCIAS
2.1.
Lei nº 8.112, de 1990.
4.
ANÁLISE
4.1.
O assédio moral pode configurar infração. Art. 117. Ao servidor é proibido:
Art. 132. A demissão será aplicada nos seguintes casos:
Art. 116. São deveres do servidor:
4.2.
Conclui-se pelo enquadramento conforme o caso concreto.
"""


def _doc(texto, tipo="Nota Técnica", numero="93", ano=2024):
    return {"norma_id": f"NT-{numero}-{ano}", "documento_id": "x", "tipo": tipo, "numero": numero, "ano": ano,
            "titulo": "Nota Técnica n. 93", "url": "", "tema": [], "paginas": [{"pagina": 1, "texto": texto}]}


def test_nota_tecnica_nao_vira_artigo_e_leva_assunto_e_item():
    from previdia import chunking
    cs = chunking.gerar_chunks([_doc(NOTA)])
    assert cs and all(c.artigo is None for c in cs)          # transcrição de "Art. 132" não é artigo da nota
    assert all("Assunto: Enquadramento disciplinar do assédio moral." in c.hierarquia for c in cs)
    assert cs[0].local.startswith(("item ", "itens ")) and cs[0].rotulo().startswith("Nota Técnica 93/2024, ite")
    assert "Assunto: Enquadramento" in cs[0].texto_indexado


def test_sobreposicao_nunca_corta_palavra():
    from previdia.chunking import _sobreposicao
    t = "O tratamento correcional dos assédios moral e sexual exige apuração cuidadosa"
    s = _sobreposicao(t, 30)
    assert s and t.endswith(s) and t[len(t) - len(s) - 1] in " .\n"


def test_manual_sem_numero_usa_titulo_e_pagina():
    from previdia import chunking
    d = _doc("CAPÍTULO 3 RITO SUMÁRIO\n" + "Texto do manual sobre o rito sumário. " * 40, tipo="Manual",
             numero="H21964", ano=2025)
    d["titulo"] = "Manual de Processo Administrativo Disciplinar [2025]"
    c = chunking.gerar_chunks([d])[0]
    assert c.rotulo() == "Manual de Processo Administrativo Disciplinar [2025], p. 1"


def test_cache_de_embeddings_reaproveita(tmp_path, chunks):
    import numpy as np

    from previdia import pipeline
    from previdia.indice import Buscador

    class Cod:
        nome, chamadas = "falso", []

        def passagens(self, textos, lote=32):
            self.chamadas.append(len(textos))
            return np.ones((len(textos), 4), dtype="float32")

    cod = Cod()
    Buscador(chunks, cod).salvar(tmp_path)
    cod.chamadas.clear()
    novo = chunks[:-1] + [type(chunks[-1])(**{**chunks[-1].__dict__, "texto_indexado": "texto novo"})]
    v = pipeline.vetores_com_cache(cod, novo, [tmp_path])
    assert v.shape == (len(novo), 4) and cod.chamadas == [1]   # só o trecho alterado foi recalculado


# ---------------------------------------------------------------- formatos: ementário, perguntas, sumário
EMENTARIO = """2.1. AUTORIDADE COMPETENTE
2.1.1. Definição da autoridade competente
no regimento interno
Nota Técnica nº 1766/2020/CGUNE/CRG • aprovada pelo Corregedor-Geral da União em 20/07/2020.
4.1 A competência para instaurar é definida no regimento interno do órgão. """ + "Texto da nota. " * 20 + """
Conclusões acerca da matéria: a autoridade é a do regimento.
2.1.2. Delegação de competência para julgar
Nota Técnica nº 2000/2021/CGUNE/CRG • aprovada em 2021.
4.8. A competência para julgar pode ser delegada. """ + "Mais texto. " * 20 + """
2.18. INVESTIGAÇÃO PRELIMINAR SUMÁRIA
2.18.1. Vantagens da IPS
Nota Técnica nº 779/2025/CGUNE/DICOR/CRG • aprovada em 2025.
A IPS é procedimento investigativo célere. """ + "Detalhe. " * 20


def test_ementario_uma_entrada_por_trecho_com_nota_de_origem():
    from previdia import chunking
    d = _doc(EMENTARIO, tipo="Ementário", numero="H23336", ano=2026)
    d["titulo"] = "Ementário de Notas Técnicas [3ª edição]"
    cs = chunking.gerar_chunks([d])
    assert [c.local for c in cs] == ["entrada 2.1.1 (Nota Técnica nº 1766/2020/CGUNE/CRG)",
                                     "entrada 2.1.2 (Nota Técnica nº 2000/2021/CGUNE/CRG)",
                                     "entrada 2.18.1 (Nota Técnica nº 779/2025/CGUNE/DICOR/CRG)"]
    assert cs[0].hierarquia.startswith("2.1. AUTORIDADE COMPETENTE > 2.1.1 Definição da autoridade competente no regimento")
    assert cs[1].hierarquia.startswith("2.1. AUTORIDADE COMPETENTE")   # "4.8. A competência..." não vira seção
    assert cs[2].hierarquia.startswith("2.18. INVESTIGAÇÃO PRELIMINAR SUMÁRIA")


def test_perguntas_e_respostas_em_formato_livre():
    from previdia import chunking
    t = ("Perguntas frequentes\n1. Quem pode instaurar a IPS?\nA autoridade competente da unidade correcional.\n"
         "2. Qual o prazo da sindicância acusatória?\nTrinta dias, prorrogáveis por igual período.\n"
         "3. O TAC pode ser celebrado em caso de demissão?\nNão; o TAC é para infrações de menor potencial.\n")
    cs = chunking.gerar_chunks([_doc(t, tipo="Perguntas e Respostas", numero="H1", ano=2024)])
    assert [c.local for c in cs] == ["pergunta 1", "pergunta 2", "pergunta 3"]
    assert cs[1].texto.startswith("Qual o prazo da sindicância acusatória?") and "Trinta dias" in cs[1].texto


def test_pagina_de_sumario_sai_da_busca():
    from previdia import chunking
    sumario = "\n".join(f"2.{i}. Título do tópico {i}\n{10 + i}" for i in range(1, 12))
    assert chunking.eh_sumario(sumario)
    assert not chunking.eh_sumario("1.\nASSUNTO\n1.1.\nEnquadramento do assédio moral no serviço público.")


def test_reclassificacao_renomeia_pasta_sem_baixar(tmp_path):
    import json
    antigo = tmp_path / "MAN-H23336" / "documentos"
    antigo.mkdir(parents=True)
    (antigo / "MAN-H23336__H23336_1.json").write_text(json.dumps(
        {"norma_id": "MAN-H23336", "documento_id": "MAN-H23336__H23336_1"}))
    feitos = cgu.migrar_ids([{"norma_id": "EMT-H23336"}], tmp_path)
    assert feitos == [("MAN-H23336", "EMT-H23336")]
    doc = json.loads((tmp_path / "EMT-H23336/documentos/EMT-H23336__H23336_1.json").read_text())
    assert doc["norma_id"] == "EMT-H23336" and doc["documento_id"] == "EMT-H23336__H23336_1"


def test_coletanea_fica_fora_da_busca():
    f = cgu.para_fonte(_item("Coletânea de Legislação [versão atualizada até outubro de 2019]", "Coletânea", "1/7142"),
                       set())
    assert f["tipo"] == "Coletânea" and f["vigente"] is False and ontologia.orientativo("Coletânea")


def test_traco_separador_nao_vira_sufixo_de_artigo():
    """Código Penal: 'Art. 312 - Apropriar-se ...' é o art. 312 (antes virava '312-A'); '313-A.' continua 313-A."""
    from previdia import chunking
    t = ("Art. 312 - Apropriar-se o funcionário público de dinheiro.\nPena - reclusão.\n"
         "Art. 313-A. Inserir ou facilitar a inserção de dados falsos.\n"
         "Art. 5º - A lei penal aplica-se ao crime cometido no território.\n"
         "Art. 2º-A. Texto do artigo acrescido.\n")
    d = {**_doc(t, tipo="Decreto-Lei", numero="2.848", ano=1940), "norma_id": "DL-2848-1940"}
    assert [c.artigo for c in chunking.gerar_chunks([d]) if c.artigo] == ["312", "313-A", "5", "2-A"]


def test_dou_buscar_anos_um_por_ano(monkeypatch):
    import pytest

    import previdia.corpus as corpus
    feitos = []

    def falso(termos, secao, ano, inicio, fim, sessao=None):
        feitos.append((ano, inicio, fim))
        return {"ano": ano, "total": 12, "publicacoes": [{"n": i} for i in range(12)]}

    monkeypatch.setattr(dou, "buscar", falso)
    monkeypatch.setattr(corpus, "sessao_http", lambda: object())
    r = dou.buscar_anos("demissão", [2023, 2025, 2024, 2024], "2", max_por_ano=5, inicio="01/03", fim="30/06")
    assert [a["ano"] for a in r] == [2025, 2024, 2023]          # sem repetição, do mais recente ao mais antigo
    assert all(len(a["publicacoes"]) == 5 and a["total"] == 12 for a in r)
    assert feitos[0] == (2025, "01/03", "30/06")                 # o período DD/MM vale para cada ano
    with pytest.raises(ValueError):
        dou.buscar_anos("x", list(range(2000, 2000 + dou.MAX_ANOS + 1)))
