"""Formatos de documento no fatiamento (nota técnica, manual, ementário, perguntas, sumário) e cache de embeddings."""


# ---------------------------------------------------------------- documentos não normativos
NOTA = """CONTROLADORIA-GERAL DA UNIÃO
NOTA TÉCNICA Nº 93/2024/CGUNE/CRG
1.
ASSUNTO
1.1.
Enquadramento disciplinar do assédio moral.
2.
REFERÊNCIAS
2.1.
Lei nº 8.112, de 1990.
4.
ANÁLISE
4.1.
O assédio moral pode configurar infração. Art. 117. Ao servidor é proibido:
Art. 132. A demissão será aplicada nos seguintes casos:
Art. 116. São deveres do servidor:
4.2.
Conclui-se pelo enquadramento conforme o caso concreto.
"""


def _doc(texto, tipo="Nota Técnica", numero="93", ano=2024):
    return {"norma_id": f"NT-{numero}-{ano}", "documento_id": "x", "tipo": tipo, "numero": numero, "ano": ano,
            "titulo": "Nota Técnica n. 93", "url": "", "tema": [], "paginas": [{"pagina": 1, "texto": texto}]}


def test_nota_tecnica_nao_vira_artigo_e_leva_assunto_e_item():
    from previdia import chunking
    cs = chunking.gerar_chunks([_doc(NOTA)])
    assert cs and all(c.artigo is None for c in cs)          # transcrição de "Art. 132" não é artigo da nota
    assert all("Assunto: Enquadramento disciplinar do assédio moral." in c.hierarquia for c in cs)
    assert cs[0].local.startswith(("item ", "itens ")) and cs[0].rotulo().startswith("Nota Técnica 93/2024, ite")
    assert "Assunto: Enquadramento" in cs[0].texto_indexado


def test_sobreposicao_nunca_corta_palavra():
    from previdia.chunking import _sobreposicao
    t = "O tratamento correcional dos assédios moral e sexual exige apuração cuidadosa"
    s = _sobreposicao(t, 30)
    assert s and t.endswith(s) and t[len(t) - len(s) - 1] in " .\n"


def test_manual_sem_numero_usa_titulo_e_pagina():
    from previdia import chunking
    d = _doc("CAPÍTULO 3 RITO SUMÁRIO\n" + "Texto do manual sobre o rito sumário. " * 40, tipo="Manual",
             numero="H21964", ano=2025)
    d["titulo"] = "Manual de Processo Administrativo Disciplinar [2025]"
    c = chunking.gerar_chunks([d])[0]
    assert c.rotulo() == "Manual de Processo Administrativo Disciplinar [2025], p. 1"


def test_cache_de_embeddings_reaproveita(tmp_path, chunks):
    import numpy as np

    from previdia import pipeline
    from previdia.indice import Buscador

    class Cod:
        nome, chamadas = "falso", []

        def passagens(self, textos, lote=32):
            self.chamadas.append(len(textos))
            return np.ones((len(textos), 4), dtype="float32")

    cod = Cod()
    Buscador(chunks, cod).salvar(tmp_path)
    cod.chamadas.clear()
    novo = chunks[:-1] + [type(chunks[-1])(**{**chunks[-1].__dict__, "texto_indexado": "texto novo"})]
    v = pipeline.vetores_com_cache(cod, novo, [tmp_path])
    assert v.shape == (len(novo), 4) and cod.chamadas == [1]   # só o trecho alterado foi recalculado


# ---------------------------------------------------------------- formatos: ementário, perguntas, sumário
EMENTARIO = """2.1. AUTORIDADE COMPETENTE
2.1.1. Definição da autoridade competente
no regimento interno
Nota Técnica nº 1766/2020/CGUNE/CRG • aprovada pelo Corregedor-Geral da União em 20/07/2020.
4.1 A competência para instaurar é definida no regimento interno do órgão. """ + "Texto da nota. " * 20 + """
Conclusões acerca da matéria: a autoridade é a do regimento.
2.1.2. Delegação de competência para julgar
Nota Técnica nº 2000/2021/CGUNE/CRG • aprovada em 2021.
4.8. A competência para julgar pode ser delegada. """ + "Mais texto. " * 20 + """
2.18. INVESTIGAÇÃO PRELIMINAR SUMÁRIA
2.18.1. Vantagens da IPS
Nota Técnica nº 779/2025/CGUNE/DICOR/CRG • aprovada em 2025.
A IPS é procedimento investigativo célere. """ + "Detalhe. " * 20


def test_ementario_uma_entrada_por_trecho_com_nota_de_origem():
    from previdia import chunking
    d = _doc(EMENTARIO, tipo="Ementário", numero="H23336", ano=2026)
    d["titulo"] = "Ementário de Notas Técnicas [3ª edição]"
    cs = chunking.gerar_chunks([d])
    assert [c.local for c in cs] == ["entrada 2.1.1 (Nota Técnica nº 1766/2020/CGUNE/CRG)",
                                     "entrada 2.1.2 (Nota Técnica nº 2000/2021/CGUNE/CRG)",
                                     "entrada 2.18.1 (Nota Técnica nº 779/2025/CGUNE/DICOR/CRG)"]
    assert cs[0].hierarquia.startswith("2.1. AUTORIDADE COMPETENTE > 2.1.1 Definição da autoridade competente no regimento")
    assert cs[1].hierarquia.startswith("2.1. AUTORIDADE COMPETENTE")   # "4.8. A competência..." não vira seção
    assert cs[2].hierarquia.startswith("2.18. INVESTIGAÇÃO PRELIMINAR SUMÁRIA")


def test_perguntas_e_respostas_em_formato_livre():
    from previdia import chunking
    t = ("Perguntas frequentes\n1. Quem pode instaurar a IPS?\nA autoridade competente da unidade correcional.\n"
         "2. Qual o prazo da sindicância acusatória?\nTrinta dias, prorrogáveis por igual período.\n"
         "3. O TAC pode ser celebrado em caso de demissão?\nNão; o TAC é para infrações de menor potencial.\n")
    cs = chunking.gerar_chunks([_doc(t, tipo="Perguntas e Respostas", numero="H1", ano=2024)])
    assert [c.local for c in cs] == ["pergunta 1", "pergunta 2", "pergunta 3"]
    assert cs[1].texto.startswith("Qual o prazo da sindicância acusatória?") and "Trinta dias" in cs[1].texto


def test_pagina_de_sumario_sai_da_busca():
    from previdia import chunking
    sumario = "\n".join(f"2.{i}. Título do tópico {i}\n{10 + i}" for i in range(1, 12))
    assert chunking.eh_sumario(sumario)
    assert not chunking.eh_sumario("1.\nASSUNTO\n1.1.\nEnquadramento do assédio moral no serviço público.")


def test_traco_separador_nao_vira_sufixo_de_artigo():
    """Código Penal: 'Art. 312 - Apropriar-se ...' é o art. 312 (antes virava '312-A'); '313-A.' continua 313-A."""
    from previdia import chunking
    t = ("Art. 312 - Apropriar-se o funcionário público de dinheiro.\nPena - reclusão.\n"
         "Art. 313-A. Inserir ou facilitar a inserção de dados falsos.\n"
         "Art. 5º - A lei penal aplica-se ao crime cometido no território.\n"
         "Art. 2º-A. Texto do artigo acrescido.\n")
    d = {**_doc(t, tipo="Decreto-Lei", numero="2.848", ano=1940), "norma_id": "DL-2848-1940"}
    assert [c.artigo for c in chunking.gerar_chunks([d]) if c.artigo] == ["312", "313-A", "5", "2-A"]
