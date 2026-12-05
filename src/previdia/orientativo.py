"""Material orientativo (Perguntas e Respostas, guias, manuais): embasa a resposta, mas a fonte citada é sempre a
norma (D-50). Aqui: reconhecer o material e ler, no texto da orientação, os artigos de norma que ela cita."""
from __future__ import annotations

import re

from .ontologia import orientativo  # noqa: F401  (reexportado: quem trata material orientativo importa daqui)

# norma citada na orientação -> norma_id do acervo
NORMAS = [
    (r"Instru[çc][ãa]o Normativa(?: PRES/INSS)?\s*n?[º°o.]*\s*128|IN\s*(?:PRES/INSS\s*)?(?:n[º°o.]*\s*)?128", "IN-128-2022"),
    (r"Instru[çc][ãa]o Normativa(?: INSS/PRES)?\s*n?[º°o.]*\s*77|IN\s*(?:n[º°o.]*\s*)?77", "IN-77-2015"),
    (r"\bRPS\b|Regulamento da Previd[êe]ncia Social|Decreto\s*n?[º°o.]*\s*3\.?048", "DEC-3048-1999"),
    (r"Lei\s*n?[º°o.]*\s*8\.?213|Lei de Benef[íi]cios", "LEI-8213-1991"),
    (r"Lei\s*n?[º°o.]*\s*8\.?212", "LEI-8212-1991"),
    (r"Lei\s*n?[º°o.]*\s*8\.?742|\bLOAS\b", "LEI-8742-1993"),
    (r"Emenda Constitucional\s*n?[º°o.]*\s*103|\bEC\s*(?:n[º°o.]*\s*)?103", "EC-103-2019"),
    (r"Lei Complementar\s*n?[º°o.]*\s*142|\bLC\s*(?:n[º°o.]*\s*)?142", "LC-142-2013"),
    (r"Decreto\s*n?[º°o.]*\s*6\.?214", "DEC-6214-2007"),
]
# branch correicional: leis e decretos da área (a nota técnica que diz "art. 152 da Lei nº 8.112/1990" aponta a lei)
NORMAS += [
    (r"Lei\s*n?[º°o.]*\s*8\.?112|\bRJU\b|Regime Jur[íi]dico (?:[ÚU]nico|dos Servidores)", "LEI-8112-1990"),
    (r"Lei\s*n?[º°o.]*\s*9\.?784|Lei (?:Geral )?do Processo Administrativo", "LEI-9784-1999"),
    (r"C[óo]digo Penal|\bCP\b|Decreto[- ]Lei\s*n?[º°o.]*\s*2\.?848", "DL-2848-1940"),
    (r"Lei\s*n?[º°o.]*\s*8\.?429|Lei de Improbidade|\bLIA\b", "LEI-8429-1992"),
    (r"Lei\s*n?[º°o.]*\s*12\.?846|Lei Anticorrup[çc][ãa]o|\bLAC\b", "LEI-12846-2013"),
    (r"Decreto\s*n?[º°o.]*\s*11\.?129", "DEC-11129-2022"),
    (r"Decreto\s*n?[º°o.]*\s*11\.?123", "DEC-11123-2022"),
    (r"Decreto\s*n?[º°o.]*\s*5\.?480", "DEC-5480-2005"),
    (r"Decreto\s*n?[º°o.]*\s*1\.?171|C[óo]digo de [ÉE]tica Profissional", "DEC-1171-1994"),
    (r"Decreto\s*n?[º°o.]*\s*10\.?571", "DEC-10571-2020"),
    (r"Lei\s*n?[º°o.]*\s*12\.?813|Lei de Conflito de Interesses", "LEI-12813-2013"),
    (r"\bLINDB\b|Decreto[- ]Lei\s*n?[º°o.]*\s*4\.?657", "DL-4657-1942"),
    (r"Portaria Normativa(?: CGU)?\s*n?[º°o.]*\s*27(?:\b|/)", "PORTN-27-2022"),
]
for _n in ("990", "991", "992", "993", "994", "995", "996", "997", "998", "999"):
    NORMAS.append((rf"Portaria\s*(?:DIRBEN/INSS\s*)?n?[º°o.]*\s*{_n}", f"PORT-{_n}-2022"))
RX_NORMAS = [(re.compile(p, re.I), nid) for p, nid in NORMAS]
RX_ART = re.compile(r"\bart(?:igo)?s?\.?\s*(\d{1,4}(?:\.\d{3})?(?:-\s?[A-Z]{1,2}(?![a-zà-ÿ]))?)", re.I)


def citacoes(texto: str) -> list[tuple[str, str]]:
    """[(norma_id, artigo)] na ordem em que aparecem: 'artigo 16, §6º-A, do RPS' -> ('DEC-3048-1999', '16')."""
    saida = []
    for m in RX_ART.finditer(texto):
        janela = texto[m.end(): m.end() + 140]
        achados = [(a.start(), nid) for a, nid in ((r.search(janela), nid) for r, nid in RX_NORMAS) if a]
        if achados:
            par = (min(achados)[1], re.sub(r"\s", "", m.group(1)).replace(".", "").upper())
            if par not in saida:
                saida.append(par)
    return saida
