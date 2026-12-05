"""Conversas: juntar várias numa só (originais intactas) e exportar em Markdown."""
import pytest

from previdia import chats


def test_juntar_em_ordem_cronologica_com_separadores(tmp_path):
    chats.salvar(tmp_path, "aaaaaaaa", [{"role": "user", "content": "Prazo do PAD?"},
                                       {"role": "assistant", "content": "60 dias."}], "resumo A")
    chats.salvar(tmp_path, "bbbbbbbb", [{"role": "user", "content": "E a sindicância?"},
                                       {"role": "assistant", "content": "30 dias."}], "resumo B")
    import json
    arq = tmp_path / "bbbbbbbb.json"   # a 2ª conversa foi criada depois
    d = json.loads(arq.read_text()); d["criado"] = "2099-01-01T00:00:00"; arq.write_text(json.dumps(d))
    novo = chats.juntar(tmp_path, ["bbbbbbbb", "aaaaaaaa"])
    d = chats.carregar(tmp_path, novo)
    textos = [m["content"] for m in d["mensagens"]]
    assert textos[0].startswith("**— Conversa “Prazo do PAD?”") and "60 dias." in textos
    assert textos.index("60 dias.") < textos.index("30 dias.")          # ordem de criação
    assert d["titulo"].startswith("Junção de 2 conversas") and "resumo A" in d["resumo"]
    assert len(chats.listar(tmp_path)) == 3                               # as originais continuam
    chats.salvar(tmp_path, novo, d["mensagens"] + [{"role": "user", "content": "x"}])
    assert chats.carregar(tmp_path, novo)["titulo"].startswith("Junção")  # título mantido ao continuar
    with pytest.raises(ValueError):
        chats.juntar(tmp_path, ["aaaaaaaa"])


def test_exportar_markdown():
    md = chats.exportar_md({"titulo": "Prazo do PAD?", "criado": "2026-12-05T10:00:00", "modelo": "qwen3.5:4b",
                            "mensagens": [{"role": "user", "content": "Prazo do PAD?"},
                                          {"role": "assistant", "content": "60 dias.\n\nFonte: Lei 8.112/1990, art. 152"}]})
    assert md.startswith("# Prazo do PAD?") and "**Pergunta:**" in md and "art. 152" in md and "confira as fontes" in md


def _conv(cid, *perguntas):
    return {"id": cid, "titulo": perguntas[0], "mensagens": [{"role": "user", "content": p} for p in perguntas]}


def test_recomendacao_de_juncao_por_assunto():
    from previdia import assuntos
    a = _conv("a", "Qual o prazo da sindicância acusatória?")
    b = _conv("b", "Quais penalidades a sindicância acusatória pode aplicar?")
    c = _conv("c", "Como calcular a multa no PAR de pessoa jurídica?")
    d = _conv("d", "Qual o prazo do PAD de rito sumário por abandono de cargo?")
    assert assuntos.comparar([a, b])["recomendacao"] == "juntar"
    r = assuntos.comparar([c, d])
    assert r["recomendacao"] == "separar" and "×" in r["motivo"]
    grupos = assuntos.sugestoes([a, b, c, d])
    assert grupos == [{"assunto": "sindicância acusatória", "ids": ["a", "b"], "titulos": [a["titulo"], b["titulo"]]}]
