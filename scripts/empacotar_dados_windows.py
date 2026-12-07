"""Gera o pacote de dados do instalador do Windows: base de normas já indexada, para não montar o índice na máquina.

    python scripts/empacotar_dados_windows.py            -> dist/corregia-dados.zip + dist/corregia-dados.json

Publicação no release fixo "corregia-windows" (o instalador baixa de lá e compara a versão do .json). O mesmo release
guarda o instalador, que é o arquivo que o usuário baixa (docs/INSTALAR_WINDOWS.md):
    gh release create corregia-windows instalador/Instalar_CorregIA.bat dist/corregia-dados.zip \\
        dist/corregia-dados.json --target correicional --title "CorregIA para Windows" --notes-file docs/INSTALAR_WINDOWS.md
    gh release upload corregia-windows dist/corregia-dados.zip dist/corregia-dados.json --clobber   # base nova
    gh release upload corregia-windows instalador/Instalar_CorregIA.bat --clobber                   # instalador novo

Vai no pacote só o que o app lê para funcionar: índice (index_corr/), ontologia, manifesto e o limiar calibrado.
Fica de fora o que é reprodutível pelos scripts (originais baixados, chunks intermediários) e o que é do usuário
(historico_chats, seguranca). O índice é montado só com fontes públicas (Base de Conhecimento da CGU e Planalto):
confira com --listar antes de publicar se o acervo mudar.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ITENS = ["index_corr", "data_corr/ontologia", "data_corr/manifesto.json", "results_corr/limiar.json"]
NOME = "corregia-dados"
RELEASE = "corregia-windows"


def arquivos() -> list[Path]:
    saida = []
    for item in ITENS:
        p = RAIZ / item
        if p.is_dir():
            saida += sorted(f for f in p.rglob("*") if f.is_file())
        elif p.is_file():
            saida.append(p)
        else:
            sys.exit(f"falta {item}: construa o índice antes (scripts/construir_indice.py)")
    return saida


def tipos_no_indice() -> collections.Counter:
    c = collections.Counter()
    with open(RAIZ / "index_corr" / "chunks_indexados.jsonl", encoding="utf-8") as f:
        for linha in f:
            d = json.loads(linha)
            c[d.get("tipo", "?")] += 1
    return c


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", type=Path, default=RAIZ / "dist")
    ap.add_argument("--listar", action="store_true", help="só mostra o que iria no pacote e os tipos de documento")
    a = ap.parse_args()

    lista = arquivos()
    meta = json.loads((RAIZ / "index_corr" / "indice_meta.json").read_text(encoding="utf-8"))
    if a.listar:
        for f in lista:
            print(f"{f.stat().st_size / 1e6:9.1f} MB  {f.relative_to(RAIZ)}")
        print("tipos no índice:", dict(tipos_no_indice().most_common()))
        return 0

    a.saida.mkdir(parents=True, exist_ok=True)
    zip_ = a.saida / f"{NOME}.zip"
    with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in lista:
            z.write(f, f.relative_to(RAIZ).as_posix())
    h = hashlib.sha256()
    with open(zip_, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    versao = time.strftime("%Y%m%d-%H%M", time.localtime((RAIZ / "index_corr" / "indice_meta.json").stat().st_mtime))
    manifesto = {"versao": versao, "arquivo": zip_.name, "sha256": h.hexdigest(), "tamanho": zip_.stat().st_size,
                 "codificador": meta.get("codificador"), "trechos": sum(tipos_no_indice().values()),
                 "gerado_em": time.strftime("%Y-%m-%d %H:%M")}
    (a.saida / f"{NOME}.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifesto, ensure_ascii=False, indent=2))
    print(f"\nPublicar: gh release upload {RELEASE} {zip_} {a.saida / (NOME + '.json')} --clobber "
          f"(1ª vez: gh release create {RELEASE} ... --target correicional; ver o início deste script)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
