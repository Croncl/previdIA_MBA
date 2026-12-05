"""Portal da Transparência: limite de requisições, chave só no .env local, resumo legível, whitelist."""
import pytest

from previdia import transparencia as T


def test_limites_oficiais_com_folga():
    meio_dia = __import__("time").mktime((2026, 1, 5, 12, 0, 0, 0, 0, -1))
    madrugada = __import__("time").mktime((2026, 1, 5, 3, 0, 0, 0, 0, -1))
    assert T.limite_por_minuto("servidores", meio_dia) == 360        # 400/min com 10% de folga
    assert T.limite_por_minuto("servidores", madrugada) == 630       # 700/min de 00h às 06h
    assert T.limite_por_minuto("despesas/documentos-por-favorecido", meio_dia) == 162  # restrita: 180/min


def test_limitador_espera_quando_estoura(monkeypatch):
    monkeypatch.setattr(T, "limite_por_minuto", lambda rota, agora=None: 3)
    relogio, dormidas = [0.0], []
    lim = T.Limitador(relogio=lambda: relogio[0], dormir=lambda s: (dormidas.append(s), relogio.__setitem__(0, relogio[0] + s)))
    for _ in range(3):
        assert lim.aguardar("ceis") == 0
    lim.aguardar("ceis")                       # a 4ª chamada no mesmo minuto espera a janela abrir
    assert dormidas and 59 < dormidas[0] <= 61


def test_chave_vai_so_para_o_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("LLM_MODEL=x\nTRANSPARENCIA_API_KEY=antiga\n")
    monkeypatch.delenv("TRANSPARENCIA_API_KEY", raising=False)
    T.salvar_chave("abc123def456", env)
    linhas = env.read_text().splitlines()
    assert "LLM_MODEL=x" in linhas and linhas.count("TRANSPARENCIA_API_KEY=abc123def456") == 1
    assert T.chave() == "abc123def456" and T.chave_mascarada() == "••••f456"
    with pytest.raises(ValueError):
        T.salvar_chave("tem espaço e ;rm", env)
    T.salvar_chave("", env)
    assert not T.disponivel()


def test_sem_chave_nao_consulta(monkeypatch):
    monkeypatch.setenv("TRANSPARENCIA_API_KEY", "")
    monkeypatch.setattr(T, "chave", lambda: "")
    with pytest.raises(T.SemChave):
        T.consultar("ceaf", nomeSancionado="x")


def test_parametro_fora_da_whitelist_e_ignorado(monkeypatch):
    monkeypatch.setattr(T, "chave", lambda: "k" * 20)
    with pytest.raises(ValueError):
        T.consultar("ceaf", parametroInventado="x")  # nada válido sobrou


def test_resumo_ceaf_legivel():
    item = {"dataPublicacao": "10/03/2025", "punicao": {"nomePunido": "FULANO", "cpfPunidoFormatado": "***.123.456-**",
            "portaria": "Portaria 12", "processo": "001/2024", "secaoDOU": "2", "paginaDOU": "45"},
            "tipoPunicao": {"descricao": "Demissão"}, "orgaoLotacao": {"nome": "INSS"},
            "fundamentacao": [{"codigo": "1", "descricao": "Lei 8.112, art. 132, IV"}]}
    r = dict(T.resumir("ceaf", item))
    assert r["Punição"] == "Demissão" and r["DOU"] == "seção 2 pág. 45" and "132" in r["Fundamentação"]


def test_busca_de_servidor_por_nome_nao_colide_com_o_nome_da_consulta(monkeypatch):
    """Regressão: consultar('servidores', nome=...) dava 'got multiple values for argument nome'."""
    monkeypatch.setattr(T, "chave", lambda: "k" * 20)
    monkeypatch.setattr(T.LIMITADOR, "aguardar", lambda rota, espera_max=65.0: 0)
    pedidos = []

    class Resp:
        status_code, content, headers = 200, b"[]", {}

        def raise_for_status(self):
            pass

        def json(self):
            return []

    class Sessao:
        def get(self, url, params=None, timeout=None, headers=None):
            pedidos.append((url, params, headers))
            return Resp()

    assert T.consultar("servidores", nome="FULANO DE TAL", orgaoServidorLotacao="57202", sessao=Sessao()) == []
    url, params, headers = pedidos[0]
    assert url.endswith("/servidores")
    assert params == {"nome": "FULANO DE TAL", "orgaoServidorLotacao": "57202", "pagina": 1}
    assert headers["chave-api-dados"] == "k" * 20


