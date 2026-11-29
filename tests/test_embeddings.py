import numpy as np
import pytest

from previdia import embeddings
from previdia.embeddings import CodificadorLSA, CodificadorOllama, criar_codificador


class SessaoFalsa:
    """Imita o /api/embed do Ollama: guarda as entradas e devolve vetores não normalizados."""

    def __init__(self):
        self.entradas = []

    def post(self, url, json, timeout):
        self.entradas.append(json)

        class R:
            def raise_for_status(self):
                pass

            def json(self_):
                return {"embeddings": [[3.0, 4.0, 0.0] for _ in json["input"]]}
        return R()


@pytest.fixture
def ollama_falso(monkeypatch):
    sessao = SessaoFalsa()
    monkeypatch.setattr("requests.Session", lambda: sessao)
    return sessao


@pytest.mark.parametrize("modelo, consulta, passagem", [
    ("bge-m3", "carência?", "Art. 25"),
    ("qwen3-embedding:0.6b", f"Instruct: {embeddings.CodificadorST.INSTRUCAO}\nQuery:carência?", "Art. 25"),
    ("embeddinggemma", "task: search result | query: carência?", "title: none | text: Art. 25"),
])
def test_ollama_prompts_por_familia(ollama_falso, modelo, consulta, passagem):
    c = CodificadorOllama(f"ollama:{modelo}")
    ollama_falso.entradas.clear()
    q = c.consulta("carência?")
    p = c.passagens(["Art. 25"])
    assert ollama_falso.entradas[0]["input"] == [consulta]
    assert ollama_falso.entradas[1]["input"] == [passagem]
    assert ollama_falso.entradas[0]["model"] == modelo and ollama_falso.entradas[0]["options"]["num_ctx"] == 512
    assert np.allclose(np.linalg.norm(q), 1) and np.allclose(np.linalg.norm(p, axis=1), 1)  # cosseno no FAISS
    assert c.dim == 3 and c.nome == f"ollama:{modelo}"


def test_ollama_fora_do_ar_cai_no_lsa(monkeypatch):
    class Fora:
        def post(self, *a, **k):
            raise ConnectionError("recusada")
    monkeypatch.setattr("requests.Session", lambda: Fora())
    assert isinstance(criar_codificador("ollama:bge-m3"), CodificadorLSA)
