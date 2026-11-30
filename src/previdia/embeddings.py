"""Etapa 6 (embeddings): codificadores de texto e busca semântica MANUAL (numpy), antes do FAISS.

Codificadores:
  - sentence-transformers (padrão): intfloat/multilingual-e5-small (384 d, ~120 MB, roda bem em CPU)
    outros candidatos medidos em scripts/comparar_embeddings.py (e5-base/large-instruct, bge-m3, Qwen3-Embedding,
    EmbeddingGemma). A família e5 EXIGE os prefixos "query: " e "passage: " (sem eles o desempenho cai).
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
    """sentence-transformers. Prefixos por família:
      - e5 (small/base/large): "query: " / "passage: " no texto;
      - e5 *-instruct: instrução na consulta ("Instruct: ...\nQuery: "), passagem sem prefixo;
      - demais (bge-m3, Qwen3-Embedding, EmbeddingGemma...): encode_query/encode_document, que aplicam os prompts
        configurados no próprio modelo (sem prompt configurado = texto puro).
    max_seq_length limitado a 512 tokens (igual ao e5): os trechos já são por artigo; contexto maior só deixa o
    CPU mais lento."""

    INSTRUCAO = ("Given a question about Brazilian social security law, retrieve the legal provision or official "
                 "guidance that answers it")

    def __init__(self, nome: str = "intfloat/multilingual-e5-small", dispositivo: str | None = None,
                 max_tokens: int = 512):
        from sentence_transformers import SentenceTransformer

        self.nome = nome
        self.modelo = SentenceTransformer(nome, device=dispositivo or "cpu")
        if (self.modelo.max_seq_length or 0) > max_tokens:
            self.modelo.max_seq_length = max_tokens
        self.dim = (getattr(self.modelo, "get_embedding_dimension", None)
                    or self.modelo.get_sentence_embedding_dimension)()
        n = nome.lower()
        self.familia = "e5-instruct" if "e5" in n and "instruct" in n else "e5" if "e5" in n else "prompts"

    def _cod(self, textos, tipo, **kw):
        kw.update(normalize_embeddings=True, convert_to_numpy=True)
        if self.familia == "e5":
            return self.modelo.encode([f"{tipo}: {t}" for t in textos], **kw)
        if self.familia == "e5-instruct":
            if tipo == "query":
                textos = [f"Instruct: {self.INSTRUCAO}\nQuery: {t}" for t in textos]
            return self.modelo.encode(textos, **kw)
        f = self.modelo.encode_query if tipo == "query" else self.modelo.encode_document
        return f(textos, **kw)

    def passagens(self, textos, lote=32):
        return self._cod(textos, "passage", batch_size=lote,
                         show_progress_bar=len(textos) > 200).astype("float32")

    def consulta(self, texto):
        return self._cod([texto], "query")[0].astype("float32")


class CodificadorOllama(Codificador):
    """Embedding servido pelo Ollama (/api/embed; GPU via Vulkan se o serviço tiver). Nome: "ollama:<modelo>".
    O Ollama não aplica prompts de tarefa: vão no texto, conforme o cartão de cada modelo:
      - qwen3-embedding: "Instruct: <tarefa>\\nQuery:<pergunta>"; documento puro;
      - embeddinggemma: "task: search result | query: " / "title: none | text: ";
      - snowflake-arctic-embed2: "query: " na consulta; documento puro;
      - bge-m3, granite-embedding e outros: texto puro.
    num_ctx 512 (mesmo corte dos sentence-transformers). Pesos em GGUF (F16/Q8): comparar com a versão HF
    tem essa diferença."""

    def __init__(self, nome: str, url: str | None = None, max_tokens: int = 512):
        import requests

        from .config import CFG

        self.nome, self.modelo = nome, nome.split(":", 1)[1]
        self.url = (url or CFG.llm_url).rstrip("/").removesuffix("/v1")
        self.http, self.max_tokens = requests.Session(), max_tokens
        m = self.modelo.lower()
        self.familia = ("qwen3" if "qwen3-embedding" in m else "gemma" if "embeddinggemma" in m
                        else "arctic" if "arctic-embed" in m else "puro")
        self.dim = len(self.consulta("teste"))

    def _embed(self, textos):
        r = self.http.post(f"{self.url}/api/embed", json={"model": self.modelo, "input": textos, "truncate": True,
                                                         "options": {"num_ctx": self.max_tokens},
                                                         "keep_alive": "10m"}, timeout=600)
        r.raise_for_status()
        v = np.asarray(r.json()["embeddings"], dtype="float32")
        return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-12)

    def passagens(self, textos, lote=32):
        if self.familia == "gemma":
            textos = [f"title: none | text: {t}" for t in textos]
        partes = []
        for i in range(0, len(textos), lote):
            partes.append(self._embed(textos[i:i + lote]))
            if len(textos) > 200 and (i // lote) % 20 == 0:
                print(f"   {i}/{len(textos)}", flush=True)
        return np.vstack(partes)

    def consulta(self, texto):
        if self.familia == "qwen3":
            texto = f"Instruct: {CodificadorST.INSTRUCAO}\nQuery:{texto}"
        elif self.familia == "gemma":
            texto = f"task: search result | query: {texto}"
        elif self.familia == "arctic":
            texto = f"query: {texto}"
        return self._embed([texto])[0]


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
    if nome.startswith("ollama:"):
        try:
            return CodificadorOllama(nome)
        except Exception as e:  # Ollama fora do ar ou modelo não baixado (ollama pull bge-m3)
            print(f"! Não carreguei '{nome}' ({e.__class__.__name__}: {str(e)[:100]}). Usando LSA (baseline).")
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
