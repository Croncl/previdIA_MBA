"""Material orientativo embasa a resposta, mas a fonte citada é sempre a norma (D-50)."""
import pytest

from previdia import chunking, ontologia
from previdia.embeddings import CodificadorLSA
from previdia.indice import Buscador, Resultado
from previdia.orientativo import citacoes
from previdia.rag import montar_fontes

LEI = ("LEI Nº 8.213, DE 24 DE JULHO DE 1991\n"
       "Art. 16. São beneficiários na condição de dependentes do segurado o cônjuge, a companheira e o filho.\n"
       "Art. 25. A concessão das prestações depende do período de carência de cento e oitenta contribuições.\n"
       "Art. 26. Independe de carência a concessão da pensão por morte e do salário-família.\n")
FAQ = ("QUESTÃO 1 – Como se comprova a união estável para a pensão por morte?\n"
       "RESPOSTA DIRBEN (2023-06) – Por início de prova material, conforme o artigo 16 da Lei nº 8.213, de 1991.\n\n"
       "QUESTÃO 2 – A procuração precisa de poderes específicos para a senha gov.br?\n"
       "RESPOSTA DIRBEN (2023-06) – Não, não há previsão normativa expressa para tal exigência.\n")


def _doc(nid, tipo, numero, ano, texto):
    return {"norma_id": nid, "documento_id": f"{nid}__t", "tipo": tipo, "numero": numero, "ano": ano,
            "titulo": "", "url": "", "tema": [], "paginas": [{"pagina": 1, "texto": texto}]}


@pytest.fixture(scope="module")
def base():
    cs = chunking.gerar_chunks([_doc("LEI-8213-1991", "Lei", "8.213", 1991, LEI),
                                _doc("FAQ-PENSAOMORTE-2023", "Perguntas e Respostas", "PensaoMorte", 2023, FAQ)])
    b = Buscador(cs, CodificadorLSA())
    pega = lambda f: next(c for c in cs if f(c))  # noqa: E731
    return b, {"art16": pega(lambda c: c.artigo == "16" and c.norma_id == "LEI-8213-1991"),
               "art25": pega(lambda c: c.artigo == "25" and c.norma_id == "LEI-8213-1991"),
               "q1": pega(lambda c: c.norma_id.startswith("FAQ") and c.artigo == "1"),
               "q2": pega(lambda c: c.norma_id.startswith("FAQ") and c.artigo == "2")}


def _res(*chunks):
    return [Resultado(c, 1.0 - i / 10, i + 1) for i, c in enumerate(chunks)]


def test_citacoes_da_orientacao():
    assert citacoes("conforme o artigo 16, § 6º-A, do RPS e o art. 25 da Lei 8.213") == [
        ("DEC-3048-1999", "16"), ("LEI-8213-1991", "25")]
    assert ontologia.orientativo("Perguntas e Respostas") and not ontologia.orientativo("Lei")


def test_orientacao_vira_o_artigo_que_ela_cita(base):
    b, c = base
    fontes, apoio = montar_fontes(_res(c["q1"], c["art25"]), [1], "união estável por prova material", buscador=b)
    assert [f["rotulo"] for f in fontes] == ["Lei 8.213/1991, art. 16"]
    assert fontes[0]["via"].startswith("Perguntas e Respostas") and [a["artigo"] for a in apoio] == ["1"]


def test_orientacao_sem_artigo_cita_a_norma_recuperada(base):
    b, c = base
    fontes, apoio = montar_fontes(_res(c["q2"], c["art25"]), [1], "carência de cento e oitenta contribuições",
                                  buscador=b)
    assert [f["rotulo"] for f in fontes] == ["Lei 8.213/1991, art. 25"] and len(apoio) == 1


def test_sem_modelo_indicar_prefere_norma(base):
    b, c = base
    fontes, _ = montar_fontes(_res(c["q1"], c["art16"]), [], "união estável prova material pensão", buscador=b)
    assert fontes[0]["norma_id"] == "LEI-8213-1991"


def test_agente_cita_norma_no_lugar_da_orientacao(base, monkeypatch):
    pytest.importorskip("langgraph")
    from previdia import agente, ferramentas

    b, c = base
    monkeypatch.setattr(b, "buscar", lambda consulta, k=4, historico=None: _res(c["q1"]))
    txt, art = ferramentas.consultar_normas(b, "união estável")
    assert "ORIENTAÇÃO" in txt and "Lei 8.213/1991, art. 16" in txt
    assert [a["rotulo"] for a in agente.citadas("Comprova-se por prova material.", art)] == ["Lei 8.213/1991, art. 16"]
