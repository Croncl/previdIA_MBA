"""Ingestão incremental: inclui / atualiza / remove uma norma no índice em uso, sem reindexar."""
import tomllib
from pathlib import Path

import pytest

from previdia import corpus, ingestao, ontologia
from previdia.embeddings import CodificadorLSA
from previdia.indice import Buscador

RAIZ = Path(__file__).resolve().parents[1]
PORTARIA = """<html><body>
<p>PORTARIA PRES/INSS Nº 1.380, DE 16 DE NOVEMBRO DE 2021</p>
<p>Art. 1º Para fins de verificação da renda mensal bruta familiar, serão deduzidos os gastos com fraldas,
alimentos especiais e medicamentos do idoso ou da pessoa com deficiência.</p>
<p>Art. 2º Será deduzido o desconto do Centro-Dia quando demonstrada a necessidade do requerente.</p>
<p>Art. 3º Caso o requerente opte pela comprovação de gastos acima da média, será feita média dos recibos.</p>
<p>Art. 4º Esta Portaria entra em vigor na data de sua publicação.</p>
</body></html>"""


@pytest.fixture
def ambiente(tmp_path, chunks):
    b = Buscador(list(chunks), CodificadorLSA(), expansor=ontologia.Expansor())
    g = ontologia.construir(b.chunks)
    arq = tmp_path / "portaria.htm"
    arq.write_text(PORTARIA, encoding="utf-8")
    fonte = ingestao.fonte_de_formulario("port-1380-2021", "Portaria", "1.380", 2021,
                                         "Portaria PRES/INSS nº 1.380/2021 - dedução de gastos no BPC",
                                         tema=["assistencial_bpc"], obs="teste")
    return b, g, fonte, arq, tmp_path / "normativos"


def _ingerir(b, g, fonte, arq, base):
    return ingestao.ingerir(b, fonte, g, arq, base=base, salvar=False, registrar_fonte=False)


def test_inclui_norma_no_mesmo_objeto_e_busca_acha(ambiente):
    b, g, fonte, arq, base = ambiente
    antes, ident = len(b.chunks), id(b)
    r = _ingerir(b, g, fonte, arq, base)
    assert r.acao == "incluida" and r.artigos == 4 and len(b.chunks) == antes + r.trechos
    assert id(b) == ident and b.vetores.shape[0] == len(b.chunks) == b.indice.ntotal
    assert len({c.chunk_id for c in b.chunks}) == len(b.chunks)
    assert b.buscar("dedução de gastos com fraldas e medicamentos", 1)[0].chunk.norma_id == "PORT-1380-2021"
    assert (ontologia.RES["norma/PORT-1380-2021"], None, None) in g  # ontologia trocada no mesmo grafo


def test_reingerir_substitui_e_remover_volta(ambiente):
    b, g, fonte, arq, base = ambiente
    antes = len(b.chunks)
    n = _ingerir(b, g, fonte, arq, base).trechos
    arq.write_text(PORTARIA.replace("<p>Art. 4º", "<p>Art. 4º Nova regra de teste incluída.</p><p>Art. 5º"),
                   encoding="utf-8")
    r = _ingerir(b, g, fonte, arq, base)
    assert r.acao == "atualizada" and r.trechos_removidos == n and r.artigos == 5
    assert sum(c.norma_id == "PORT-1380-2021" for c in b.chunks) == r.trechos
    r = ingestao.remover(b, "PORT-1380-2021", g, salvar=False)
    assert r.trechos_removidos and len(b.chunks) == antes
    with pytest.raises(ValueError):
        ingestao.remover(b, "PORT-1380-2021", g, salvar=False)


def test_previa_nao_mexe_no_indice(ambiente):
    b, g, fonte, arq, base = ambiente
    antes = len(b.chunks)
    r = ingestao.previa(fonte, arq, base=base)
    assert r.acao == "previa" and r.trechos and r.amostra and len(b.chunks) == antes


