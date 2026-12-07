"""Uma aba por vez no servidor e desligamento sem aba aberta (app/presenca.py), e a rota/middleware no web_app."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from presenca import Presenca  # noqa: E402


class Relogio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_segunda_aba_fica_bloqueada_ate_assumir():
    p = Presenca()
    fa = p.entrar("a")
    assert fa is not None and p.dona == "a"
    assert p.entrar("b") is None                # ocupado: a outra aba está conectada
    assert p.pode_usar("a") and not p.pode_usar("b")
    fb = p.entrar("b", assumir=True)             # "Usar nesta aba"
    assert fb is not None and p.dona == "b"
    assert fa.get_nowait() == "desativada"       # a antiga é avisada
    p.sair("a", fa)                              # a conexão antiga cai: não mexe na nova dona
    assert p.dona == "b" and p.estado()["conectada"]


def test_recarregar_a_pagina_nao_conta_como_outra_aba():
    p = Presenca()
    fa = p.entrar("a")
    # F5: a página nova conecta antes de o servidor perceber que a antiga caiu, mandando o id antigo
    fn = p.entrar("nova", anterior="a")
    assert fn is not None and p.dona == "nova"
    assert fa.get_nowait() == "desativada"
    # duplicar a aba não tem "anterior": fica bloqueada
    assert p.entrar("duplicada") is None


def test_dona_desconectada_libera_a_vaga():
    p = Presenca()
    fa = p.entrar("a")
    p.sair("a", fa)
    assert p.pode_usar("x")                      # ninguém conectado: qualquer aba pode
    assert p.entrar("b") is not None


def test_liberar_no_pagehide():
    p = Presenca()
    fa = p.entrar("a")
    p.liberar("a")
    assert fa.get_nowait() == "encerrar" and p.dona is None and not p.estado()["conectada"]


def test_desliga_30s_depois_da_ultima_aba():
    r = Relogio()
    p = Presenca(desligar_apos=30, espera_inicial=120, relogio=r)
    r.t += 60
    assert not p.ocioso()                        # nenhuma aba ainda: espera o navegador abrir (até 120 s)
    fa = p.entrar("a")
    r.t += 500
    assert not p.ocioso()                        # aba aberta: nunca desliga
    p.sair("a", fa)
    r.t += 29
    assert not p.ocioso()
    r.t += 2
    assert p.ocioso()
    p.entrar("b")                                # reabriu dentro do prazo: segue no ar
    assert not p.ocioso()


def test_sem_aba_na_abertura_desliga_depois_da_espera_inicial():
    r = Relogio()
    p = Presenca(desligar_apos=30, espera_inicial=120, relogio=r)
    r.t += 121
    assert p.ocioso()


def test_nao_desliga_no_meio_de_um_pedido_pesado():
    r = Relogio()
    ocupado = {"v": True}
    p = Presenca(desligar_apos=30, relogio=r, ocupado=lambda: ocupado["v"])
    p.sair("a", p.entrar("a"))
    r.t += 300
    assert not p.ocioso()                        # ingestão/reindexação em andamento: espera
    ocupado["v"] = False
    assert p.ocioso()


def test_sem_desligar_apos_nunca_desliga():
    r = Relogio()
    p = Presenca(desligar_apos=0, relogio=r)
    r.t += 10_000
    assert not p.ocioso()


def test_vigia_chama_ao_ocioso():
    chamado = []
    r = Relogio()
    p = Presenca(desligar_apos=30, espera_inicial=0, relogio=r, ao_ocioso=lambda: chamado.append(1))
    r.t += 31
    p.iniciar_vigia(intervalo=0.01)
    p._vigia.join(2)
    assert chamado == [1]


def test_fluxo_sse():
    async def rodar():
        p = Presenca()
        fila = p.entrar("a")
        ger = p.fluxo("a", fila)
        primeiro = await ger.__anext__()
        assert primeiro.startswith("event: ok")
        p.entrar("b", assumir=True)              # outra aba assume: o fluxo da antiga avisa e termina
        assert (await ger.__anext__()).startswith("event: desativada")
        with pytest.raises(StopAsyncIteration):
            await ger.__anext__()
        assert p.dona == "b" and "a" not in p._filas
    asyncio.run(rodar())


# ---------------------------------------------------------------- integração com o web_app
pytest.importorskip("fastapi")
pytest.importorskip("httpx")


def test_rotas_e_aba_desativada():
    from fastapi.testclient import TestClient

    import web_app
    c = TestClient(web_app.app)
    e = c.get("/api/presenca/estado").json()
    assert e["app"] == "corregia" and e["desligar_apos"] == 0   # sem DESLIGAR_SEM_ABA (Docker, testes): não desliga
    pres = web_app.PRESENCA
    fila = pres.entrar("dona-teste")
    try:
        r = c.get("/api/pedido", headers={"X-Aba": "outra-aba"})
        assert r.status_code == 409 and r.json()["aba_desativada"]
        assert c.get("/api/pedido", headers={"X-Aba": "dona-teste"}).status_code != 409
        assert c.get("/api/pedido").status_code != 409            # sem cabeçalho (scripts, MCP): não bloqueia
        ocupado = c.get("/api/presenca", params={"aba": "outra-aba"})
        assert "event: ocupado" in ocupado.text
        assert c.post("/api/presenca/sair", params={"aba": "dona-teste"}).json() == {"ok": True}
        assert c.get("/api/pedido", headers={"X-Aba": "outra-aba"}).status_code != 409
    finally:
        pres.sair("dona-teste", fila)
        pres.dona = None
