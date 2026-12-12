import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from previdia import chunking, corpus, ontologia  # noqa: E402
from previdia.embeddings import CodificadorLSA  # noqa: E402
from previdia.indice import Buscador  # noqa: E402


@pytest.fixture(scope="session")
def doc_teste():
    pags, meta = corpus.extrair_html(RAIZ / "tests/fixtures/lei_teste.htm")
    return {"norma_id": "LEI-9999-2020", "documento_id": "LEI-9999-2020__teste", "tipo": "Lei", "numero": "9.999",
            "ano": 2020, "titulo": "Lei de teste", "url": "", "tema": [], "paginas": pags, **meta}


@pytest.fixture(scope="session")
def chunks(doc_teste):
    return chunking.gerar_chunks([doc_teste])


@pytest.fixture(scope="session")
def buscador(chunks):
    return Buscador(chunks, CodificadorLSA(), expansor=ontologia.Expansor())


class LLMFalso:
    """Imita LLMLocal.chat: devolve um JSON fixo (ou a resposta configurada)."""

    def __init__(self, saida='{"encontrou": true, "resposta": "São 180 contribuições.", "trechos_usados": [1]}'):
        self.saida, self.modelo, self.chamadas = saida, "falso", 0

    def chat(self, mensagens, **_):
        from previdia.llm import Geracao
        self.chamadas += 1
        self.ultimas = mensagens
        return Geracao(texto=self.saida, modelo="falso", segundos=0.01, tokens_saida=10)


@pytest.fixture
def llm_falso():
    return LLMFalso()


@pytest.fixture(autouse=True)
def _eventos_de_seguranca_em_pasta_temporaria(tmp_path, monkeypatch):
    """Os testes disparam guardrails de propósito: o registro vai para tmp, não para o log real da máquina."""
    from previdia import seguranca
    monkeypatch.setattr(seguranca, "_arquivo", lambda: tmp_path / "seguranca" / "eventos.jsonl")
