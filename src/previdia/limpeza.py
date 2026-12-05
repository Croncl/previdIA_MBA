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


# Rótulo de dispositivo no início da linha (Planalto/DOU/Portal IN): artigo, parágrafo, inciso, alínea.
_MARCA_DISP = re.compile(
    r"(?m)^[ \t]*(?:"
    r"(?P<art>Art\.?\s*\d[\d.]*(?:\s*[º°o])?(?:-\s?[A-Z]{1,2}(?![a-zà-ÿ]))?)\.?"
    r"|(?P<par>§\s*\d+(?:\s*[º°o])?(?:-\s?[A-Z]{1,2}(?![a-zà-ÿ]))?|Par[áa]grafo\s+[úu]nico)\.?"
    r"|(?P<inc>[IVXLCDM]+(?:\s*-\s*[A-Z]\b)?)\s*[-–—]"
    r"|(?P<ali>[a-z])\s*\))")


def _limpa_rotulo(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip().rstrip(".")
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"(\d)\s*[°o]\b", r"\1º", s)
    return re.sub(r"^(§\s*)([1-9])(?![\dº])", r"\1\2º", s)  # "§ 1" -> "§ 1º" (ordinal até o 9º)


def localizar_notas(texto: str, com_artigo: bool = False) -> list[str]:
    """Para cada nota de NOTA_ALTERACAO (mesma ordem de separar_notas), o dispositivo em que ela aparece:
    "artigo inteiro", "caput", "§ 2º", "§ 1º, inciso II, alínea a", "parágrafo único"... ("" se fora de artigo).
    com_artigo=True prefixa "art. N" (trecho sem artigo próprio, ex.: chunk em janela).
    Serve para a ontologia dizer QUAIS dispositivos uma norma altera/revoga, e não só "revoga" (parece total)."""
    marcas = list(_MARCA_DISP.finditer(texto))
    locais = []
    for nota in NOTA_ALTERACAO.finditer(texto):
        art = par = inc = ali = None
        fim_ultima = None
        for m in marcas:
            if m.start() >= nota.start():
                break
            if m.group("art"):
                art, par, inc, ali = m.group("art"), None, None, None
            elif m.group("par"):
                par, inc, ali = m.group("par"), None, None
            elif m.group("inc"):
                inc, ali = m.group("inc"), None
            else:
                ali = m.group("ali")
            fim_ultima = m.end()
        if art is None and par is None and inc is None and ali is None:
            locais.append("")
            continue
        partes = []
        if par:
            p = _limpa_rotulo(par)
            partes.append("parágrafo único" if p.lower().startswith("par") else p)
        if inc:
            partes.append(f"inciso {_limpa_rotulo(inc)}")
        if ali:
            partes.append(f"alínea {ali}")
        if not partes:  # nota na linha do próprio artigo: sem texto entre o rótulo e a nota = artigo inteiro
            entre = separar_notas(texto[fim_ultima: nota.start()])[0] if fim_ultima is not None else ""
            partes.append("artigo inteiro" if not re.sub(r"[\W_]+", "", entre) else "caput")
        if com_artigo and art:
            num = re.sub(r"^Art\.?\s*", "", _limpa_rotulo(art))
            partes = ([f"art. {num} (inteiro)"] if partes == ["artigo inteiro"]
                      else [f"art. {num}"] + [p for p in partes if p != "caput"])
        locais.append(", ".join(partes))
    return locais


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
