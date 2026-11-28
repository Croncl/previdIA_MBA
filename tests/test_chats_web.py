import pytest

from previdia import chats, web


def test_chats_salvar_listar_excluir(tmp_path):
    cid = chats.novo_id()
    msgs = [{"role": "user", "content": "Qual a carência?"}, {"role": "assistant", "content": "180."}]
    chats.salvar(tmp_path, cid, msgs, resumo="- carência", modelo="falso")
    assert chats.listar(tmp_path)[0] == {"id": cid, "titulo": "Qual a carência?",
                                         "atualizado": chats.carregar(tmp_path, cid)["atualizado"], "n": 2}
    assert chats.carregar(tmp_path, cid)["resumo"] == "- carência"
    assert chats.sem_ultimo_turno(msgs) == []
    chats.excluir(tmp_path, cid)
    assert chats.listar(tmp_path) == []


def test_chats_recusa_id_invalido(tmp_path):
    with pytest.raises(ValueError):
        chats.carregar(tmp_path, "../../etc/passwd")


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://localhost:7860", "file:///etc/passwd",
                                 "http://10.0.0.5/", "ftp://exemplo.com/a"])
def test_url_insegura_recusada(url):
    assert not web.url_segura(url)


def test_buscar_web_e_url_com_falsos():
    txt, art = web.buscar_web("carência INSS", buscar_fn=lambda q, n: [
        {"title": "Carência", "href": "https://exemplo.gov.br/c", "body": "A carência é..."}])
    assert "não são o texto oficial" in txt and art[0]["origem"] == "web"
    txt, art = web.buscar_url("https://exemplo.gov.br/c", baixar_fn=lambda u: (
        u, "<html><script>x()</script><body><p>Texto da norma</p></body></html>"))
    assert "Texto da norma" in txt and "x()" not in txt and art[0]["rotulo"] == "https://exemplo.gov.br/c"
    txt, art = web.buscar_url("http://127.0.0.1/", baixar_fn=None)
    assert "Não foi possível" in txt and art == []
