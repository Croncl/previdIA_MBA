"""Busca: catálogo de normas montado uma vez, vetor da pergunta reaproveitado, e a abstenção por similaridade que
não barra pergunta cujo artigo/norma citados a busca achou."""
from conftest import LLMFalso
from previdia import ontologia
from previdia.embeddings import CodificadorLSA
from previdia.indice import Buscador, catalogo_numeros, referencias
from previdia.rag import RAG

PERGUNTAS = ["Qual a carência segundo o art. 2 da Lei 9.999?", "Lei 9.999/2020", "art. 2", "Como tirar passaporte?",
             "Segundo a LBI, qual a regra?", "Súmula 9999 do STJ"]


def test_referencias_com_catalogo_da_o_mesmo_resultado(chunks):
    cat = catalogo_numeros(chunks)
    for q in PERGUNTAS:
        assert referencias(q, chunks, cat) == referencias(q, chunks), q


def _buscador_contado(chunks):
    b = Buscador(chunks, CodificadorLSA(), expansor=ontologia.Expansor())
    original, chamadas = b.cod.consulta, []

    def contado(texto):
        chamadas.append(texto)
        return original(texto)

    b.cod.consulta = contado
    return b, chamadas


def test_vetor_da_pergunta_calculado_uma_vez_por_texto(chunks):
    b, chamadas = _buscador_contado(chunks)
    q = "Segundo a Lei 9.999, qual a carência?"   # cita a norma: a busca usa o vetor duas vezes (denso e lista "norma")
    b.buscar(q, 3)
    b.sim_max(q)
    assert len(chamadas) == len(set(chamadas)) <= 2   # nunca o mesmo texto duas vezes
    antes = len(chamadas)
    b.buscar(q, 3)
    b.sim_max(q)
    assert len(chamadas) == antes                     # a mesma pergunta de novo: nada recalculado


def test_normas_citadas_devolve_copia(chunks):
    b, _ = _buscador_contado(chunks)
    q = "art. 2 da Lei 9.999"
    s = b.normas_citadas(q)
    assert s == {"LEI-9999-2020"}
    s.add("OUTRA")
    assert b.normas_citadas(q) == {"LEI-9999-2020"}   # a memória não é alterada por quem chama


def test_limiar_nao_barra_artigo_citado_e_achado(buscador):
    llm = LLMFalso()
    r = RAG(buscador, llm, limiar=1.01).responder("art. 2 da Lei 9.999")
    assert r.citacao_explicita and llm.chamadas == 1 and r.encontrou   # quem decide é o modelo
    llm2 = LLMFalso()
    r2 = RAG(buscador, llm2, limiar=1.01).responder("Como tirar passaporte?")
    assert not r2.citacao_explicita and not r2.encontrou and llm2.chamadas == 0   # sem citação: o limiar vale
