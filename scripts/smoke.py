"""Smoke test: pergunta 'pronto?' a cada modelo e imprime tempo e resposta."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import requests  # noqa: E402

from inss_iag.config import Settings, registrar_progresso  # noqa: E402
from inss_iag.llm import criar_cliente, medir  # noqa: E402


def modelos_instalados(s: Settings) -> list[str]:
    base = s.llm_base_url.removesuffix("/v1")
    try:
        r = requests.get(f"{base}/api/tags", timeout=5)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []


def escolher_reserva(s: Settings, instalados: list[str]) -> str:
    if s.llm_model_reserva:
        return s.llm_model_reserva
    return next((m for m in instalados if "nemotron" in m.lower()), "")


def main() -> int:
    s = Settings.carregar()
    instalados = modelos_instalados(s)
    print(f"Instalados no Ollama: {instalados or 'nenhum (servidor fora do ar?)'}")
    papeis = {"padrao": s.llm_model, "referencia": s.llm_model_referencia,
              "reserva": escolher_reserva(s, instalados)}
    cliente = criar_cliente(s)
    ok = 0
    for papel, modelo in papeis.items():
        if not modelo:
            print(f"[{papel}] sem tag configurada (defina LLM_MODEL_RESERVA no .env)")
            continue
        try:
            m = medir([{"role": "user", "content": "pronto?"}], s, modelo, cliente)
            print(f"[{papel}] {modelo}: ttft={m.ttft_s}s total={m.total_s}s "
                  f"{m.tokens_por_s} tok/s -> {m.resposta.strip()[:80]!r}")
            registrar_progresso("smoke", {"papel": papel, "modelo": modelo, "ttft_s": m.ttft_s,
                                          "total_s": m.total_s, "tokens_por_s": m.tokens_por_s})
            ok += 1
        except Exception as e:
            print(f"[{papel}] {modelo}: FALHOU ({type(e).__name__}: {str(e)[:100]})")
    print(f"\n{ok}/{len(papeis)} modelos responderam")
    return 0 if ok >= 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
