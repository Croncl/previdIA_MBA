"""Assuntos das conversas salvas, para recomendar juntar (ou não) conversas. Rápido e local: sem modelo de linguagem.

Cada conversa vira (a) os conceitos da ontologia citados nas PERGUNTAS (procedimentos, penalidades, prescrição,
comissão...) e (b) as palavras de conteúdo das perguntas. Duas conversas:
  * mesmo procedimento (ex.: as duas falam de sindicância acusatória) ou muitas palavras em comum -> recomenda juntar;
  * procedimentos diferentes e nada em comum (PAD x PAR) -> recomenda manter separadas;
  * o resto -> pouco em comum (decisão do usuário).
"""
from __future__ import annotations

from collections import Counter

from .dominio import TAXONOMIA_CORREICIONAL
from .indice import tokenizar
from .ontologia import TAXONOMIA, conceitos_do_texto

# palavras que aparecem em quase toda pergunta e não dizem o assunto
GENERICAS = {"qual", "quais", "como", "quando", "onde", "pode", "posso", "deve", "prazo", "sobre", "caso", "ser",
             "existe", "diferenca", "entre", "regra", "regras", "lei", "artigo", "art", "servidor", "resuma",
             "conversa", "resumo", "favor", "explique", "quero", "saber", "isso", "esse", "essa"}


def _procedimento(cid: str) -> bool:
    """Procedimento instaurável (IPS, PAD sumário, PAR...); os agrupadores ("procedimento acusatório") não contam."""
    from .dominio import _AGRUPADORES
    d = TAXONOMIA_CORREICIONAL.get(cid)
    return bool(d and d.get("classe") == "Procedimento" and d.get("broader") and cid not in _AGRUPADORES)


def assuntos(conversa: dict) -> dict:
    perguntas = " ".join(m["content"] for m in conversa.get("mensagens", []) if m.get("role") == "user")
    conceitos = Counter()
    for ln in perguntas.split("\n"):
        for c in conceitos_do_texto(ln):
            conceitos[c] += 1
    for c in list(conceitos):  # hipótese (abandono de cargo) herda o procedimento (rito sumário)
        pai = TAXONOMIA_CORREICIONAL.get(c, {}).get("broader")
        if pai and _procedimento(pai) and pai not in conceitos:
            conceitos[pai] = conceitos[c]
    palavras = {w for w in tokenizar(perguntas) if w not in GENERICAS and len(w) > 3 and not w.isdigit()}
    return {"id": conversa.get("id"), "titulo": conversa.get("titulo", ""),
            "conceitos": [c for c, _ in conceitos.most_common()],
            "procedimentos": [c for c, _ in conceitos.most_common() if _procedimento(c)],
            "palavras": palavras}


def rotulo(cid: str) -> str:
    return TAXONOMIA.get(cid, {}).get("pref", cid)


def comparar(conversas: list[dict]) -> dict:
    """Recomendação para um conjunto de conversas marcadas."""
    a = [assuntos(c) for c in conversas]
    comuns = set(a[0]["conceitos"]).intersection(*[x["conceitos"] for x in a[1:]]) if a else set()
    procs = [set(x["procedimentos"]) for x in a]
    proc_comum = set.intersection(*procs) if procs and all(procs) else set()
    pal_comuns = set.intersection(*[x["palavras"] for x in a]) if a else set()
    uniao = set.union(*[x["palavras"] for x in a]) if a else set()
    jaccard = len(pal_comuns) / len(uniao) if uniao else 0.0
    if proc_comum or (comuns and jaccard >= 0.15) or jaccard >= 0.3:
        rec = "juntar"
        motivo = "Mesmo assunto: " + "; ".join(rotulo(c) for c in (proc_comum or comuns)) if (proc_comum or comuns) \
            else f"Perguntas parecidas ({', '.join(sorted(pal_comuns)[:5])})."
    elif all(procs) and not proc_comum and not comuns and jaccard < 0.1:
        rec = "separar"
        motivo = "Assuntos diferentes: " + " × ".join(rotulo(x["procedimentos"][0]) for x in a) + \
                 ". Talvez seja melhor manter separadas."
    else:
        rec = "neutro"
        motivo = ("Pouco em comum" + (f" (em comum: {', '.join(rotulo(c) for c in comuns)})" if comuns else "")
                  + ". Junte se fizerem parte do mesmo caso.")
    return {"recomendacao": rec, "motivo": motivo, "similaridade": round(jaccard, 2),
            "conversas": [{"id": x["id"], "titulo": x["titulo"], "assuntos": [rotulo(c) for c in x["conceitos"][:4]]}
                          for x in a]}


def sugestoes(conversas: list[dict], minimo: int = 2) -> list[dict]:
    """Grupos de conversas que tratam do mesmo procedimento (ou do mesmo conceito, se não houver procedimento)."""
    a = [assuntos(c) for c in conversas]
    grupos: dict[str, list[dict]] = {}
    for x in a:
        chave = (x["procedimentos"] or x["conceitos"] or [None])[0]
        if chave:
            grupos.setdefault(chave, []).append(x)
    saida = [{"assunto": rotulo(cid), "ids": [x["id"] for x in xs], "titulos": [x["titulo"] for x in xs]}
             for cid, xs in grupos.items() if len(xs) >= minimo]
    return sorted(saida, key=lambda g: -len(g["ids"]))
