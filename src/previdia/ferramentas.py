"""Lógica das ferramentas, sem dependência de LangChain nem de MCP.

O agente LangGraph (agente.py) e o servidor MCP (mcp_servidor.py) chamam estas mesmas funções, então o
resultado é idêntico nos dois caminhos. Cada consulta devolve (texto para o modelo, artefatos estruturados):
o texto vai para o LLM; os artefatos ficam com o sistema, que anexa a fonte (D-08).
"""
from __future__ import annotations

import os
import re

MAX_CAR = 900


def _marca(c) -> str:
    return "" if getattr(c, "vigente", True) else \
        f" [REVOGADA{' pela ' + c.revogada_por if c.revogada_por else ''}: regra da época]"


# início de parágrafo, inciso ou alínea dentro de um artigo ("§ 7º", "Parágrafo único", "III -", "a)")
# (quebra de linha no meio do parágrafo não conta; inciso só em romano maiúsculo, para não casar "a -" ou "l -")
RX_PARTE = re.compile(r"\s+(?=§\s*\d|[Pp]ar[áa]grafo\s+[úu]nico|[IVXL]{1,6}\s*[-–—]\s|[a-z]\)\s)")


def trecho(texto: str, consulta: str = "", max_car: int = MAX_CAR) -> str:
    """Texto do trecho que cabe em max_car. Artigo longo: em vez de cortar no fim (o art. 133 da Lei 8.112 perdia o
    § 7º, que tem o prazo do rito sumário), mantém o caput e os parágrafos que mais têm a ver com a consulta, na
    ordem original, com [...] onde algo foi omitido."""
    texto = texto or ""
    if len(texto) <= max_car or not consulta:
        return texto[:max_car]
    from .indice import tokenizar

    partes = [p.strip() for p in RX_PARTE.split(texto) if p and p.strip()]
    if len(partes) < 2:
        return texto[:max_car]
    q = set(tokenizar(consulta))
    caput = partes[0][:350]
    resto = max_car - len(caput)
    ordem = sorted(range(1, len(partes)), key=lambda i: -len(q & set(tokenizar(partes[i]))))
    escolhidas = []
    for i in ordem:
        if len(partes[i]) + 6 <= resto and q & set(tokenizar(partes[i])):
            escolhidas.append(i)
            resto -= len(partes[i]) + 6
    if not escolhidas:
        return texto[:max_car]
    saida, anterior = [caput], 0
    for i in sorted(escolhidas):
        saida.append(("[...] " if i > anterior + 1 else "") + partes[i])
        anterior = i
    return " ".join(saida) + (" [...]" if anterior < len(partes) - 1 else "")


def _artefato(c, max_car: int = MAX_CAR, consulta: str = "") -> dict:
    return {"rotulo": c.rotulo(), "norma_id": c.norma_id, "artigo": c.artigo,
            "texto": trecho(c.texto, consulta, max_car), "alterado": bool(c.notas), "origem": "corpus",
            "vigente": getattr(c, "vigente", True), "revogada_por": getattr(c, "revogada_por", ""),
            "vigencia_fim": getattr(c, "vigencia_fim", "")}


def _chave_artigo(x) -> tuple:
    return getattr(x, "documento_id", ""), getattr(x, "dispositivo_id", "")  # qualquer estratégia de divisão


def melhor_parte(buscador, c, consulta: str):
    """Artigo longo é dividido em partes (cada uma repete o caput) e a busca guarda só uma por artigo: troca pela
    parte do MESMO artigo que mais tem a ver com a consulta (o art. 133 da Lei 8.112 vinha na parte 1, sem o § 7º
    com o prazo do rito sumário). Desempate: a parte que a busca trouxe."""
    chunks = getattr(buscador, "chunks", None)
    if not chunks or not getattr(c, "dispositivo_id", "") or getattr(c, "parte", 1) is None:
        return c
    mapa = getattr(buscador, "_partes_artigo", None)
    if mapa is None:
        mapa = {}
        for x in chunks:
            if getattr(x, "dispositivo_id", ""):
                mapa.setdefault(_chave_artigo(x), []).append(x)
        buscador._partes_artigo = mapa
    irmas = mapa.get(_chave_artigo(c), [])
    if len(irmas) < 2:
        return c
    from .indice import tokenizar
    q = set(tokenizar(consulta))
    corte = len(os.path.commonprefix([x.texto for x in irmas]))  # o caput repetido não conta

    def nota(x):
        return len(q & set(tokenizar(x.texto[corte:]))), x is c
    return max(irmas, key=nota)