def test_ferramenta_do_agente_busca_servidor_por_nome(monkeypatch):
    import pytest
    pytest.importorskip("langchain_core")
    from previdia import agente
    monkeypatch.setattr(T, "consultar", lambda _consulta, pagina=1, sessao=None, **p: [{"servidor": {"pessoa": {"nome": p["nome"]}}}])
    monkeypatch.setattr(T, "resolver_orgao", lambda texto: "57202" if texto == "INSS" else None)
    ferr = {f.name: f for f in agente.criar_ferramentas_transparencia()}
    assert "FULANO" in ferr["consultar_servidor"].invoke({"nome": "FULANO", "orgao": "INSS"})
    assert "não encontrado" in ferr["consultar_servidor"].invoke({"nome": "FULANO", "orgao": "XYZ"})


ORGAOS = [{"codigo": "57202", "descricao": "Instituto Nacional do Seguro Social"},
          {"codigo": "20125", "descricao": "Controladoria-Geral da União"},
          {"codigo": "23000", "descricao": "Ministério da Previdência Social"}]


def test_busca_de_orgao_aproximada_e_por_sigla():
    assert T.buscar_orgaos("seguro social", lista=ORGAOS)[0]["codigo"] == "57202"
    assert T.buscar_orgaos("inss", lista=ORGAOS)[0]["codigo"] == "57202"
    assert T.buscar_orgaos("previdencia", lista=ORGAOS)[0]["codigo"] == "23000"   # sem acento
    assert T.buscar_orgaos("572", lista=ORGAOS)[0]["codigo"] == "57202"
    assert T._sigla("Controladoria-Geral da União") == "cgu"


def test_servidor_sem_orgao_nem_cpf_explica_antes_de_chamar_a_api(monkeypatch):
    import pytest
    monkeypatch.setattr(T, "chave", lambda: "k" * 20)
    with pytest.raises(ValueError, match="exige o CPF ou o órgão"):
        T.consultar("servidores", nome="FULANO")


def test_orgao_escolhido_na_lista_vira_codigo_e_erro_400_vira_texto(monkeypatch):
    import pytest
    monkeypatch.setattr(T, "chave", lambda: "k" * 20)
    monkeypatch.setattr(T.LIMITADOR, "aguardar", lambda rota, espera_max=65.0: 0)
    pedidos = []

    class Resp:
        status_code, content, headers, text = 400, b"x", {}, ""

        def json(self):
            return {"Erro na API": "Filtros mínimos: <a href='#'>Código Órgão Lotação</a> OU CPF;"}

    class Sessao:
        def get(self, url, params=None, timeout=None, headers=None):
            pedidos.append(params)
            return Resp()

    with pytest.raises(ValueError, match="recusou a consulta: Filtros mínimos: Código Órgão Lotação OU CPF;"):
        T.consultar("servidores", nome="X", orgaoServidorLotacao="57202 — Instituto Nacional do Seguro Social",
                    sessao=Sessao())
    assert pedidos[0]["orgaoServidorLotacao"] == "57202"


def test_ceaf_orgao_e_texto_nao_codigo(monkeypatch):
    """No CEAF, orgaoLotacao é o NOME da unidade ('INSS'); não pode virar só dígitos como nos servidores."""
    monkeypatch.setattr(T, "chave", lambda: "k" * 20)
    monkeypatch.setattr(T.LIMITADOR, "aguardar", lambda rota, espera_max=65.0: 0)
    pedidos = []

    class Resp:
        status_code, content, headers = 200, b"[]", {}

        def raise_for_status(self):
            pass

        def json(self):
            return []

    class Sessao:
        def get(self, url, params=None, timeout=None, headers=None):
            pedidos.append(params)
            return Resp()

    T.consultar("ceaf", orgaoLotacao="INSS", sessao=Sessao())
    assert pedidos[-1]["orgaoLotacao"] == "INSS"
