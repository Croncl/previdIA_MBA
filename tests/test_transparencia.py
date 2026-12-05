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
