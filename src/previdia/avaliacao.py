"""Etapa 8 (sistemática de avaliação): recuperação e geração avaliadas SEPARADAMENTE.

Recuperação (não depende do LLM): hit@k, MRR@10, recall@5, nDCG@5, por configuração (BM25, denso, híbrido,
  híbrido + ontologia, chunking por artigo × janela fixa, embedding A × B).
Geração (depende do LLM): matriz de confusão respondível × respondeu, acerto de citação (norma + artigo),
  cobertura de palavras-chave da resposta de referência, alucinação (respondeu pergunta sem resposta no corpus),
  recusa indevida, JSON válido, latência.
Análise de erros: cada falha recebe uma causa-raiz (recuperação, geração, alucinação, citação).
Toda medição vira uma linha em results/progresso.json (padrão do LegIA0ff).
"""
from __future__ import annotations

import json
import math
import re
import statistics
import time
from pathlib import Path

from .chunking import Chunk
from .indice import sem_acento

KS = (1, 3, 5, 10)


def carregar_gabarito(caminho: Path) -> list[dict]:
    return [json.loads(ln) for ln in Path(caminho).read_text(encoding="utf-8").splitlines() if ln.strip()]


# ---------------------------------------------------------------- relevância
def relevante(item: dict, c: Chunk | dict) -> bool:
    """Chunk relevante = mesma norma e um dos artigos esperados (ou o texto da janela contém 'Art. N').
    `aceitos` (opcional): outras fontes que também respondem, por norma — ex.: a IN 128 ou um Livro que detalha o
    artigo da lei: [{"norma": "IN-128-2022", "artigos": ["196"]}]."""
    get = c.get if isinstance(c, dict) else lambda k: getattr(c, k)
    if not item.get("respondivel", True):
        return False
    pares = [(item.get("normas", [item.get("norma_id")]), item.get("artigos", []))]
    pares += [([a["norma"]], a.get("artigos", [])) for a in item.get("aceitos", [])]
    return any(_relevante_em(normas, artigos, get) for normas, artigos in pares)


def _relevante_em(normas: list, artigos: list, get) -> bool:
    norma, artigo, texto = get("norma_id"), get("artigo"), get("texto") or ""
    if norma not in normas:
        return False
    arts = [str(a).upper() for a in artigos]
    if not arts:
        return True
    if artigo and artigo.split("~")[0].upper() in arts:
        return True
    return artigo is None and any(re.search(rf"\bArt\.?\s*{re.escape(a)}\s*[º°o.\-]", texto) for a in arts)


def metricas_item(item: dict, resultados: list, n_relevantes: int) -> dict:
    rel = [relevante(item, r.chunk) for r in resultados]
    pos = next((i for i, x in enumerate(rel, 1) if x), None)
    m = {f"hit@{k}": int(pos is not None and pos <= k) for k in KS}
    m["rr"] = 1 / pos if pos and pos <= 10 else 0.0
    m["recall@5"] = (sum(rel[:5]) / min(n_relevantes, 5)) if n_relevantes else 0.0
    dcg = sum(1 / math.log2(i + 1) for i, x in enumerate(rel[:5], 1) if x)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(n_relevantes, 5) + 1))
    m["ndcg@5"] = dcg / idcg if idcg else 0.0
    m["posicao"] = pos
    return m


def avaliar_recuperacao(buscador, itens: list[dict], modo: str = "hibrido", expandir: bool = True,
                        nome: str = "") -> tuple[dict, list[dict]]:
    respondiveis = [it for it in itens if it.get("respondivel", True)]
    linhas, t0 = [], time.time()
    for it in respondiveis:
        res = buscador.buscar(it["pergunta"], 10, modo=modo, expandir=expandir)
        n_rel = sum(relevante(it, c) for c in buscador.chunks)
        linhas.append({"id": it["id"], "pergunta": it["pergunta"], "n_relevantes": n_rel,
                       "top3": [r.chunk.rotulo() for r in res[:3]], **metricas_item(it, res, n_rel)})
    n = max(len(linhas), 1)
    agg = {k: round(sum(x[k] for x in linhas) / n, 4) for k in [f"hit@{k}" for k in KS] + ["recall@5", "ndcg@5"]}
    agg["mrr@10"] = round(sum(x["rr"] for x in linhas) / n, 4)
    agg.update(n=len(linhas), s_por_consulta=round((time.time() - t0) / n, 4), config=nome or modo,
               sem_relevante_no_corpus=sum(1 for x in linhas if x["n_relevantes"] == 0))
    return agg, linhas


