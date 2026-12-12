"""Utilitários de texto sem dependências internas: módulo base que qualquer outro pode importar sem criar ciclo."""
from __future__ import annotations

import unicodedata


def sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
