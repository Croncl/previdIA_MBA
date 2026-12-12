"""BM25Rapido dá exatamente os mesmos escores do rank_bm25 (mesma fórmula), só que mais rápido."""
import numpy as np
import pytest

from previdia.indice import BM25Rapido, tokenizar


def test_mesmos_escores_do_rank_bm25(chunks):
    rank_bm25 = pytest.importorskip("rank_bm25")
    corpus = [tokenizar(c.texto_indexado) for c in chunks] + [["prazo", "pad", "sessenta"], ["prazo"] * 5, []]
    ref, rap = rank_bm25.BM25Okapi(corpus), BM25Rapido(corpus)
    for q in ["carência aposentadoria idade", "prazo prazo pad", "palavra inexistente", "art 25 lei 8213",
              "qualidade de segurado período de graça"]:
        t = tokenizar(q)
        assert np.allclose(ref.get_scores(t), rap.get_scores(t), atol=1e-9)


def test_reordenador_reordena_topo_e_respeita_hierarquia(chunks, monkeypatch):
    from previdia.rerank import Reordenador
    r = Reordenador("falso", n=3, peso_tipo=True)
    monkeypatch.setattr(r, "pontuar", lambda p, textos: np.array([0.1, 0.9, 0.5][: len(textos)]))
    ordem = [(0, 3.0), (1, 2.0), (2, 1.0), (3, 0.5)]
    novo = r.reordenar("pergunta", ordem, chunks, {})
    assert [i for i, _ in novo] == [1, 2, 0, 3]                      # topo reordenado, o resto mantém a posição
    tipo = chunks[1].tipo
    novo = r.reordenar("pergunta", ordem, chunks, {tipo: 0.1} if tipo != chunks[2].tipo else {})
    assert novo[0][0] in (1, 2)


def test_buscador_usa_reordenador(buscador, monkeypatch):
    from previdia.rerank import Reordenador
    r = Reordenador("falso", n=10)
    alvo = buscador.chunks[-1].chunk_id
    monkeypatch.setattr(r, "pontuar", lambda p, textos: np.array(
        [1.0 if t == buscador.chunks[-1].texto_indexado else 0.0 for t in textos]))
    buscador.reordenador = r
    try:
        res = buscador.buscar("carência da aposentadoria programada", k=3)
        assert res[0].chunk.chunk_id == alvo or alvo not in {x.chunk.chunk_id for x in buscador.buscar("carência", k=10)}
    finally:
        buscador.reordenador = None


def test_material_orientativo_historico_fora_do_indice(monkeypatch):
    from previdia import chunking
    from dataclasses import replace

    import previdia.config as config
    # o padrão do PrevidIA é indexar (mantém os números do relatório); aqui se testa a opção desligada
    monkeypatch.setattr(config, "CFG", replace(config.CFG, indexar_orientativo_historico=False))
    base = {"norma_id": "MAN-H1", "documento_id": "x", "tipo": "Manual", "numero": "H1", "ano": 2017, "titulo": "Manual",
            "url": "", "tema": [], "paginas": [{"pagina": 1, "texto": "Texto do manual sobre o rito sumário. " * 40}]}
    assert chunking.gerar_chunks([{**base, "vigente": False}]) == []          # edição anterior: fora
    assert chunking.gerar_chunks([{**base, "vigente": True}])                 # edição vigente: dentro
    lei = {**base, "tipo": "Lei", "norma_id": "LEI-1-2000", "vigente": False,
           "paginas": [{"pagina": 1, "texto": "Art. 1º Texto.\nArt. 2º Outro texto da lei revogada.\nArt. 3º Fim do texto."}]}
    assert chunking.gerar_chunks([lei])                                       # lei revogada: camada histórica fica


def test_reordenador_indisponivel_nao_derruba_a_busca(chunks):
    from previdia.rerank import Reordenador
    r = Reordenador("modelo/que-nao-existe-xyz", n=3)
    r.pontuar = lambda p, t: (_ for _ in ()).throw(OSError("sem internet"))
    ordem = [(0, 3.0), (1, 2.0)]
    assert r.reordenar("pergunta", ordem, chunks, {}) == ordem and r._falhou
    assert r.reordenar("pergunta", ordem, chunks, {}) == ordem   # não tenta de novo a cada pergunta
