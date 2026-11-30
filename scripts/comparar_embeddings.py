"""Compara modelos de embedding na recuperação (sem LLM), com o mesmo corpus, chunks e configuração de busca.

Uso:  python scripts/comparar_embeddings.py                       (candidatos padrão)
      python scripts/comparar_embeddings.py --modelos BAAI/bge-m3 intfloat/multilingual-e5-base
Vetores de cada modelo ficam em index/embeddings/<modelo>.npy (reaproveitados na execução seguinte).
Download próprio (index/modelos_emb/<modelo>/): retoma por Range e tenta de novo quando a conexão para — o cliente
do huggingface_hub travava em 10 MB sem retomar em rede lenta.
Mede: denso puro (isola o embedding) e híbrido + ontologia (configuração do sistema), em três conjuntos:
gabarito (data/gabarito/perguntas.jsonl), propostas p01-p12 e reservadas DIRBEN (d01...).
Saída: results/embeddings.json e a tabela no terminal. Não troca o índice do sistema: para adotar um modelo,
RAG_EMB_MODEL no .env + scripts/construir_indice.py.
"""
import argparse
import gc
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import avaliacao as av  # noqa: E402
from previdia import ontologia, pipeline  # noqa: E402
from previdia.config import CFG  # noqa: E402
from previdia.corpus import ErroPermanente, com_retry, sessao_http  # noqa: E402
from previdia.embeddings import CodificadorOllama, CodificadorST  # noqa: E402
from previdia.indice import Buscador  # noqa: E402

# "ollama:" = servido pelo Ollama (download rápido, GPU); os demais pelo Hugging Face
CANDIDATOS = ["intfloat/multilingual-e5-small", "ollama:bge-m3", "ollama:qwen3-embedding:0.6b",
              "ollama:embeddinggemma", "intfloat/multilingual-e5-base", "intfloat/multilingual-e5-large-instruct"]
CONJUNTOS = {"gabarito": "perguntas.jsonl", "propostas": "perguntas_propostas.jsonl",
             "dirben": "perguntas_propostas_dirben.jsonl"}


PULAR = (".eval_results", "onnx/", "openvino/", ".onnx", ".h5", ".msgpack", ".ot", "flax_model", "tf_model", "rust_model",
         "coreml/", ".gitattributes", "README", ".md", ".png", ".jpg")


def _faixa(http, url: str, alvo: Path, i: int, de: int, ate: int) -> None:
    """Baixa os bytes [de, ate] em <alvo>.parcial<i>, retomando do que já existe."""
    p = alvo.with_name(f"{alvo.name}.parcial{i}")
    feito = p.stat().st_size if p.exists() else 0
    if de + feito > ate:
        return
    with http.get(url, headers={"Range": f"bytes={de + feito}-{ate}"}, stream=True, timeout=(20, 60)) as r:
        if r.status_code in (401, 403):
            raise ErroPermanente(f"HTTP {r.status_code} (aceite a licença no HF)")
        r.raise_for_status()
        if r.status_code != 206 and de + feito > 0:
            raise ErroPermanente("servidor sem suporte a Range")
        with open(p, "ab" if r.status_code == 206 else "wb") as f:
            for bloco in r.iter_content(1 << 20):
                f.write(bloco)
    if p.stat().st_size < ate - de + 1:
        raise IOError(f"faixa {i} incompleta: {p.stat().st_size}/{ate - de + 1}")


