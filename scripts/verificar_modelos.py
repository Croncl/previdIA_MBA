"""Triagem dos modelos instalados no Ollama (regra do LegIA0ff: só segue quem tem 'tools').

Uso:  python scripts/verificar_modelos.py [--baixar bge-m3 gemma4:12b qwen3.5:9b-mtp-q8_0 qwen3.5:4b phi3:mini]
Mostra parâmetros, quantização, contexto, se é MoE (nº de especialistas) e uma medição curta de velocidade.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia.llm import LLMLocal  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--baixar", nargs="*", default=[])
    a = ap.parse_args()
    base = LLMLocal()
    if not base.disponivel():
        sys.exit(f"Ollama não responde em {base.url}. Suba com `ollama serve` ou `docker compose up -d ollama`.")
    for m in a.baixar:
        print(f"== baixando {m}")
        base.baixar(m)
    print(f"{'modelo':28s} {'GB':>5s} {'params':>8s} {'quant':>8s} {'ctx':>7s} {'MoE':>9s} {'tools':>5s} {'tok/s':>6s}")
    for m in base.modelos():
        if "embed" in m["nome"]:
            continue
        i = base.info(m["nome"])
        moe = f"{i['especialistas_ativos']}/{i['especialistas_moe']}" if i["especialistas_moe"] else "denso"
        try:
            g = LLMLocal(m["nome"], num_predict=40).gerar("Diga em uma frase o que é carência na Previdência.",
                                                          pensar=False)
            vel = f"{g.tok_s:.1f}"
        except Exception as e:
            vel = f"erro {type(e).__name__}"
        print(f"{m['nome']:28s} {m['gb']:5.1f} {str(i['parametros']):>8s} {str(i['quantizacao']):>8s} "
              f"{str(i['contexto_max']):>7s} {moe:>9s} {'sim' if 'tools' in i['capacidades'] else 'NÃO':>5s} {vel:>6s}")