# ---------------------------------------------------------------- geração
def _norm(t: str) -> str:
    return sem_acento((t or "").lower())


def avaliar_geracao(rag, itens: list[dict], nome: str = "") -> tuple[dict, list[dict]]:
    linhas = []
    for it in itens:
        try:
            r = rag.responder(it["pergunta"])
            erro = ""
        except Exception as e:  # servidor fora do ar, timeout
            from .rag import Resposta
            r, erro = Resposta(it["pergunta"], "", False, motivo_abstencao="erro"), f"{type(e).__name__}: {e}"
        resp = _norm(r.resposta)
        chaves = it.get("palavras_chave", [])
        cobertura = (sum(any(_norm(a) in resp for a in k.split("|")) for k in chaves) / len(chaves)) if chaves else None
        cit_ok = None
        if it.get("respondivel", True) and r.encontrou:
            cit_ok = any(citacao_aceita(it, f) for f in r.fontes)
        recuperou = any(relevante(it, t) for t in r.trechos)
        linhas.append({"id": it["id"], "pergunta": it["pergunta"], "respondivel": it.get("respondivel", True),
                       "respondeu": r.encontrou, "citacao_ok": cit_ok, "cobertura": cobertura,
                       "recuperou_relevante": recuperou, "sim_max": r.sim_max, "segundos": r.segundos,
                       "seg_llm": r.seg_llm, "json_valido": r.json_valido, "erro": erro,
                       "resposta": r.texto_final(), "fontes": [f["rotulo"] for f in r.fontes],
                       "causa": causa_raiz(it, r.encontrou, cit_ok, recuperou, cobertura, erro)})
    return resumir_geracao(linhas, nome), linhas


def citacao_aceita(item: dict, fonte: dict) -> bool:
    """Fonte citada = norma e artigo esperados, ou uma das fontes alternativas `aceitos` do gabarito (a mesma regra
    da relevância na recuperação; antes a geração só aceitava a principal e punia quem citava a alternativa)."""
    pares = [(set(item.get("normas", [item.get("norma_id")])), item.get("artigos", []))]
    pares += [({a["norma"]}, a.get("artigos", [])) for a in item.get("aceitos", [])]
    art = (fonte.get("artigo") or "").upper()
    return any(fonte["norma_id"] in normas and (not arts or art in {str(a).upper() for a in arts})
               for normas, arts in pares)


def carregar_gabarito_ampliado(pasta: Path) -> list[dict]:
    """Gabarito + propostas (p01-p12, aprovadas no checklist, D-39) + reservadas DIRBEN (artigo da própria
    resposta oficial, D-41), sem perguntas repetidas. Usado para escolher modelo (D-48)."""
    itens, vistos = [], set()
    for arq in ("perguntas.jsonl", "perguntas_propostas.jsonl", "perguntas_propostas_dirben.jsonl"):
        p = Path(pasta) / arq
        for it in (carregar_gabarito(p) if p.exists() else []):
            if it["id"] not in vistos and it["pergunta"] not in vistos:
                vistos.update((it["id"], it["pergunta"]))
                itens.append(it)
    return itens


def causa_raiz(it, respondeu, cit_ok, recuperou, cobertura, erro) -> str:
    if erro:
        return "erro_execucao"
    if not it.get("respondivel", True):
        return "ok" if not respondeu else "alucinacao"
    if not respondeu:
        return "recusa_indevida_recuperacao" if not recuperou else "recusa_indevida_geracao"
    if not cit_ok:
        return "citacao_errada_recuperacao" if not recuperou else "citacao_errada_geracao"
    if cobertura is not None and cobertura < 0.5:
        return "resposta_incompleta"
    return "ok"