def consultar_normas(buscador, consulta: str, k: int = 4, max_car: int = MAX_CAR,
                     historico: bool | None = None) -> tuple[str, list[dict]]:
    """historico: True inclui normas revogadas; None decide pela consulta (vigencia.pede_historico).
    Material orientativo (perguntas e respostas, guias) vai marcado como apoio, com os artigos de norma que ele cita
    no artefato (`normas`): a fonte anexada é sempre a norma (D-50)."""
    from .orientativo import orientativo
    from .rag import ENTENDIMENTOS

    res = buscador.buscar(consulta, k, historico=historico)
    if not res:
        return "Nenhum trecho encontrado.", []
    blocos, art = [], []
    for i, r in enumerate(res, 1):
        c = melhor_parte(buscador, r.chunk, consulta)
        a = _artefato(c, max_car, consulta)
        marca = _marca(c)
        if c.tipo in ENTENDIMENTOS:  # nota técnica/parecer: guarda os artigos que transcreve (D-67)
            a.update(entendimento=True, normas=[_artefato(n, max_car, consulta) for n in buscador.normas_da_orientacao(c, 5)])
        if orientativo(c.tipo):
            normas = buscador.normas_da_orientacao(c)
            a.update(orientativo=True, normas=[_artefato(n, max_car, consulta) for n in normas])
            marca += " [ORIENTAÇÃO: apoio, não é norma" + (
                f"; normas citadas: {', '.join(n.rotulo() for n in normas)}]" if normas else "]")
        blocos.append(f"[{i}] {c.rotulo()}{marca}\n{a['texto']}")
        art.append(a)
    return "\n\n".join(blocos), art


def historico_artigo(grafo, norma_id: str, artigo: str) -> str:
    if grafo is None:
        return "Ontologia não carregada."
    from . import ontologia

    artigo = str(artigo).strip().removeprefix("art.").removeprefix("art").strip()
    h = ontologia.historico_dispositivo(grafo, f"{norma_id.strip()}#art{artigo}")
    if not h:
        return f"Nenhuma alteração registrada para {norma_id}, art. {artigo} (isso não garante vigência)."
    return "\n".join(f"- {x['dispositivo'] or 'dispositivo não identificado'}: {x['tipo']} por {x['norma']} — "
                     f"{x['evidencia']}" for x in h[:15])


def relacoes_norma(grafo, norma_id: str, outra_norma_id: str = "") -> str:
    """Relações de uma norma; com `outra_norma_id`, só as entre as duas (ex.: o que a Lei 14.230 fez na 8.429).
    Alteração/revogação/inclusão vêm antes das simples citações."""
    if grafo is None:
        return "Ontologia não carregada."
    from rdflib.namespace import RDFS

    from . import ontologia

    def rot(nid):
        return str(grafo.value(ontologia.RES[f"norma/{nid.strip()}"], RDFS.label) or nid)

    rotulo, outro = rot(norma_id), rot(outra_norma_id) if outra_norma_id else ""
    rel = [r for r in ontologia.relacoes_entre_normas(grafo) if rotulo in (r["origem"], r["destino"])
           and (not outro or outro in (r["origem"], r["destino"]))]
    rel.sort(key=lambda r: " cita " in r["descricao"])  # estável: muda/revoga/inclui primeiro, citações depois
    # frase precisa: "revoga PARCIALMENTE ... : art. 3, § 1º" x "revoga INTEGRALMENTE" (nunca só "revoga")
    return "\n".join(f"- {r['descricao']}" for r in rel[:20]) or "Nenhuma relação registrada."


# "Lei 14.230/2021", "Lei nº 8.429, de 1992", "Decreto 11.129/22", "LC 101"
RX_NORMA = re.compile(r"\b(lei\s+complementar|lei|decreto-lei|decreto|dec\.?|lc|instru[çc][ãa]o\s+normativa|in|"
                      r"portaria\s+normativa|portaria)\s*(?:n[º°o.]*\s*)?(\d{1,2}\.\d{3}|\d{1,5})"
                      r"(?:\s*/\s*(\d{2,4})|,?\s+de\s+(?:\d{1,2}\s+de\s+\w+\s+de\s+)?(\d{4}))?", re.IGNORECASE)
_IDS_NORMA: dict[int, dict[str, int]] = {}


def _ids_norma(grafo) -> dict[str, int]:
    """{id da norma: nº de triplas em que aparece} — a contagem desempata o mesmo número com anos diferentes."""
    if id(grafo) not in _IDS_NORMA:
        from collections import Counter

        from . import ontologia
        pre = str(ontologia.RES["norma/"])
        cont = Counter()
        for s, _p, o in grafo:
            for x in (s, o):
                x = str(x)
                if x.startswith(pre):
                    cont[x[len(pre):].split("/")[0]] += 1
        _IDS_NORMA[id(grafo)] = dict(cont)
    return _IDS_NORMA[id(grafo)]


def normas_mencionadas(grafo, texto: str) -> list[str]:
    """IDs da ontologia das normas citadas no texto, na ordem ('Lei 14.230 alterou a Lei 8.429' ->
    ['LEI-14230-2021', 'LEI-8429-1992']). Sem ano, procura o número entre as normas da ontologia."""
    if grafo is None:
        return []
    from . import ontologia

    ids, saida = _ids_norma(grafo), []
    for tipo, num, ano2, ano4 in RX_NORMA.findall(texto or ""):
        tipo = {"dec": "decreto", "dec.": "decreto", "lc": "lei complementar", "in": "instrução normativa"}.get(
            tipo.lower(), tipo)
        ano = ano4 or ano2
        if ano and len(ano) == 2:
            ano = ("19" if int(ano) > 50 else "20") + ano
        base = ontologia.norma_id_de(tipo, num, None)
        cand = [i for i in ids if i.startswith(base + "-") and i[len(base) + 1:].isdigit()]
        achado = f"{base}-{ano}" if ano and f"{base}-{ano}" in ids else max(cand, key=ids.get, default="")
        if achado and achado not in saida:
            saida.append(achado)
    return saida
