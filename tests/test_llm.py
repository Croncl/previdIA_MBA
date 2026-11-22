from types import SimpleNamespace as NS

import pytest

from inss_iag.config import Settings
from inss_iag.llm import JsonInvalidoError, SigiloError, chat, chat_json, endpoint_local, medir

S = Settings()
SCHEMA = {"type": "object", "required": ["acao"], "properties": {"acao": {"type": "string"}}}


def _resp(txt):
    return NS(choices=[NS(message=NS(content=txt))])


def _cliente(*saidas):
    fila = list(saidas)
    return NS(chat=NS(completions=NS(create=lambda **kw: fila.pop(0))))


def test_endpoint_local_aceita_loopback():
    assert endpoint_local("http://localhost:11434/v1") == "http://localhost:11434/v1"
    assert endpoint_local("http://127.0.0.1:11434/v1")


@pytest.mark.parametrize("url", ["https://api.openai.com/v1", "http://192.168.0.5:11434/v1",
                                 "http://localhost.evil.com/v1", "ftp://localhost/x"])
def test_endpoint_local_bloqueia_externo(url):
    with pytest.raises(SigiloError):
        endpoint_local(url, "sigiloso")


def test_endpoint_publico_permite_externo():
    assert endpoint_local("https://exemplo.com/v1", "publico")


def test_chat():
    assert chat([{"role": "user", "content": "oi"}], S, cliente=_cliente(_resp("ola"))) == "ola"


def test_chat_json_valido_e_retry():
    c = _cliente(_resp("nao e json"), _resp('```json\n{"acao": "x"}\n```'))
    assert chat_json([{"role": "user", "content": "a"}], SCHEMA, S, cliente=c) == {"acao": "x"}


def test_chat_json_falha_apos_retry():
    c = _cliente(_resp("{}"), _resp("{}"))
    with pytest.raises(JsonInvalidoError):
        chat_json([{"role": "user", "content": "a"}], SCHEMA, S, cliente=c)


def test_medir_streaming():
    def chunk(t=None, usage=None):
        ch = [NS(delta=NS(content=t))] if t is not None else []
        return NS(choices=ch, usage=usage)

    c = _cliente(iter([chunk("pro"), chunk("nto"), chunk(usage=NS(completion_tokens=2))]))
    m = medir([{"role": "user", "content": "pronto?"}], S, "phi3", c)
    assert m.resposta == "pronto" and m.tokens == 2 and m.modelo == "phi3"
