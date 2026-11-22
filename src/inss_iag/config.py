"""Configuracao central: le .env (e variaveis de ambiente) e expoe Settings."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SIGILOS_VALIDOS = {"sigiloso", "publico"}


def ler_env(caminho: Path) -> dict[str, str]:
    """Le um arquivo .env simples (CHAVE=valor); tolera BOM."""
    dados: dict[str, str] = {}
    if not caminho.exists():
        return dados
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        dados[chave.strip()] = valor.strip().strip('"').strip("'")
    return dados


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "gemma4:e4b"
    llm_api_key: str = "ollama"
    llm_model_referencia: str = "phi3"
    llm_model_reserva: str = ""
    sigilo: str = "sigiloso"
    emb_model: str = "intfloat/multilingual-e5-small"
    index_dir: str = "index"
    num_ctx: int = 8192
    llm_max_tokens: int = 1024
    temperatura: float = 0.1

    @classmethod
    def carregar(cls, env_path: Path | None = None) -> "Settings":
        """.env + variaveis de ambiente (ambiente vence). Sigilo invalido vira 'sigiloso'."""
        env = ler_env(env_path or RAIZ / ".env")
        env.update({k: v for k, v in os.environ.items() if k in _CHAVES})
        g = env.get
        sigilo = g("SIGILO", "sigiloso").lower()
        if sigilo not in SIGILOS_VALIDOS:
            sigilo = "sigiloso"  # falha fechada
        return cls(
            llm_base_url=g("LLM_BASE_URL", cls.llm_base_url),
            llm_model=g("LLM_MODEL", cls.llm_model),
            llm_api_key=g("LLM_API_KEY", cls.llm_api_key),
            llm_model_referencia=g("LLM_MODEL_REFERENCIA", cls.llm_model_referencia),
            llm_model_reserva=g("LLM_MODEL_RESERVA", cls.llm_model_reserva),
            sigilo=sigilo,
            emb_model=g("EMB_MODEL", cls.emb_model),
            index_dir=g("INDEX_DIR", cls.index_dir),
            num_ctx=int(g("NUM_CTX", cls.num_ctx)),
            llm_max_tokens=int(g("LLM_MAX_TOKENS", cls.llm_max_tokens)),
        )


_CHAVES = {
    "LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY", "LLM_MODEL_REFERENCIA", "LLM_MODEL_RESERVA",
    "SIGILO", "EMB_MODEL", "INDEX_DIR", "NUM_CTX", "LLM_MAX_TOKENS",
}


def registrar_progresso(evento: str, dados: dict, caminho: Path | None = None) -> Path:
    """Acrescenta uma linha em results/progresso.json (JSON sem BOM)."""
    caminho = caminho or RAIZ / "results" / "progresso.json"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    historico = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else []
    historico.append({"ts": datetime.now(timezone.utc).isoformat(), "evento": evento, **dados})
    caminho.write_text(json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8")
    return caminho
