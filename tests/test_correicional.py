"""Branch correicional: taxonomia de procedimentos, Base de Conhecimento da CGU, DOU e ferramentas."""
from pathlib import Path

from previdia import cgu, dominio, dou, ontologia

FIX = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------- taxonomia: precisão entre procedimentos
def test_procedimentos_nao_se_misturam():
    c = ontologia.conceitos_do_texto
    assert c("qual o prazo do pad?") == {"pad_ordinario"}
    assert c("prazo da sindicância acusatória") == {"sindicancia_acusatoria"}
    assert c("abandono de cargo") == {"pad_sumario"}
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
