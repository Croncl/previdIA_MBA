"""Reconstrução em partes: retomável, índice sempre completo, lotes gravados não são recalculados."""
import dataclasses

import numpy as np

from previdia import chunking, reindexar
from previdia.indice import Buscador


class Cod:
    nome = "falso"

    def __init__(self):
        self.calculados = 0

    def passagens(self, textos, lote=32):
        self.calculados += len(textos)
        return np.ones((len(textos), 4), dtype="float32")

    def consulta(self, t):
        return np.ones(4, dtype="float32")


def test_em_partes_retoma_e_mantem_indice_completo(tmp_path, monkeypatch, doc_teste):
    cfg = dataclasses.replace(reindexar.CFG, dir_dados=tmp_path / "dados", dir_indice=tmp_path / "idx")
    monkeypatch.setattr(reindexar, "CFG", cfg)
    nota = {**doc_teste, "norma_id": "NT-1-2024", "documento_id": "NT-1-2024__x", "tipo": "Nota Técnica",
            "paginas": [{"pagina": 1, "texto": "\n".join(f"{i}.\nItem {i} da nota sobre o rito sumário do PAD, "
                                                         + "texto " * 60 for i in range(1, 9))}]}
    monkeypatch.setattr(reindexar.corpus, "carregar_documentos", lambda: [doc_teste, nota])
    monkeypatch.setattr(reindexar.corpus, "carregar_fontes", lambda: [])
    cod = Cod()
    monkeypatch.setattr(reindexar, "criar_codificador", lambda nome: cod)
    # índice "antigo": a lei já calculada; a nota dividida do jeito antigo (janela por parágrafos)
    antigos = chunking.chunks_por_artigo(doc_teste) + chunking.chunks_por_janela(nota, estrategia="paragrafos")
    Buscador(antigos, cod).salvar(cfg.dir_indice)
    cod.calculados = 0

    r1 = reindexar.construir_em_partes(minutos=None, max_novos=1, log=lambda *_: None)
    assert r1["calculados"] == 1 and r1["faltam"] > 0 and r1["docs_pendentes"] == 1
    n1 = r1["trechos_no_indice"]
    assert n1 >= len(antigos) - 1              # nota pendente continua no índice com os trechos antigos

    cod.calculados = 0
    r2 = reindexar.construir_em_partes(minutos=None, max_novos=None, log=lambda *_: None)
    assert r2["faltam"] == 0 and r2["docs_pendentes"] == 0
    assert cod.calculados == r1["faltam"]      # o lote da 1ª parte não foi recalculado
    carregado = Buscador.carregar(cfg.dir_indice, cod)
    assert any(c.estrategia == "documento" for c in carregado.chunks)   # nota agora com a divisão nova
    assert not (tmp_path / "idx.novo").exists() and not (tmp_path / "idx.anterior").exists()