def baixar_modelo(repo: str) -> Path:
    """Baixa os arquivos do modelo (sem ONNX/TF/Flax; sem pytorch_model.bin se houver safetensors) com retomada."""
    dest = CFG.dir_indice / "modelos_emb" / repo.replace("/", "__")
    ok = dest / ".completo"
    if ok.exists():
        return dest
    try:  # já no cache do Hugging Face (ex.: o e5-small do sistema)
        from huggingface_hub import snapshot_download
        local = Path(snapshot_download(repo, local_files_only=True))
        if list(local.glob("*.safetensors")) or list(local.glob("*.bin")):
            return local
    except Exception:
        pass
    http = sessao_http()
    r = http.get(f"https://huggingface.co/api/models/{repo}/tree/main?recursive=true", timeout=60)
    if r.status_code in (401, 403, 404):
        raise ErroPermanente(f"{repo}: HTTP {r.status_code} (modelo restrito ou inexistente)")
    r.raise_for_status()
    arqs = [a for a in r.json() if a["type"] == "file" and not any(x in a["path"] for x in PULAR)]
    if any(a["path"].endswith(".safetensors") for a in arqs):
        arqs = [a for a in arqs if not a["path"].endswith(".bin") or "pytorch_model" not in a["path"]]
    for a in arqs:
        alvo = dest / a["path"]
        tam = a.get("lfs", {}).get("size") or a.get("size", 0)
        if alvo.exists() and alvo.stat().st_size == tam:
            continue
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if tam <= 0:
            alvo.touch()
            continue
        print(f"   {a['path']} ({tam / 1e6:.0f} MB)", flush=True)
        url = f"https://huggingface.co/{repo}/resolve/main/{a['path']}"
        # CDN lenta por conexão (~20 KB/s daqui): arquivo grande em 8 faixas paralelas, cada uma com retomada
        n = 8 if tam > 50e6 else 1
        faixas = [(i, i * tam // n, (i + 1) * tam // n - 1) for i in range(n)]
        with ThreadPoolExecutor(n) as ex:
            list(ex.map(lambda f: com_retry(lambda: _faixa(http, url, alvo, *f), descricao=f"{a['path']}#{f[0]}",
                                            tentativas=60, espera=10, teto=300), faixas))
        with open(alvo.with_name(alvo.name + ".junto"), "wb") as saida:
            for i, _, _ in faixas:
                p = alvo.with_name(f"{alvo.name}.parcial{i}")
                saida.write(p.read_bytes())
                p.unlink()
        alvo.with_name(alvo.name + ".junto").rename(alvo)
    ok.touch()
    return dest


def _marca(chunks) -> str:
    """Identifica os trechos e a ordem deles: mesma quantidade com outra ordem desalinha os vetores."""
    import hashlib
    h = hashlib.sha1()
    for c in chunks:
        h.update(f"{c.chunk_id}\x00{c.texto_indexado}\x01".encode())
    return h.hexdigest()


def vetores(cod, chunks, cache: Path):
    marca, arq_marca = _marca(chunks), cache.with_name(cache.name + ".marca")
    if cache.exists() and arq_marca.exists() and arq_marca.read_text().strip() == marca:
        return np.load(cache), None
    t0 = time.time()
    v = cod.passagens([c.texto_indexado for c in chunks], lote=16)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, v)
    arq_marca.write_text(marca)
    return v, round(time.time() - t0, 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="*", default=CANDIDATOS)
    ap.add_argument("--so-baixar", action="store_true", help="só baixa os modelos do HF (rede, sem CPU)")
    a = ap.parse_args()
    if a.so_baixar:
        for mod in a.modelos:
            if not mod.startswith("ollama:"):
                print(f"== {mod}", flush=True)
                try:
                    print("  ", baixar_modelo(mod), flush=True)
                except Exception as e:
                    print(f"   falhou: {e}", flush=True)
        sys.exit(0)
    rag, _ = pipeline.carregar(limiar=0.0)
    chunks = rag.buscador.chunks
    conjuntos = {}
    for nome, arq in CONJUNTOS.items():
        itens = [i for i in av.carregar_gabarito(CFG.dir_dados / "gabarito" / arq) if i.get("respondivel", True)]
        vistos, unicos = set(), []
        for i in itens:  # reservadas DIRBEN têm uma pergunta repetida
            if i["pergunta"] not in vistos:
                vistos.add(i["pergunta"]); unicos.append(i)
        conjuntos[nome] = unicos
    saida = CFG.dir_resultados / "embeddings.json"
    resultados = json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}
    for mod in a.modelos:
        print(f"== {mod} {time.strftime('%H:%M')}", flush=True)
        try:
            if mod.startswith("ollama:"):
                cod = CodificadorOllama(mod)
            else:
                cod = CodificadorST(str(baixar_modelo(mod)))
                cod.nome = mod
        except Exception as e:  # modelo restrito (aceite de licença no HF), sem rede...
            print(f"   não carregou: {e.__class__.__name__}: {str(e)[:200]}", flush=True)
            continue
        v, t_idx = vetores(cod, chunks, CFG.dir_indice / "embeddings" / (mod.replace("/", "__") + ".npy"))
        b = pipeline.configurar_buscador(Buscador(chunks, cod, v, expansor=ontologia.Expansor()))
        t0 = time.time()
        for _ in range(20):
            cod.consulta("Qual a carência da aposentadoria por idade?")
        r = {"dim": cod.dim, "indexacao_s": t_idx or resultados.get(mod, {}).get("indexacao_s"),
             "ms_por_consulta": round((time.time() - t0) / 20 * 1000, 1), "metricas": {}}
        for cj, itens in conjuntos.items():
            for modo, exp, rot in [("denso", False, "denso"), ("hibrido", True, "hibrido+ont")]:
                m, _ = av.avaliar_recuperacao(b, itens, modo, exp, rot)
                r["metricas"][f"{cj}/{rot}"] = {k: m[k] for k in ("n", "hit@1", "hit@5", "mrr@10")}
        resultados[mod] = r
        saida.write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
        if isinstance(cod, CodificadorOllama):  # libera a memória da GPU integrada para o próximo
            cod.http.post(f"{cod.url}/api/generate", json={"model": cod.modelo, "keep_alive": 0}, timeout=60)
        del b, cod, v
        gc.collect()
    print(f"\n{'modelo':42s} {'dim':>5s} {'idx s':>7s} {'ms/q':>6s}  " +
          "  ".join(f"{k:>22s}" for k in next(iter(resultados.values()))["metricas"]))
    for mod, r in resultados.items():
        cel = "  ".join(f"{m['hit@1']:.2f}/{m['hit@5']:.2f}/{m['mrr@10']:.2f}".rjust(22)
                        for m in r["metricas"].values())
        print(f"{mod:42s} {r['dim']:5d} {str(r['indexacao_s']):>7s} {r['ms_por_consulta']:6.1f}  {cel}")
    print("(células: hit@1 / hit@5 / MRR@10)")
