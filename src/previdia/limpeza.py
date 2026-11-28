"""Limpeza de texto normativo e mascaramento de dados pessoais (LGPD)."""
from __future__ import annotations

import re
import unicodedata

# Notas do Planalto: evidência literal de alteração. Ficam no metadado, saem do texto que vira embedding.
NOTA_ALTERACAO = re.compile(
    r"\(\s*(?:Reda[çc][ãa]o\s+dada|Inclu[íi]d[oa]|Alterad[oa]|Revogad[oa]|Vide|Acrescid[oa]|Renumerad[oa]|Vig[êe]ncia|"
    r"Regulamento|Promulga[çc][ãa]o)[^()]*(?:\([^()]*\)[^()]*)*\)",
    re.IGNORECASE,
)

_HIFEN_QUEBRA = re.compile(r"(\w)-\n(\w)")
_ESPACOS = re.compile(r"[ \t ]+")
_LINHAS_VAZIAS = re.compile(r"\n{3,}")
_RUIDO_DOU = re.compile(r"(?im)^(este conteúdo não substitui.*|imprensa nacional.*|diário oficial da união.*"
                        r"|publicado em:.*|edição:.*|seção:.*|página:.*|órgão:.*)$")


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFC", texto or "")
    t = t.replace("\r", "\n").replace("­", "")
    t = _HIFEN_QUEBRA.sub(r"\1\2", t)
    t = _ESPACOS.sub(" ", t)
    t = "\n".join(ln.strip() for ln in t.splitlines())
    t = _RUIDO_DOU.sub("", t)
    return _LINHAS_VAZIAS.sub("\n\n", t).strip()


def separar_notas(texto: str) -> tuple[str, list[str]]:
    """'... (Redação dada pela Lei nº 13.846, de 2019)' -> (texto sem a nota, [nota])."""
    notas = [m.group(0) for m in NOTA_ALTERACAO.finditer(texto)]
    return _ESPACOS.sub(" ", NOTA_ALTERACAO.sub("", texto)).strip(), notas


# ---------------------------------------------------------------- LGPD
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_NIT = re.compile(r"\b\d{3}\.?\d{5}\.?\d{2}-?\d\b")
_NB = re.compile(r"\b(?:NB|benef[íi]cio)\s*(?:n[º°o.]?\s*)?\d{3}\.?\d{3}\.?\d{3}-?\d\b", re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")


def mascarar_pii(texto: str) -> tuple[str, dict]:
    """Mascara CPF, NIT/PIS, NB e e-mail. Devolve (texto, contagem). Aplicado na pergunta e nos documentos."""
    cont = {}
    for nome, rx, rot in (("nb", _NB, "[NB]"), ("cpf", _CPF, "[CPF]"), ("nit", _NIT, "[NIT]"),
                          ("email", _EMAIL, "[EMAIL]")):
        texto, n = rx.subn(rot, texto)
        if n:
            cont[nome] = n
    return texto, cont
