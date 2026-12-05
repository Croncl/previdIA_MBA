"""Interface web (FastAPI): a página abre, os estáticos são servidos e a API responde mesmo sem índice."""
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from fastapi.testclient import TestClient  # noqa: E402

import web_app  # noqa: E402


@pytest.fixture(scope="module")
def cliente():
    return TestClient(web_app.app)


def test_pagina_e_estaticos(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and 'lang="pt-BR"' in r.text and 'role="tablist"' in r.text
    css = cliente.get("/estatico/app.css").text
    assert "html { font-size: var(--tamanho, 100%);" in css  # a letra base vem da preferência do usuário
    assert "/estatico/app.js?v=" in r.text  # versão nos estáticos: o navegador não usa JS velho do cache
    assert not re.search(r"font-size:\s*[\d.]+px", css)  # nenhuma letra em px fixo: tudo escala
    assert cliente.get("/estatico/app.js").status_code == 200


def test_estado_e_procedimentos(cliente):
    e = cliente.get("/api/estado").json()
    assert {"online", "modelos", "trechos", "dou", "transparencia", "temas"} <= set(e)
    ps = cliente.get("/api/procedimentos").json()
    nomes = {p["id"] for p in ps}
    assert {"ips", "sindicancia_acusatoria", "pad_ordinario", "pad_sumario", "par", "tac"} <= nomes
    assert "procedimentos_investigativos" not in nomes  # agrupador não é procedimento


def test_conversar_sem_mensagem_nao_quebra(cliente):
    r = cliente.post("/api/conversar", json={"msg": "   "})
    assert r.status_code in (400, 503) and "detail" in r.json()


def test_imagem_nao_sai_da_pasta(cliente):
    assert cliente.get("/resultados/img/..%2F..%2F.env").status_code == 404


def test_config_so_da_propria_maquina(cliente, monkeypatch):
    from previdia import transparencia
    gravadas = []
    monkeypatch.setattr(transparencia, "salvar_chave", lambda v, env=None: gravadas.append(v))
    r = cliente.post("/api/config/transparencia", json={"chave": "abc123def456"})
    assert r.status_code == 200 and gravadas == ["abc123def456"]     # TestClient = máquina local
    externo = TestClient(web_app.app, client=("192.168.0.50", 5000))
    assert externo.post("/api/config/transparencia", json={"chave": "x" * 12}).status_code == 403


def test_modelo_so_com_ferramentas_e_so_da_propria_maquina(cliente, monkeypatch):
    s = web_app.srv()
    monkeypatch.setattr(s, "modelos", ["gemma4:12b"])
    monkeypatch.setattr(s, "aquecer", lambda m: None)
    monkeypatch.setattr(s.llm, "descarregar", lambda m=None: None)   # o teste não mexe nos modelos do Ollama
    monkeypatch.setattr(s.llm, "carregados", lambda: [])
    gravados = []
    monkeypatch.setattr("previdia.config.gravar_env", lambda k, v, env=None: gravados.append((k, v)))
    assert cliente.post("/api/config/modelo", json={"modelo": "phi3:mini"}).status_code == 400   # sem tools
    externo = TestClient(web_app.app, client=("192.168.0.50", 5000))
    assert externo.post("/api/config/modelo", json={"modelo": "gemma4:12b"}).status_code == 403
    r = cliente.post("/api/config/modelo", json={"modelo": "gemma4:12b"})
    assert r.status_code == 200 and r.json()["atual"] == "gemma4:12b" and gravados == [("LLM_MODEL", "gemma4:12b")]


def test_um_pedido_por_vez_e_cancelamento(cliente):
    s = web_app.srv()
    with s.pedido("pedido-1", "resposta à pergunta") as p:
        r = cliente.post("/api/conversar", json={"msg": "outra pergunta"}, headers={"X-Pedido": "pedido-2"})
        if s.rag and s.online:   # sem índice/Ollama a recusa vem antes, por outro motivo
            assert r.status_code == 409 and "Já há um pedido em andamento" in r.json()["detail"]
        assert cliente.get("/api/pedido").json()["rotulo"] == "resposta à pergunta"
        assert cliente.post("/api/pedido/outro-id/cancelar").json()["cancelado"] is False
        c = cliente.post("/api/pedido/pedido-1/cancelar").json()
        assert c["cancelado"] is True and p["cancelado"] is True
        with s.pedido("pedido-3", "consulta"):   # pedido cancelado não bloqueia o próximo
            pass
    assert cliente.get("/api/pedido").json() is None
