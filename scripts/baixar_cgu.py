"""Baixa o acervo correicional da Base de Conhecimento da CGU e gera data_corr/fontes_cgu.toml.

Uso:
  python scripts/baixar_cgu.py                         manuais + normativos + entendimentos (padrão)
  python scripts/baixar_cgu.py --grupos manuais,normativos,entendimentos,jurisprudencia
  python scripts/baixar_cgu.py --so-listar             só lista/gera o fontes_cgu.toml, sem baixar PDFs
  python scripts/baixar_cgu.py --limite 5              teste rápido (5 itens por grupo)
  python scripts/baixar_cgu.py --atualizar --so-novos  relista a Base e baixa só os itens que não estavam na listagem
                                                       anterior (grava os ids em data_corr/cgu_cache/novos.json)
  python scripts/baixar_cgu.py --copiar-previdenciario reaproveita IN 128, Lei 8.213 e Dec 3.048 já baixados no main
Depois:  python scripts/baixar_corpus.py   (núcleo do fontes.toml: Planalto)
         python scripts/construir_indice.py
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from previdia import cgu, corpus  # noqa: E402
from previdia.config import CFG  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--grupos", default=",".join(cgu.GRUPOS_PADRAO),
                    help=f"grupos separados por vírgula: {', '.join(cgu.COLECOES)}")
    ap.add_argument("--so-listar", action="store_true")
    ap.add_argument("--atualizar", action="store_true", help="ignora o cache da listagem")
    ap.add_argument("--so-novos", action="store_true",
                    help="baixa só os itens ausentes da listagem anterior (use com --atualizar)")
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--copiar-previdenciario", action="store_true")
    a = ap.parse_args()

    if a.copiar_previdenciario:
        for nid in ("IN-128-2022", "LEI-8213-1991", "DEC-3048-1999"):
            orig = RAIZ / "data" / "normativos" / nid / "originais"
            dest = CFG.dir_normativos / nid / "originais"
            if orig.exists() and not any(dest.glob("*")):
                shutil.copytree(orig, dest, dirs_exist_ok=True)
                print(f"copiado {nid} de data/ (branch main)")

    grupos = [g.strip() for g in a.grupos.split(",") if g.strip()]
    print("Listando a Base de Conhecimento da CGU...")
    conhecidos = cgu.uuids_em_cache() if a.so_novos else set()
    itens = cgu.coletar(grupos, atualizar=a.atualizar)
    if a.limite:
        por_col = {}
        itens = [i for i in itens if por_col.setdefault(i.colecao, []).append(i) or len(por_col[i.colecao]) <= a.limite]
    curadas = {f.norma_id for f in corpus.carregar_fontes(CFG.arq_fontes)}
    usados = set(curadas)
    pares = []
    for it in itens:
        f = cgu.para_fonte(it, usados)
        if f is None:
            continue
        if f["norma_id"].split("-H")[0] in curadas and f["tipo"] in cgu.NORMATIVOS:
            continue  # a mesma lei/decreto já está no núcleo curado (Planalto)
        pares.append((it, f))
    n_ed = cgu.marcar_edicoes_anteriores(pares)
    print(f"{n_ed} edição(ões) anterior(es) de manuais/guias marcadas como históricas")
    destino = cgu.gravar_fontes([f for _, f in pares], CFG.dir_dados / "fontes_cgu.toml")
    print(f"{len(pares)} itens -> {destino} ({sum(not f.get('vigente', True) for _, f in pares)} revogados)")
    for antigo, novo in cgu.migrar_ids([f for _, f in pares], CFG.dir_normativos):
        print(f"  reclassificado: {antigo} -> {novo} (pasta renomeada, sem baixar de novo)")
    if a.so_novos:  # sem listagem anterior, tudo é novo
        pares = [(it, f) for it, f in pares if it.uuid not in conhecidos]
        (CFG.dir_dados / "cgu_cache" / "novos.json").write_text(
            json.dumps([f["norma_id"] for _, f in pares], ensure_ascii=False), encoding="utf-8")
        print(f"{len(pares)} item(ns) novo(s) na Base: {[f['norma_id'] for _, f in pares][:20]}")
    if a.so_listar:
        sys.exit(0)

    s = corpus.sessao_http()
    falhas = []
    for n, (it, f) in enumerate(pares, 1):
        d = CFG.dir_normativos / f["norma_id"] / "originais"
        if f.get("url"):  # lei/decreto: o Planalto baixa no baixar_corpus.py (texto compilado com notas)
            continue
        try:
            arqs = cgu.baixar_pdfs(it, d, s)
            print(f"[{n}/{len(pares)}] {f['norma_id']}: {len(arqs)} arquivo(s)")
        except Exception as e:
            falhas.append(f["norma_id"])
            print(f"[{n}/{len(pares)}] {f['norma_id']}: falhou ({type(e).__name__}: {str(e)[:120]})")
    print(f"\nConcluído. Falhas: {len(falhas)} {falhas[:20]}")
    print("Próximo passo: python scripts/baixar_corpus.py  (extrai os textos e baixa o núcleo do Planalto)")