def test_salvar_e_recarregar_do_disco(ambiente, tmp_path, monkeypatch):
    b, g, fonte, arq, base = ambiente
    pasta = tmp_path / "indice"
    monkeypatch.setattr(ingestao, "CFG", type("C", (), {"dir_indice": pasta, "arq_chunks": tmp_path / "c.jsonl",
                                                        "arq_ontologia": tmp_path / "o.ttl",
                                                        "dir_normativos": base})())
    b.salvar(pasta)
    outro = Buscador.carregar(pasta, b.cod, b.expansor)  # "outro processo" (MCP, Gradio aberto)
    ingestao.ingerir(b, fonte, g, arq, base=base, pasta_indice=pasta, registrar_fonte=False)
    assert len(outro.chunks) < len(b.chunks)
    assert ingestao.recarregar(outro, None, pasta) == len(b.chunks)


def test_registrar_no_toml_acrescenta_uma_vez(tmp_path):
    toml = tmp_path / "fontes.toml"
    toml.write_text((RAIZ / "data/fontes.toml").read_text(encoding="utf-8"), encoding="utf-8")
    f = ingestao.fonte_de_formulario("PORT-1380-2021", "Portaria", "1.380", 2021, 'Título com "aspas"',
                                     dou_data="17/11/2021", dou_paginas="22, 23",
                                     dou_ancora="PORTARIA Nº 1.380", tema=["assistencial_bpc"])
    assert ingestao.registrar_no_toml(f, toml) and not ingestao.registrar_no_toml(f, toml)
    lida = {x.norma_id: x for x in corpus.carregar_fontes(toml)}["PORT-1380-2021"]
    assert lida.dou == {"data": "17/11/2021", "paginas": [22, 23], "ancora": "PORTARIA Nº 1.380"}
    assert lida.titulo == 'Título com "aspas"'
    tomllib.loads(toml.read_text(encoding="utf-8"))


@pytest.mark.parametrize("ruim", ["../etc", "port 1380", "", "A-", "LEI_8213_1991"])
def test_norma_id_invalido(ruim):
    with pytest.raises(ValueError):
        ingestao.validar_id(ruim)


def test_mcp_usa_dados_atuais(ambiente):
    pytest.importorskip("mcp")
    import asyncio

    from previdia import mcp_servidor
    b, g, fonte, arq, base = ambiente
    srv = mcp_servidor.criar_servidor(dados=lambda: (b, g))
    _ingerir(b, g, fonte, arq, base)
    r = asyncio.run(srv.call_tool("consultar_normas", {"consulta": "dedução de gastos com fraldas", "k": 1}))
    conteudo = r.content if hasattr(r, "content") else (r[0] if isinstance(r, tuple) else r)
    assert "1.380" in "".join(getattr(c, "text", str(c)) for c in conteudo)


def test_registrar_no_toml_grava_papel_e_vigencia(tmp_path):
    toml = tmp_path / "fontes.toml"
    toml.write_text("", encoding="utf-8")
    f = corpus.Fonte("LEI-14176-2021", "Lei", "14.176", 2021, "altera a LOAS", url="https://x", papel="alteradora")
    g = corpus.Fonte("IN-45-2010", "Instrução Normativa", "45", 2010, "t", url="https://y", vigente=False,
                     revogada_por="IN-77-2015", vigencia_fim="2015-01-22")
    ingestao.registrar_no_toml(f, toml) and ingestao.registrar_no_toml(g, toml)
    lidas = {x.norma_id: x for x in corpus.carregar_fontes(toml)}
    assert lidas["LEI-14176-2021"].papel == "alteradora" and lidas["LEI-14176-2021"].vigente is True
    assert lidas["IN-45-2010"].vigente is False and lidas["IN-45-2010"].revogada_por == "IN-77-2015"


def test_ingestao_e_remocao_preservam_a_reordenacao(ambiente):
    """A ingestão incremental recria o buscador: a reordenação (cross-encoder) tem de continuar ligada."""
    b, g, fonte, arq, base = ambiente
    marcador = object()
    b.reordenador = type("R", (), {"reordenar": lambda self, p, ordem, *a, **k: ordem, "marca": marcador})()
    _ingerir(b, g, fonte, arq, base)
    assert getattr(b.reordenador, "marca", None) is marcador
    ingestao.remover(b, "PORT-1380-2021", g, salvar=False)
    assert getattr(b.reordenador, "marca", None) is marcador
