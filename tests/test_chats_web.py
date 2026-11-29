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


def test_historico_do_gradio6_com_conteudo_em_partes(tmp_path):
    """Gradio 6 devolve o conteúdo do Chatbot em partes; salvar e titular não podem quebrar (erro no agente)."""
    from previdia import chats
    hist = [{"role": "user", "content": [{"type": "text", "text": "Qual a  carência\nda aposentadoria?"}],
             "metadata": None, "options": None},
            {"role": "assistant", "content": [{"type": "text", "text": "180 contribuições."}]}]
    assert chats.titulo_de(hist) == "Qual a carência da aposentadoria?"
    assert chats.normalizar(hist) == [{"role": "user", "content": "Qual a  carência\nda aposentadoria?"},
                                      {"role": "assistant", "content": "180 contribuições."}]
    arq = chats.salvar(tmp_path, chats.novo_id(), hist)
    import json
    assert json.loads(arq.read_text(encoding="utf-8"))["mensagens"][1]["content"] == "180 contribuições."
    assert chats.texto("já é texto") == "já é texto" and chats.texto(None) == ""
