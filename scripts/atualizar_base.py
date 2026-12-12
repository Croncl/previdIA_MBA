"""Confere a Base de Conhecimento da CGU e, se houver itens novos, baixa, extrai e reindexa só o que precisa.

Uso:  python scripts/atualizar_base.py             (no máximo uma vez a cada 7 dias)
      python scripts/atualizar_base.py --dias 1
      python scripts/atualizar_base.py --forcar    (ignora o intervalo)
O app chama este script ao iniciar (ATUALIZAR_BASE_DIAS; 0 desliga). Código de saída: 0 = nada mudou ou pulado,
10 = índice reconstruído (o app relê do disco), 1 = falhou (o índice anterior continua valendo).
O índice novo é gravado em arquivos temporários e trocado no fim: interromper no meio não estraga o atual.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from previdia.config import CFG  # noqa: E402

PASTA = CFG.dir_dados / "cgu_cache"
ESTADO = PASTA / "atualizacao.json"
TRAVA = PASTA / "atualizacao.trava"
TRAVA_VENCE_S = 6 * 3600  # trava mais velha que isso é de uma execução que morreu
INDICE_ATUALIZADO = 10


def ler_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gravar_estado(**campos) -> None:
    ESTADO.write_text(json.dumps(ler_estado() | campos, ensure_ascii=False, indent=1), encoding="utf-8")


def pegar_trava() -> bool:
    try:
        if TRAVA.exists() and time.time() - TRAVA.stat().st_mtime < TRAVA_VENCE_S:
            return False
        TRAVA.write_text(str(os.getpid()), encoding="utf-8")
        return True
    except OSError:
        return False


def rodar(*args: str) -> None:
    print(f"$ {' '.join(args)}", flush=True)
    r = subprocess.run([sys.executable, *args], cwd=RAIZ)
    if r.returncode:
        raise RuntimeError(f"{args[0]} saiu com código {r.returncode}")


def _trocar(tmp: Path, final: Path) -> None:
    final.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, final)


def reconstruir_indice() -> int:
    """pipeline.construir sem gravar; grava ao lado (.novo) e troca. Embeddings já calculados são reaproveitados."""
    from previdia import chunking, ontologia, pipeline

    chunks, buscador, grafo = pipeline.construir(salvar=False)
    tmp_idx = CFG.dir_indice / ".novo"  # dentro da pasta: no Docker ela é um volume e os.replace não cruza volumes
    buscador.salvar(tmp_idx)
    tmp_chunks = CFG.arq_chunks.with_name("chunks.novo.jsonl")
    chunking.salvar_chunks(chunks, tmp_chunks)  # o chunks_meta.csv (só informativo) já sai no lugar final
    tmp_onto = CFG.arq_ontologia.with_name(CFG.arq_ontologia.name + ".novo")
    ontologia.salvar(grafo, tmp_onto)
    # troca: o meta do índice por último (é o que outros processos observam)
    for nome in ("faiss.index", "vetores.npy", "chunks_indexados.jsonl", "indice_meta.json"):
        _trocar(tmp_idx / nome, CFG.dir_indice / nome)
    tmp_idx.rmdir()
    _trocar(tmp_chunks, CFG.arq_chunks)
    _trocar(tmp_onto, CFG.arq_ontologia)
    return len(chunks)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=float, default=7, help="intervalo mínimo entre conferências")
    ap.add_argument("--forcar", action="store_true")
    a = ap.parse_args()

    PASTA.mkdir(parents=True, exist_ok=True)
    ultima = ler_estado().get("conferido_em_ts", 0)
    if not a.forcar and time.time() - ultima < a.dias * 86400:
        print(f"Base conferida há menos de {a.dias:g} dia(s): nada a fazer.", flush=True)
        return 0
    if not pegar_trava():
        print("Outra atualização da Base está em andamento.", flush=True)
        return 0
    try:
        print("Conferindo a Base de Conhecimento da CGU...", flush=True)
        rodar("scripts/baixar_cgu.py", "--atualizar", "--so-novos")
        # a listagem já conta os novos como conhecidos: os de uma execução que falhou ficam em "pendentes"
        novos = json.loads((PASTA / "novos.json").read_text(encoding="utf-8"))
        novos = sorted(set(novos) | set(ler_estado().get("pendentes", [])))
        agora = {"conferido_em": time.strftime("%Y-%m-%d %H:%M"), "conferido_em_ts": time.time()}
        if not novos:
            gravar_estado(**agora, novos=[], erro="")
            print("Nenhum item novo.", flush=True)
            return 0
        gravar_estado(pendentes=novos)
        rodar("scripts/baixar_corpus.py")  # só extrai o que mudou (os demais ficam "inalterado")
        n = reconstruir_indice()
        gravar_estado(**agora, novos=novos, pendentes=[], erro="", indexado_em=time.strftime("%Y-%m-%d %H:%M"),
                      trechos=n)
        print(f"Índice reconstruído com {len(novos)} item(ns) novo(s): {n} trechos.", flush=True)
        return INDICE_ATUALIZADO
    except Exception as e:  # sem rede, CGU fora do ar etc.: tenta de novo na próxima abertura
        print(f"Atualização da Base falhou ({type(e).__name__}: {e}); o índice atual continua valendo.", flush=True)
        gravar_estado(erro=f"{time.strftime('%Y-%m-%d %H:%M')} {type(e).__name__}: {str(e)[:200]}")
        return 1
    finally:
        TRAVA.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
