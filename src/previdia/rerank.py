"""Reordenação (reranker) dos trechos candidatos com um cross-encoder multilíngue, local (CPU).

A busca híbrida (FAISS + BM25 + RRF) acha bem os candidatos, mas a ORDEM entre eles é aproximada: os vetores comparam
pergunta e trecho separadamente. O cross-encoder lê pergunta e trecho JUNTOS e dá uma nota de relevância; aplicado
aos N primeiros (padrão 20), costuma melhorar o acerto no 1º lugar. Custo: alguns décimos de segundo a poucos
segundos por pergunta na CPU, conforme o modelo (docs/MODELOS.md, D-65).

Configuração: RAG_RERANKER=<modelo do Hugging Face> (vazio = desligado), RAG_RERANK_N, RAG_RERANK_PESO_TIPO
(true = a nota do reranker é multiplicada pelo peso da hierarquia normativa, para um manual não passar à frente da
lei só por ser mais "parecido" com a pergunta).
"""
from __future__ import annotations

import threading

import numpy as np


class Reordenador:
    def __init__(self, modelo: str, n: int = 20, max_car: int = 1500, peso_tipo: bool = True):
        self.nome, self.n, self.max_car, self.peso_tipo = modelo, n, max_car, peso_tipo
        self._modelo = None
        self._falhou = ""  # modelo indisponível (sem internet na 1ª vez, sem sentence-transformers): busca sem reordenar
        self._trava = threading.Lock()

    def _carregar(self):
        with self._trava:
            if self._modelo is None:
                from sentence_transformers import CrossEncoder
                self._modelo = CrossEncoder(self.nome, max_length=512, device="cpu")
        return self._modelo

    def pontuar(self, pergunta: str, textos: list[str]) -> np.ndarray:
        if not textos:
            return np.zeros(0)
        m = self._carregar()
        notas = m.predict([(pergunta, t[: self.max_car]) for t in textos], batch_size=16, show_progress_bar=False)
        notas = np.asarray(notas, dtype=np.float64).reshape(len(textos), -1)[:, -1]
        if notas.min() < 0 or notas.max() > 1:  # logits -> (0, 1), para poder multiplicar pelo peso da hierarquia
            notas = 1 / (1 + np.exp(-notas))
        return notas

    def reordenar(self, pergunta: str, ordem: list[tuple[int, float]], chunks: list, pesos_tipo: dict | None = None,
                  citadas: set | None = None) -> list[tuple[int, float]]:
        """ordem = [(índice do trecho, nota da fusão)] já ordenada; reordena os n primeiros pela nota do reranker.
        Se o modelo não carregar, devolve a ordem da fusão (a busca continua funcionando) e avisa uma vez."""
        if self._falhou:
            return ordem
        topo, resto = ordem[: self.n], ordem[self.n:]
        try:
            notas = self.pontuar(pergunta, [chunks[i].texto_indexado for i, _ in topo])
        except Exception as e:  # noqa: BLE001
            import sys
            self._falhou = f"{type(e).__name__}: {e}"
            print(f"aviso: reordenação desligada ({self.nome} indisponível: {self._falhou[:160]})", file=sys.stderr)
            return ordem
        if self.peso_tipo and pesos_tipo:
            citadas = citadas or set()
            notas = np.array([s * (1.0 if chunks[i].norma_id in citadas else pesos_tipo.get(chunks[i].tipo, 1.0))
                              for (i, _), s in zip(topo, notas)])
        novo = sorted(((i, float(s)) for (i, _), s in zip(topo, notas)), key=lambda x: -x[1])
        return novo + resto
