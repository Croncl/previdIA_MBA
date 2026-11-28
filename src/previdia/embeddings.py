"""Etapa 6 (embeddings): codificadores de texto e busca semântica MANUAL (numpy), antes do FAISS.

Codificadores:
  - sentence-transformers (padrão): intfloat/multilingual-e5-small (384 d, ~120 MB, roda bem em CPU)
    comparar com intfloat/multilingual-e5-base (768 d) e BAAI/bge-m3 (1024 d, 8k tokens, mais lento).
    A família e5 EXIGE os prefixos "query: " e "passage: " (sem eles o desempenho cai).
  - "lsa" (TF-IDF + SVD): baseline clássico, sem download. Serve para comparação e para testes offline.
Todos devolvem vetores normalizados (norma 1): produto interno = cosseno, como o FAISS IndexFlatIP espera.
"""
from __future__ import annotations

import time

import numpy as np


class Codificador:
    nome: str
    dim: int

    def passagens(self, textos: list[str], lote: int = 32) -> np.ndarray: ...
    def consulta(self, texto: str) -> np.ndarray: ...


class CodificadorST(Codificador):
    def __init__(self, nome: str = "intfloat/multilingual-e5-small", dispositivo: str | None = None):
        from sentence_transformers import SentenceTransformer

        self.nome = nome
        self.modelo = SentenceTransformer(nome, device=dispositivo or "cpu")
        self.dim = self.modelo.get_sentence_embedding_dimension()
        self.e5 = "e5" in nome.lower()

    def _pref(self, textos, tipo):
        return [f"{tipo}: {t}" for t in textos] if self.e5 else textos

    def passagens(self, textos, lote=32):
        v = self.modelo.encode(self._pref(textos, "passage"), batch_size=lote, normalize_embeddings=True,
                               show_progress_bar=len(textos) > 200, convert_to_numpy=True)
        return v.astype("float32")

    def consulta(self, texto):
        return self.modelo.encode(self._pref([texto], "query"), normalize_embeddings=True,
                                  convert_to_numpy=True)[0].astype("float32")


class CodificadorLSA(Codificador):
    """TF-IDF (palavras + bigramas) reduzido por SVD. Precisa de fit no corpus."""

    def __init__(self, dim: int = 256):
        self.nome, self.dim, self._ok = "lsa-tfidf-svd", dim, False

    def ajustar(self, textos: list[str]):
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True, strip_accents="unicode",
                                     lowercase=True)
        x = self.tfidf.fit_transform(textos)
        self.dim = max(2, min(self.dim, x.shape[1] - 1, x.shape[0] - 1))
        self.svd = TruncatedSVD(self.dim, random_state=42).fit(x)
        self._ok = True
        return self

    def _vet(self, textos):
        v = self.svd.transform(self.tfidf.transform(textos)).astype("float32")
        v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-12
        return v

    def passagens(self, textos, lote=32):
        if not self._ok:
            self.ajustar(textos)
        return self._vet(textos)

    def consulta(self, texto):
        return self._vet([texto])[0]


def criar_codificador(nome: str) -> Codificador:
    if nome.lower() in ("lsa", "tfidf", "lsa-tfidf-svd"):
        return CodificadorLSA()
    try:
        return CodificadorST(nome)
    except Exception as e:  # sem internet na 1ª execução, modelo inexistente...
        print(f"! Não carreguei '{nome}' ({e.__class__.__name__}: {str(e)[:100]}). Usando LSA (baseline).")
        return CodificadorLSA()


def codificar_corpus(cod: Codificador, textos: list[str]) -> tuple[np.ndarray, float]:
    t0 = time.time()
    v = cod.passagens(textos)
    return v, time.time() - t0


def busca_manual(vq: np.ndarray, matriz: np.ndarray, k: int = 5) -> list[tuple[int, float]]:
    """Busca semântica 'na mão': cosseno = produto interno de vetores normalizados; ordena e pega top-k."""
    sims = matriz @ vq
    idx = np.argpartition(-sims, min(k, len(sims) - 1))[:k]
    idx = idx[np.argsort(-sims[idx])]
    return [(int(i), float(sims[i])) for i in idx]
