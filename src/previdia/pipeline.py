"""Atalhos de ponta a ponta usados pelos scripts, pelo notebook e pelo Gradio."""
from __future__ import annotations

import json
from pathlib import Path

from . import chunking, corpus, ontologia, vigencia
from .config import CFG
from .embeddings import criar_codificador
from .indice import Buscador
from .rag import RAG


def configurar_buscador(buscador: Buscador) -> Buscador:
    """Ajustes de busca do sistema (peso por tipo de norma, limite por norma e por artigo, peso das alteradoras).
    O notebook usa a mesma função: sem ela, os números saem de uma busca diferente da que o sistema faz."""
    buscador.pesos_tipo, buscador.max_por_norma, buscador.max_por_artigo = \
        CFG.pesos_tipo, CFG.max_por_norma, CFG.max_por_artigo
    buscador.peso_alteradora = CFG.peso_alteradora
    return buscador


def construir(estrategia: str = "artigo", emb: str | None = None, docs: list[dict] | None = None,
              pasta_indice: Path | None = None, salvar: bool = True):
    """documentos JSON -> chunks -> embeddings -> FAISS + BM25 -> ontologia. Devolve (chunks, buscador, grafo)."""
    docs = docs if docs is not None else corpus.carregar_documentos()
    if not docs:
        raise FileNotFoundError("Nenhum documento em data/normativos/*/documentos. Rode scripts/baixar_corpus.py")
    try:
        fontes = corpus.carregar_fontes()
    except FileNotFoundError:
        fontes = []
    vigencia.aplicar_metadados(docs, fontes)
    chunks = chunking.gerar_chunks(docs, estrategia)
    cod = criar_codificador(emb or CFG.emb_modelo)
    buscador = Buscador(chunks, cod, expansor=ontologia.Expansor())
    configurar_buscador(buscador)
    grafo = ontologia.construir(chunks, fontes)
    if salvar:
        chunking.salvar_chunks(chunks, CFG.arq_chunks)
        buscador.salvar(pasta_indice or CFG.dir_indice)
        ontologia.salvar(grafo, CFG.arq_ontologia)
    return chunks, buscador, grafo


def construir_ontologia(estrategia: str = "artigo", salvar: bool = True):
    """Só documentos -> chunks -> ontologia (sem embeddings nem FAISS): para regenerar o grafo depois de mudar a
    extração de relações, sem refazer o índice. Os chunk_id são determinísticos, então casam com o índice salvo."""
    docs = corpus.carregar_documentos()
    try:
        fontes = corpus.carregar_fontes()
    except FileNotFoundError:
        fontes = []
    vigencia.aplicar_metadados(docs, fontes)
    grafo = ontologia.construir(chunking.gerar_chunks(docs, estrategia), fontes)
    if salvar:
        ontologia.salvar(grafo, CFG.arq_ontologia)
    return grafo


def carregar(pasta_indice: Path | None = None, llm=None, limiar: float | None = None):
    """Abre o índice salvo + ontologia. Devolve (rag, grafo)."""
    pasta = pasta_indice or CFG.dir_indice
    meta = json.loads((pasta / "indice_meta.json").read_text(encoding="utf-8"))
    cod = criar_codificador(meta["codificador"])
    buscador = Buscador.carregar(pasta, cod, expansor=ontologia.Expansor())
    configurar_buscador(buscador)
    grafo = ontologia.carregar(CFG.arq_ontologia) if CFG.arq_ontologia.exists() else None
    calib = CFG.dir_resultados / "limiar.json"
    if limiar is None:
        limiar = json.loads(calib.read_text())["limiar"] if calib.exists() else CFG.limiar_abstencao
    return RAG(buscador, llm, k=CFG.k, limiar=limiar), grafo
