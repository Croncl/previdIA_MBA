"""Representação de texto (diretriz NLP da disciplina): Zipf -> TF-IDF -> tópicos -> comparação com a taxonomia.

Sem classificação por palavra-chave rígida: os tópicos são aprendidos sem supervisão (NMF sobre TF-IDF) e só
DEPOIS comparados com os rótulos de referência da ontologia (conceitos SKOS presentes em cada artigo).
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from .indice import STOP, tokenizar

STOP_JURIDICO = STOP | set("""lei decreto inciso paragrafo caput alinea disposto termos forma hipotese casos caso
deste desta dessa desse sera serao sao podera poderao devera deverao bem ainda sobre ate apos entre art arts
redacao dada incluido revogado vide pela pelo nos nas regulamento previsto prevista previstos""".split())


def tokens(textos: list[str]) -> list[list[str]]:
    return [[w for w in tokenizar(t) if w not in STOP_JURIDICO and not w.isdigit()] for t in textos]


def zipf(textos: list[str]) -> dict:
    cont = Counter(w for ts in tokens(textos) for w in ts)
    freq = np.array(sorted(cont.values(), reverse=True), dtype=float)
    rank = np.arange(1, len(freq) + 1)
    corte = max(10, len(freq) // 2)  # ajuste na parte central (a cauda tem muito hapax)
    incl, intercepto = np.polyfit(np.log(rank[:corte]), np.log(freq[:corte]), 1)
    return {"vocabulario": len(cont), "tokens": int(freq.sum()), "inclinacao": round(float(incl), 3),
            "intercepto": float(intercepto), "hapax": sum(1 for v in cont.values() if v == 1),
            "top": cont.most_common(25), "freq": freq, "rank": rank}


def grafico_zipf(z: dict, destino: Path) -> Path:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.loglog(z["rank"], z["freq"], ".", ms=3, alpha=0.6, label="corpus")
    ax.loglog(z["rank"], np.exp(z["intercepto"]) * z["rank"] ** z["inclinacao"], "r--",
              label=f"ajuste: inclinação {z['inclinacao']}")
    ax.set_xlabel("posição (log)")
    ax.set_ylabel("frequência (log)")
    ax.set_title("Lei de Zipf no corpus normativo")
    ax.legend()
    fig.tight_layout()
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, dpi=130)
    plt.close(fig)
    return destino


def tfidf_por_grupo(textos: list[str], grupos: list[str], n: int = 12) -> dict[str, list[tuple[str, float]]]:
    """Termos mais característicos de cada norma (TF-IDF médio dos chunks do grupo)."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    vec = TfidfVectorizer(tokenizer=lambda t: t, preprocessor=lambda t: t, token_pattern=None, min_df=2,
                          ngram_range=(1, 2), sublinear_tf=True)
    x = vec.fit_transform(tokens(textos))
    voc = np.array(vec.get_feature_names_out())
    saida = {}
    for g in sorted(set(grupos)):
        idx = [i for i, gg in enumerate(grupos) if gg == g]
        media = np.asarray(x[idx].mean(axis=0)).ravel()
        top = np.argsort(-media)[:n]
        saida[g] = [(voc[i], round(float(media[i]), 4)) for i in top]
    return saida


def topicos(textos: list[str], n_topicos: int = 8, n_termos: int = 10, semente: int = 42):
    """NMF sobre TF-IDF. Devolve (termos por tópico, tópico dominante de cada chunk, matriz documento-tópico)."""
    from sklearn.decomposition import NMF
    from sklearn.feature_extraction.text import TfidfVectorizer

    vec = TfidfVectorizer(tokenizer=lambda t: t, preprocessor=lambda t: t, token_pattern=None, min_df=2,
                          max_df=0.6, ngram_range=(1, 2), sublinear_tf=True)
    x = vec.fit_transform(tokens(textos))
    n_topicos = max(2, min(n_topicos, x.shape[0] - 1, x.shape[1] - 1))
    nmf = NMF(n_components=n_topicos, random_state=semente, init="nndsvda", max_iter=400)
    w = nmf.fit_transform(x)
    voc = vec.get_feature_names_out()
    termos = [[voc[i] for i in np.argsort(-comp)[:n_termos]] for comp in nmf.components_]
    return termos, w.argmax(axis=1), w


def comparar_com_taxonomia(dominante, rotulos: list[str]) -> dict:
    """Concordância entre tópicos aprendidos e rótulos de referência (NMI/ARI) + tabela de contingência."""
    import pandas as pd
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

    mask = [r != "sem_rotulo" for r in rotulos]
    d = np.array(dominante)[mask]
    r = np.array(rotulos)[mask]
    tab = pd.crosstab(pd.Series(r, name="taxonomia"), pd.Series(d, name="tópico"))
    return {"nmi": round(float(normalized_mutual_info_score(r, d)), 3) if len(r) else None,
            "ari": round(float(adjusted_rand_score(r, d)), 3) if len(r) else None,
            "n_rotulados": int(len(r)), "contingencia": tab}


def grafico_contingencia(tab, destino: Path) -> Path:
    import matplotlib.pyplot as plt

    norm = tab.div(tab.sum(axis=1), axis=0).fillna(0)
    fig, ax = plt.subplots(figsize=(1.2 + 0.7 * tab.shape[1], 1.2 + 0.4 * tab.shape[0]))
    im = ax.imshow(norm.values, cmap="Purples", aspect="auto", vmin=0, vmax=1)
    ax.set_xticks(range(tab.shape[1]), [f"T{c}" for c in tab.columns])
    ax.set_yticks(range(tab.shape[0]), tab.index, fontsize=8)
    for i in range(tab.shape[0]):
        for j in range(tab.shape[1]):
            if tab.values[i, j]:
                ax.text(j, i, int(tab.values[i, j]), ha="center", va="center", fontsize=7)
    fig.colorbar(im, ax=ax, label="fração da linha")
    ax.set_title("Tópicos (NMF) × taxonomia de benefícios")
    fig.tight_layout()
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, dpi=130)
    plt.close(fig)
    return destino