def resumir_geracao(linhas: list[dict], nome: str = "") -> dict:
    resp = [x for x in linhas if x["respondivel"]]
    nresp = [x for x in linhas if not x["respondivel"]]
    vp = sum(x["respondeu"] for x in resp)          # respondível e respondeu
    fn = len(resp) - vp                              # respondível e recusou
    fp = sum(x["respondeu"] for x in nresp)          # sem resposta no corpus e respondeu (alucinação)
    vn = len(nresp) - fp                             # sem resposta e recusou (abstenção correta)
    cits = [x["citacao_ok"] for x in resp if x["citacao_ok"] is not None]
    cobs = [x["cobertura"] for x in resp if x["cobertura"] is not None and x["respondeu"]]
    segs = [x["segundos"] for x in linhas if not x["erro"]]
    acertos = sum(x["causa"] == "ok" for x in linhas)
    return {"config": nome, "n": len(linhas), "acerto_geral": round(acertos / max(len(linhas), 1), 4),
            "matriz": {"vp": vp, "fn": fn, "fp": fp, "vn": vn},
            "abstencao_correta": round(vn / max(len(nresp), 1), 4),
            "taxa_alucinacao": round(fp / max(len(nresp), 1), 4),
            "recusa_indevida": round(fn / max(len(resp), 1), 4),
            "citacao_correta": round(sum(cits) / max(len(cits), 1), 4),
            "cobertura_media": round(statistics.mean(cobs), 4) if cobs else None,
            "json_valido": round(sum(x["json_valido"] for x in linhas) / max(len(linhas), 1), 4),
            "mediana_s": round(statistics.median(segs), 2) if segs else None,
            "erros": sum(bool(x["erro"]) for x in linhas),
            "causas": {c: sum(x["causa"] == c for x in linhas) for c in sorted({x["causa"] for x in linhas})}}


CRITERIOS = {"acerto_geral_min": 0.80, "abstencao_min": 0.80, "citacao_min": 0.85, "mediana_s_max": 60.0,
             "erros_max": 1}


def aprovar(m: dict, c: dict = CRITERIOS) -> tuple[bool, list[str]]:
    falhas = []
    if m["acerto_geral"] < c["acerto_geral_min"]:
        falhas.append(f"acerto {m['acerto_geral']:.0%} < {c['acerto_geral_min']:.0%}")
    if m["abstencao_correta"] < c["abstencao_min"]:
        falhas.append(f"abstenção {m['abstencao_correta']:.0%} < {c['abstencao_min']:.0%}")
    if m["citacao_correta"] < c["citacao_min"]:
        falhas.append(f"citação {m['citacao_correta']:.0%} < {c['citacao_min']:.0%}")
    if m["mediana_s"] and m["mediana_s"] > c["mediana_s_max"]:
        falhas.append(f"mediana {m['mediana_s']} s > {c['mediana_s_max']} s")
    if m["erros"] > c["erros_max"]:
        falhas.append(f"{m['erros']} erros")
    return not falhas, falhas


def calibrar_limiar(sims_resp: list[float], sims_nresp: list[float], recall_min: float = 1.0,
                    folga: float = 0.01) -> tuple[float, float]:
    """Limiar de similaridade da abstenção antecipada (sem LLM): barra o máximo de perguntas sem resposta SEM recusar
    mais respondíveis do que `recall_min` permite. Maximizar a acurácia balanceada recusava perguntas válidas: fora do
    tema e válidas se sobrepõem na similaridade (ex.: aposentadoria do INSS 0,76 x prevaricação 0,57), então o filtro
    fino fica com o modelo (prompt, regra 10). O limiar fica no meio do intervalo entre a respondível mais baixa
    mantida e a não respondível logo abaixo dela; sem nenhuma abaixo, `folga` abaixo da respondível."""
    if not sims_resp:
        return 0.0, 0.0
    pos = sorted(sims_resp)
    p = pos[min(int((1 - recall_min) * len(pos) + 1e-9), len(pos) - 1)]
    abaixo = [s for s in sims_nresp if s < p]
    t = (p + max(abaixo)) / 2 if abaixo else p - folga
    tpr = sum(s >= t for s in sims_resp) / len(sims_resp)
    tnr = sum(s < t for s in sims_nresp) / max(len(sims_nresp), 1)
    return t, (tpr + tnr) / 2


