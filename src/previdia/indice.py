"""Etapa 7 (FAISS) + busca híbrida herdada do LegIA0ff (BM25 + vetores, fusão RRF).

  FAISS IndexFlatIP (busca exata; vetores normalizados -> produto interno = cosseno). Com < 50 mil chunks,
  o Flat é exato e rápido em CPU; IVF/HNSW só compensariam em corpus muito maior.
  BM25 (rank_bm25): pega números e termos exatos ("art. 25", "180 contribuições") que o denso perde.
  Referência explícita: "art. 25 da Lei 8.213" vira busca exata por metadado (3ª lista do RRF).
  Expansão por ontologia: sinônimos SKOS ("auxílio-doença" <-> "auxílio por incapacidade temporária").
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .chunking import Chunk
from .texto import sem_acento  # avaliacao e transparencia ainda importam daqui

RRF_K = 60
STOP = set("""a o as os um uma de do da dos das em no na nos nas por pelo pela pelos pelas para com sem e ou que se
como quando onde qual quais quem ao aos à às é são ser foi há ter tem isso esse essa este esta seu sua seus suas
me eu meu minha lhe mais muito também já não sim nº n art arts""".split())


def tokenizar(texto: str) -> list[str]:
    t = sem_acento(texto.lower())
    t = re.sub(r"(\d)\.(\d{3})", r"\1\2", t)  # 8.213 -> 8213
    return [w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", t) if w not in STOP and len(w) > 1]


class BM25Rapido:
    """BM25 Okapi com a MESMA fórmula do rank_bm25 (k1=1,5, b=0,75, IDF negativo -> epsilon x IDF médio), em matriz
    esparsa pré-calculada: get_scores vira uma multiplicação matriz x vetor em vez de um laço Python por documento.
    Resultados idênticos ao rank_bm25 (tests/test_indice_rapido.py), dezenas de vezes mais rápido em corpus grande."""

    def __init__(self, corpus: list[list[str]], k1: float = 1.5, b: float = 0.75, epsilon: float = 0.25):
        from scipy.sparse import csc_matrix

        self.vocab: dict[str, int] = {}
        linhas, cols, tfs = [], [], []
        tamanhos = np.zeros(len(corpus), dtype=np.float64)
        df = []
        for d, toks in enumerate(corpus):
            tamanhos[d] = len(toks)
            contagem: dict[int, int] = {}
            for w in toks:
                j = self.vocab.setdefault(w, len(self.vocab))
                contagem[j] = contagem.get(j, 0) + 1
            for j, tf in contagem.items():
                linhas.append(d)
                cols.append(j)
                tfs.append(tf)
                if j >= len(df):
                    df.extend([0] * (j - len(df) + 1))
                df[j] += 1
        n = max(len(corpus), 1)
        media = tamanhos.mean() if len(corpus) else 0.0
        df = np.asarray(df, dtype=np.float64)
        idf = np.log(n - df + 0.5) - np.log(df + 0.5)
        idf_medio = idf.sum() / len(idf) if len(idf) else 0.0
        self.idf = np.where(idf < 0, epsilon * idf_medio, idf)
        tf = np.asarray(tfs, dtype=np.float64)
        dl = tamanhos[np.asarray(linhas, dtype=np.int64)] if linhas else np.zeros(0)
        pesos = tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / (media or 1.0)))
        self.matriz = csc_matrix((pesos, (linhas, cols)), shape=(len(corpus), len(self.vocab)))
        self.n_docs = len(corpus)

    def get_scores(self, consulta: list[str]) -> np.ndarray:
        pesos: dict[int, float] = {}
        for w in consulta:  # palavra repetida na consulta soma de novo (como no rank_bm25)
            j = self.vocab.get(w)
            if j is not None:
                pesos[j] = pesos.get(j, 0.0) + self.idf[j]
        if not pesos:
            return np.zeros(self.n_docs)
        cols = np.fromiter(pesos.keys(), dtype=np.int64)
        return np.asarray(self.matriz[:, cols] @ np.fromiter(pesos.values(), dtype=np.float64)).ravel()


@dataclass
class Resultado:
    chunk: Chunk
    score: float
    rank: int
    origem: dict = field(default_factory=dict)  # {"denso": (pos, sim), "bm25": (pos, score), "ref": ...}

    def para_dict(self) -> dict:
        return {"rank": self.rank, "score": round(self.score, 4), "rotulo": self.chunk.rotulo(),
                "origem": self.origem, **{k: v for k, v in asdict(self.chunk).items() if k != "texto_indexado"}}


RX_REF_ART = re.compile(r"\bart(?:igo)?s?\.?\s*(\d{1,4}(?:\.\d{3})?(?:\s*-\s*[A-Z])?)", re.IGNORECASE)
RX_REF_NORMA = re.compile(
    r"\b(lei complementar|lc|lei|decreto|in|instru[çc][ãa]o normativa|ec|emenda constitucional|portaria conjunta|"
    r"portaria|nota t[ée]cnica|nt|of[íi]cio[- ]circular|memorando[- ]circular|s[úu]mula vinculante|s[úu]mula|sv|"
    r"parecer|tema|enunciado|resolu[çc][ãa]o|adi|adc|adpf|ado)"
    r"\s*(?:n[º°o.]*\s*)?(\d{1,3}(?:\.\d{3})*|\d+)", re.IGNORECASE)
# primeira palavra do tipo citado -> prefixos de tipo aceitos (desempate quando dois documentos têm o mesmo número)
_TIPO_CITADO = {"lc": "lei complementar", "in": "instrução normativa", "ec": "emenda constitucional",
                "nt": "nota técnica", "sv": "súmula vinculante"}


APELIDOS = [  # nome usual -> norma_id (só vale se a norma estiver no acervo)
    # "BPC/LOAS" é o nome do benefício, não citação da lei: só "da LOAS", "na LOAS", "a LOAS"...
    (re.compile(r"(?<!BPC/)(?<!BPC-)(?<!BPC )\bLOAS\b|lei org[âa]nica da assist[êe]ncia social", re.I), "LEI-8742-1993"),
    (re.compile(r"\bPBPS\b|lei de benef[íi]cios|plano de benef[íi]cios", re.I), "LEI-8213-1991"),
    (re.compile(r"\bPCSS\b|lei de custeio|plano de custeio", re.I), "LEI-8212-1991"),
    (re.compile(r"\bRPS\b|regulamento da previd[êe]ncia", re.I), "DEC-3048-1999"),
    (re.compile(r"reforma da previd[êe]ncia", re.I), "EC-103-2019"),
    (re.compile(r"estatuto da pessoa com defici[êe]ncia|\bLBI\b", re.I), "LEI-13146-2015"),
]


def catalogo_numeros(chunks: list[Chunk]) -> tuple[dict[str, dict[str, str]], set[str]]:
    """Número da norma -> {norma_id: tipo}, e os norma_id do acervo. Percorre todos os trechos: o Buscador monta
    uma vez e reaproveita (antes era refeito a cada chamada, 7 vezes por pergunta)."""
    por_numero: dict[str, dict[str, str]] = {}
    for c in chunks:
        por_numero.setdefault(c.numero.replace(".", ""), {})[c.norma_id] = c.tipo
    return por_numero, {c.norma_id for c in chunks}


def referencias(pergunta: str, chunks: list[Chunk],
                catalogo: tuple[dict[str, dict[str, str]], set[str]] | None = None) -> tuple[set[str], str | None]:
    """Normas e artigo citados explicitamente na pergunta (número + tipo: "Súmula 340" não vira a Lei 340)."""
    por_numero, no_acervo = catalogo or catalogo_numeros(chunks)
    normas = set()
    for m in RX_REF_NORMA.finditer(pergunta):
        cands = por_numero.get(m.group(2).replace(".", ""), {})
        if not cands:
            continue
        citado = sem_acento(_TIPO_CITADO.get(m.group(1).lower(), m.group(1).lower()))
        mesmos = {n for n, t in cands.items() if sem_acento(t.lower()).startswith(citado.split()[0])}
        normas |= mesmos or (set(cands) if len(cands) == 1 else set())
    if any(rx.search(pergunta) for rx, _ in APELIDOS):
        normas |={nid for rx, nid in APELIDOS if rx.search(pergunta) and nid in no_acervo}
    m = RX_REF_ART.search(pergunta)
    art = re.sub(r"\s", "", m.group(1)).replace(".", "").upper() if m else None
    return normas, art


class Buscador:
    def __init__(self, chunks: list[Chunk], codificador, vetores: np.ndarray | None = None, expansor=None):
        import faiss
        BM25Okapi = BM25Rapido  # noqa: N806 (mesma fórmula do rank_bm25, em matriz esparsa)

        self.chunks, self.cod, self.expansor = chunks, codificador, expansor
        self.pesos_tipo: dict[str, float] = {}  # vazio = sem peso por tipo de norma
        self.max_por_norma = 0  # 0 = sem limite de trechos da mesma norma no top-k
        self.max_por_artigo = 0  # 0 = sem limite de partes do mesmo artigo no top-k
        self.peso_alteradora = 1.0  # < 1 rebaixa normas com papel "alteradora"
        self.reordenador = None  # rerank.Reordenador (cross-encoder) ou None
        t0 = time.time()
        self.vetores = vetores if vetores is not None else codificador.passagens([c.texto_indexado for c in chunks])
        self.t_embed = time.time() - t0
        self.indice = faiss.IndexFlatIP(self.vetores.shape[1])
        self.indice.add(self.vetores)
        self.bm25 = BM25Okapi([tokenizar(c.texto_indexado) for c in chunks])
        self._por_artigo: dict[tuple[str, str], list[int]] = {}
        self._revogados = {i for i, c in enumerate(chunks) if not getattr(c, "vigente", True)}
        self.incluir_revogadas = False  # True = sempre; False = só quando a pergunta pede (vigencia.pede_historico)
        # BM25 só dos vigentes: as estatísticas de raridade (IDF) não podem mudar porque há normas revogadas no acervo
        self._vig_idx = np.array([i for i in range(len(chunks)) if i not in self._revogados], dtype=int)
        self.bm25_vig = BM25Okapi([tokenizar(chunks[i].texto_indexado) for i in self._vig_idx]) \
            if self._revogados and len(self._vig_idx) else None
        for i, c in enumerate(chunks):
            if c.artigo:
                self._por_artigo.setdefault((c.norma_id, c.artigo.upper()), []).append(i)
        # Memórias por pergunta: uma busca consulta várias vezes as normas citadas (lista "ref", lista "norma",
        # hierarquia, alteradora, reordenador, vigência) e pede o vetor do mesmo texto mais de uma vez.
        self._catalogo = catalogo_numeros(chunks)
        self._info_norma = {c.norma_id: c for c in chunks}
        self._memo_ref: tuple[str, tuple[set[str], str | None]] = ("", (set(), None))
        self._memo_vet: dict[str, np.ndarray] = {}

    def _referencias(self, pergunta: str) -> tuple[set[str], str | None]:
        texto, res = self._memo_ref  # uma tupla só: leitura e troca atômicas entre threads
        if texto != pergunta or not pergunta:
            res = referencias(pergunta, self.chunks, self._catalogo)
            self._memo_ref = (pergunta, res)
        return set(res[0]), res[1]

    def _vetor(self, texto: str) -> np.ndarray:
        v = self._memo_vet.get(texto)
        if v is None:
            v = self.cod.consulta(texto).reshape(1, -1).astype("float32")
            if len(self._memo_vet) >= 16:
                try:
                    self._memo_vet.pop(next(iter(self._memo_vet)), None)
                except (RuntimeError, StopIteration):  # outra thread mexeu no dicionário: limpa tudo
                    self._memo_vet = {}
            self._memo_vet[texto] = v
        return v

    def normas_da_orientacao(self, chunk: Chunk, maximo: int = 3) -> list[Chunk]:
        """Artigos de norma citados no texto de um material orientativo (D-50): a fonte é a norma, não a orientação.
        Um trecho por artigo (o primeiro, que tem o caput); só o que está no acervo."""
        from .orientativo import citacoes

        saida = []
        for nid, art in citacoes(chunk.texto):
            ids = self._por_artigo.get((nid, art))
            if ids:
                saida.append(self.chunks[ids[0]])
        return saida[:maximo]

    # ------------------------------------------------------------ listas de candidatos
    def denso(self, pergunta: str, n: int) -> list[tuple[int, float]]:
        sims, ids = self.indice.search(self._vetor(pergunta), min(n, len(self.chunks)))
        return [(int(i), float(s)) for i, s in zip(ids[0], sims[0]) if i >= 0]

    def lexical(self, pergunta: str, n: int, so_vigentes: bool = False, extras: str = "",
                peso_extras: float = 0.3) -> list[tuple[int, float]]:
        """BM25 da pergunta + sinônimos da ontologia com peso menor: os sinônimos (que se repetem muito no corpus)
        não podem abafar o termo raro que decide ("telemedicina" — DIARIO M19)."""
        vig = so_vigentes and self.bm25_vig is not None
        bm = self.bm25_vig if vig else self.bm25
        sc = bm.get_scores(tokenizar(pergunta))
        if extras and peso_extras:
            sc = sc + peso_extras * bm.get_scores(tokenizar(extras))
        idx = np.argsort(-sc)[:n]
        return [(int(self._vig_idx[i]) if vig else int(i), float(sc[i])) for i in idx if sc[i] > 0]

    def normas_citadas(self, pergunta: str) -> set[str]:
        """norma_id citados na pergunta ("IN 77", "Lei 8.213", "Portaria 993")."""
        return self._referencias(pergunta)[0]

    def por_referencia(self, pergunta: str) -> list[tuple[int, float]]:
        normas, art = self._referencias(pergunta)
        if not art:
            return []
        alvo = normas or set(self._catalogo[1])
        # ordem fixa e com sentido jurídico (antes era a de um set: mudava a cada execução — DIARIO M17):
        # maior hierarquia (peso) primeiro, principal antes de alteradora, vigente antes de revogada
        info = self._info_norma
        alvo = sorted(alvo, key=lambda n: (-self.pesos_tipo.get(info[n].tipo, 1.0) if n in info else 0,
                                           getattr(info.get(n), "papel", "") == "alteradora",
                                           not getattr(info.get(n), "vigente", True), n))
        ids = [i for n in alvo for i in self._por_artigo.get((n, art), [])]
        return [(i, 1.0) for i in ids[:6]]

    # ------------------------------------------------------------ busca
    def _historico(self, pergunta: str, historico: bool | None) -> bool:
        if historico is not None:
            return historico
        from .vigencia import pede_historico
        if self.incluir_revogadas or pede_historico(pergunta):
            return True
        # pergunta que cita pelo número uma norma revogada do acervo ("o que dizia a IN 77...") é histórica
        citadas = self.normas_citadas(pergunta) if self._revogados else set()
        return any(not self.chunks[i].vigente for i in self._revogados if self.chunks[i].norma_id in citadas)

    def buscar(self, pergunta: str, k: int = 5, modo: str = "hibrido", n_cand: int = 30,
               expandir: bool = True, historico: bool | None = None) -> list[Resultado]:
        """historico: True inclui normas revogadas, False exclui, None decide pela pergunta (vigencia.py)."""
        consulta = self.expansor(pergunta) if (expandir and self.expansor) else pergunta
        filtrar = bool(self._revogados) and not self._historico(pergunta, historico)
        n = n_cand * 3 if filtrar else n_cand  # sobra para o filtro não esvaziar a lista

        def ok(lst):
            return [x for x in lst if x[0] not in self._revogados][:n_cand] if filtrar else lst

        listas: dict[str, list[tuple[int, float]]] = {}
        if modo in ("denso", "hibrido"):
            listas["denso"] = ok(self.denso(consulta, n))
        if modo in ("bm25", "hibrido"):
            extras = "; ".join(self.expansor.termos(pergunta)) if (expandir and self.expansor) else ""
            listas["bm25"] = self.lexical(pergunta, n_cand, so_vigentes=filtrar, extras=extras)
        if modo == "hibrido":
            listas["ref"] = ok(self.por_referencia(pergunta))
            citadas = self.normas_citadas(pergunta)
            if citadas:  # "Segundo a IN 128, ...": trechos da norma citada ganham uma lista própria na fusão
                listas["norma"] = ok([x for x in self.denso(consulta, max(n * 10, 300))
                                      if self.chunks[x[0]].norma_id in citadas])[:n_cand]
        if modo != "hibrido":
            (nome, lst), = listas.items()
            return [Resultado(self.chunks[i], s, r, {nome: (r, round(s, 4))}) for r, (i, s) in
                    enumerate(lst[:k], 1)]
        fusao: dict[int, float] = {}
        origem: dict[int, dict] = {}
        for nome, lst in listas.items():
            peso = {"ref": 2.0, "norma": 2.0}.get(nome, 1.0)  # citação explícita do usuário pesa mais
            for r, (i, s) in enumerate(lst, 1):
                fusao[i] = fusao.get(i, 0.0) + peso / (RRF_K + r)
                origem.setdefault(i, {})[nome] = (r, round(s, 4))
        if self.pesos_tipo:  # hierarquia normativa: lei/decreto antes de IN, IN antes de portaria (D-25, D-38)
            citadas_t = self.normas_citadas(pergunta)  # documento citado pelo nome não leva desconto
            fusao = {i: v * (1.0 if self.chunks[i].norma_id in citadas_t else self.pesos_tipo.get(self.chunks[i].tipo, 1.0))
                     for i, v in fusao.items()}
        if self.peso_alteradora != 1.0:  # norma que só altera outra: a consolidada responde primeiro (D-36)
            citadas = self.normas_citadas(pergunta)  # ...exceto se a pergunta cita a própria alteradora
            fusao = {i: v * (self.peso_alteradora if getattr(self.chunks[i], "papel", "") == "alteradora"
                             and self.chunks[i].norma_id not in citadas else 1.0)
                     for i, v in fusao.items()}
        ordem = sorted(fusao.items(), key=lambda x: -x[1])
        if self.reordenador is not None:  # cross-encoder relê pergunta + trecho e reordena os N primeiros (D-65)
            ordem = self.reordenador.reordenar(pergunta, ordem, self.chunks, self.pesos_tipo,
                                               self.normas_citadas(pergunta))
        if self.max_por_norma or self.max_por_artigo:
            # diversidade: no máximo N trechos por norma e M partes do mesmo artigo (as partes de um artigo longo
            # repetem o caput e ocupariam várias vagas); o excedente vai para o fim, não some
            por_norma: dict[str, int] = {}
            por_art: dict[str, int] = {}
            dentro, fora = [], []
            for i, v in ordem:
                c = self.chunks[i]
                chave = c.dispositivo_id or c.chunk_id
                n_norma, n_art = por_norma.get(c.norma_id, 0) + 1, por_art.get(chave, 0) + 1
                ok = (not self.max_por_norma or n_norma <= self.max_por_norma) and \
                     (not self.max_por_artigo or n_art <= self.max_por_artigo)
                if ok:
                    por_norma[c.norma_id], por_art[chave] = n_norma, n_art
                (dentro if ok else fora).append((i, v))
            ordem = dentro + fora
        top = ordem[:k]
        return [Resultado(self.chunks[i], s, r, origem[i]) for r, (i, s) in enumerate(top, 1)]

    def sim_max(self, pergunta: str, historico: bool | None = None) -> float:
        """Maior cosseno denso: sinal (fraco) de que o corpus cobre a pergunta. Usado na abstenção.
        Segue o mesmo filtro de vigência da busca."""
        filtrar = bool(self._revogados) and not self._historico(pergunta, historico)
        d = self.denso(pergunta, 1 + (len(self._revogados) if filtrar else 0))
        d = [x for x in d if not filtrar or x[0] not in self._revogados]
        return d[0][1] if d else 0.0

    # ------------------------------------------------------------ persistência
    def salvar(self, pasta: Path) -> None:
        import faiss

        pasta.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.indice, str(pasta / "faiss.index"))
        np.save(pasta / "vetores.npy", self.vetores)
        meta = {"codificador": self.cod.nome, "dim": int(self.vetores.shape[1]), "n_chunks": len(self.chunks),
                "tipo_indice": "IndexFlatIP", "t_embed_s": round(self.t_embed, 2),
                "criado_em": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with open(pasta / "chunks_indexados.jsonl", "w", encoding="utf-8") as f:
            for c in self.chunks:
                f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
        # por último: outros processos (servidor MCP) recarregam quando este arquivo muda
        (pasta / "indice_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def carregar(cls, pasta: Path, codificador, expansor=None) -> "Buscador":
        meta = json.loads((pasta / "indice_meta.json").read_text(encoding="utf-8"))
        if meta["codificador"] != codificador.nome:
            raise ValueError(f"Índice criado com {meta['codificador']}, codificador atual {codificador.nome}: "
                             "reindexe (scripts/construir_indice.py).")
        with open(pasta / "chunks_indexados.jsonl", encoding="utf-8") as f:
            chunks = [Chunk(**json.loads(ln)) for ln in f if ln.strip()]
        if hasattr(codificador, "ajustar") and not getattr(codificador, "_ok", True):
            codificador.ajustar([c.texto_indexado for c in chunks])  # LSA: refaz o ajuste (determinístico)
        return cls(chunks, codificador, np.load(pasta / "vetores.npy"), expansor)