# ---------------------------------------------------------------- registro e gráficos
def registrar(experimento: str, etapa: str, metricas: dict, caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    hist = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else []
    hist = [h for h in hist if h["experimento"] != experimento]
    hist.append({"experimento": experimento, "etapa": etapa, "quando": time.strftime("%Y-%m-%d %H:%M"),
                 "metricas": metricas})
    caminho.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")


def _salvar(fig, destino: Path) -> Path:
    import matplotlib.pyplot as plt

    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(destino, dpi=130)
    plt.close(fig)
    return destino


def grafico_recuperacao(configs: list[dict], destino: Path) -> Path:
    import matplotlib.pyplot as plt

    metr = ["hit@1", "hit@3", "hit@5", "mrr@10", "ndcg@5"]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    larg = 0.8 / len(configs)
    for j, c in enumerate(configs):
        xs = [i + j * larg for i in range(len(metr))]
        b = ax.bar(xs, [c[m] for m in metr], larg, label=c["config"])
        ax.bar_label(b, fmt="%.2f", fontsize=7, padding=1)
    ax.set_xticks([i + 0.4 - larg / 2 for i in range(len(metr))], metr)
    ax.set_ylim(0, 1.15)
    ax.set_ylabel("valor (0-1)")
    ax.set_title("Recuperação por configuração (perguntas respondíveis)")
    ax.legend(fontsize=8, ncols=min(len(configs), 3))
    ax.spines[["top", "right"]].set_visible(False)
    return _salvar(fig, destino)


def grafico_matriz(m: dict, destino: Path, titulo: str = "") -> Path:
    import matplotlib.pyplot as plt
    import numpy as np

    mat = np.array([[m["matriz"]["vp"], m["matriz"]["fn"]], [m["matriz"]["fp"], m["matriz"]["vn"]]])
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    ax.imshow(mat, cmap="Blues")
    for (i, j), v in np.ndenumerate(mat):
        ax.text(j, i, str(v), ha="center", va="center", fontsize=16,
                color="white" if v > mat.max() / 2 else "black")
    ax.set_xticks([0, 1], ["respondeu", "absteve-se"])
    ax.set_yticks([0, 1], ["tem resposta\nno corpus", "sem resposta\nno corpus"])
    ax.set_title(titulo or f"Matriz de confusão — {m['config']}", fontsize=10)
    return _salvar(fig, destino)


def grafico_limiar(sims_resp, sims_nresp, limiar, destino: Path) -> Path:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.hist(sims_resp, bins=15, alpha=0.7, label="respondíveis")
    ax.hist(sims_nresp, bins=15, alpha=0.7, label="não respondíveis")
    ax.axvline(limiar, color="black", ls="--", label=f"limiar = {limiar:.3f}")
    ax.set_xlabel("similaridade máxima (cosseno do 1º trecho)")
    ax.set_ylabel("perguntas")
    ax.set_title("Separação respondível × não respondível pela similaridade")
    ax.legend()
    ax.spines[["top", "right"]].set_visible(False)
    return _salvar(fig, destino)


def grafico_causas(resumos: list[dict], destino: Path) -> Path:
    import matplotlib.pyplot as plt

    causas = sorted({c for r in resumos for c in r["causas"] if c != "ok"}) or ["(sem falhas)"]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    larg = 0.8 / len(resumos)
    for j, r in enumerate(resumos):
        ax.barh([i + j * larg for i in range(len(causas))], [r["causas"].get(c, 0) for c in causas], larg,
                label=r["config"])
    ax.set_yticks([i + 0.4 - larg / 2 for i in range(len(causas))], causas, fontsize=8)
    ax.set_xlabel("perguntas")
    ax.set_title("Análise de erros: causa-raiz das falhas")
    ax.legend(fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    return _salvar(fig, destino)


def grafico_modelos(resumos: list[dict], destino: Path) -> Path:
    import matplotlib.pyplot as plt

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.8))
    nomes = [r["config"] for r in resumos]
    x = range(len(nomes))
    larg = 0.27
    for j, metr in enumerate(["acerto_geral", "abstencao_correta", "citacao_correta"]):
        a1.bar([i + j * larg for i in x], [r[metr] for r in resumos], larg, label=metr)
    a1.set_xticks([i + larg for i in x], nomes, rotation=15, fontsize=8)
    a1.set_ylim(0, 1.1)
    a1.legend(fontsize=7)
    a1.set_title("Qualidade por modelo")
    a2.bar(nomes, [r["mediana_s"] or 0 for r in resumos], color="#6b7280")
    a2.set_ylabel("segundos (mediana)")
    a2.set_title("Latência por modelo")
    a2.tick_params(axis="x", rotation=15, labelsize=8)
    for a in (a1, a2):
        a.spines[["top", "right"]].set_visible(False)
    return _salvar(fig, destino)
