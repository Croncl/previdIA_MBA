"""Importa materiais oficiais de Perguntas e Respostas (DIRBEN/INSS) em PDF: separa cada par pergunta-resposta, lê a
data da orientação e os artigos citados na resposta, e divide em dois conjuntos:
  * corpus (padrão 70%): vira material orientativo ("Perguntas e Respostas"), um trecho por pergunta;
  * gabarito (30%): perguntas reais com o artigo esperado tirado da própria resposta — NÃO entra no corpus, para a
    avaliação não ficar viciada (o sistema não pode "acertar" recuperando a resposta da própria pergunta).

Uso:
  python scripts/importar_perguntas_respostas.py ~/Downloads/pergrespostas/*.pdf            # prévia (não grava)
  python scripts/importar_perguntas_respostas.py ~/Downloads/pergrespostas/*.pdf --gravar   # grava
Grava: data/normativos/<FAQ-...>/originais/<id>.txt (só a parte do corpus), o PDF em .../fonte_pdf/,
data/gabarito/perguntas_propostas_dirben.jsonl (parte do gabarito, para revisão) e as entradas no fontes.toml.
Depois: python scripts/ingerir.py <FAQ-...>   (ou baixar_corpus + construir_indice)
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from previdia import corpus, ingestao  # noqa: E402
from previdia.config import CFG  # noqa: E402

RX_QUESTAO = re.compile(r"(?m)^\s*(?:QUEST[ÃA]O\s*(\d+)\s*[–-]|Pergunta\s*(\d+)\s*$)")
RX_RESP_DATADA = re.compile(r"RESPOSTA\s+[A-Z/]+\s*\(([A-ZÇ]+)/(\d{4})\)\s*[–-]\s*")
RX_RESP_SIMPLES = re.compile(r"RESPOSTA\s*:\s*")
RX_RESP_LINHA = re.compile(r"(?m)^\s*Resposta\s*:?\s*$")  # ACT: "Resposta" sozinha numa linha
RX_RODAPE = re.compile(r"(?m)^\s*(?:\d{1,3}|Perguntas e Respostas[^\n]{0,80}|CGRD/DIRBEN[^\n]{0,40}|Atualização:[^\n]{0,40})\s*$")
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARÇO": 3, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
         "AGOSTO": 8, "SETEMBRO": 9, "SET": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
# norma citada na resposta -> norma_id do acervo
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
for _n in ("990", "991", "992", "993", "994", "995", "996", "997", "998", "999"):
    NORMAS.append((rf"Portaria\s*(?:DIRBEN/INSS\s*)?n?[º°o.]*\s*{_n}", f"PORT-{_n}-2022"))
RX_NORMAS = [(re.compile(p, re.I), nid) for p, nid in NORMAS]
# pergunta sobre fluxo de trabalho/sistema (não sobre regra): fica de fora do corpus e do gabarito (D-41)
RX_OPERACIONAL = re.compile(r"\b(?:sub)?tarefas?\b|pontua[çc][ãa]o|ctrl|\bdespacho\b|\bGET\b|\bSIBE\b|\bPrisma\b|"
                            r"\bCadprev\b|\bSUIBE\b|\bpontos\b", re.I)
RX_ART = re.compile(r"\bart(?:igo)?s?\.?\s*(\d{1,4}(?:\.\d{3})?(?:\s*-\s*[A-Z]{1,2})?)", re.I)


def citacoes(texto: str) -> list[tuple[str, str]]:
    """[(norma_id, artigo)] na ordem em que aparecem: 'artigo 16, §6º-A, do RPS' -> ('DEC-3048-1999', '16')."""
    saida = []
    for m in RX_ART.finditer(texto):
        janela = texto[m.end(): m.end() + 140]
        achados = [(r.search(janela), nid) for r, nid in RX_NORMAS]
        achados = [(a.start(), nid) for a, nid in achados if a]
        if achados:
            art = re.sub(r"\s", "", m.group(1)).replace(".", "").upper()
            par = (min(achados)[1], art)
            if par not in saida:
                saida.append(par)
    return saida


def pares(texto: str) -> list[dict]:
    texto = RX_RODAPE.sub("", texto)
    marcas = list(RX_QUESTAO.finditer(texto))
    saida = []
    for m, prox in zip(marcas, marcas[1:] + [None]):
        bloco = texto[m.end(): prox.start() if prox else len(texto)].strip()
        num = int(m.group(1) or m.group(2))
        data = ""
        if r := RX_RESP_DATADA.search(bloco):
            perg, resp = bloco[: r.start()], bloco[r.end():]
            data = f"{r.group(2)}-{MESES.get(r.group(1).upper(), 0):02d}"
        elif r := RX_RESP_LINHA.search(bloco):  # ACT: "Pergunta 01 / <pergunta> / Resposta / <resposta>"
            perg, resp = bloco[: r.start()], bloco[r.end():]
        else:  # Revisão: "Pergunta 05 [RESPOSTA:] <TÍTULO> <pergunta?> [2.1 ...?] <resposta>" sem separador
            resto = RX_RESP_SIMPLES.sub("", bloco, count=1)
            linhas = [ln for ln in resto.split("\n") if ln.strip()]
            # a pergunta termina na última linha (entre as primeiras) que fecha com "?"; o resto é a resposta
            fim = max((i for i, ln in enumerate(linhas[:25]) if ln.rstrip().endswith("?")), default=None)
            if fim is None or fim == len(linhas) - 1:
                continue
            perg, resp = "\n".join(linhas[: fim + 1]), "\n".join(linhas[fim + 1:])
            perg = re.sub(r"^[A-ZÁÉÍÓÚÂÊÔÃÕÇ ,/–-]{6,}:\s*", "", perg.strip())  # título "REVISÃO COM E SEM ...:"
        perg, resp = " ".join(perg.split()), " ".join(resp.split())
        perg = re.sub(r"(\w)- (\w)", r"\1\2", perg)
        resp = re.sub(r"(\w)- (\w)", r"\1\2", resp)
        if len(perg) > 15 and len(resp) > 40:
            saida.append({"numero": num, "pergunta": perg, "resposta": resp, "data": data, "citacoes": citacoes(resp)})
    return saida


def escrever_relatorio(relatorio) -> None:
    """docs/perguntas_respostas_dirben.md: o que entrou no corpus, o que foi para o gabarito e o que ficou de fora."""
    L = ["# Perguntas e Respostas DIRBEN — importação", "",
         "Material orientativo oficial (CRIDIR/CGRD/DIRBEN). Por arquivo: perguntas **no corpus** (viram trechos",
         "\"Perguntas e Respostas\", peso 0,5 na busca), **reservadas para o gabarito** (não entram no corpus — ver",
         "`data/gabarito/perguntas_propostas_dirben.jsonl`) e **excluídas como operacionais** (fluxo de trabalho/sistema:",
         "tarefa, pontuação, despacho, GET, SIBE...). Confira as excluídas: se alguma for regra, mova para o corpus",
         "editando `RX_OPERACIONAL` no script. O Acordo de Cooperação Técnica ficou de fora (administrativo: convênios",
         "com entidades; base na Portaria 1.538/2022, fora do acervo).", ""]
    for nome, nid, corpo, gab, oper in relatorio:
        L += [f"## {nome} → `{nid}`", "",
              f"{len(corpo)} no corpus · {len(gab)} no gabarito · {len(oper)} excluídas", ""]
        if gab:
            L += ["**Reservadas para o gabarito** (artigo esperado = 1ª citação resolvida no acervo):", ""]
            L += [f"- Q{x['numero']} {x['pergunta'][:150]} → {x['citacoes'][:3]}" for x in gab] + [""]
        if oper:
            L += ["**Excluídas (operacionais):**", ""]
            L += [f"- Q{x['numero']} {x['pergunta'][:160]}" for x in oper] + [""]
    (CFG.dir_dados.parent / "docs" / "perguntas_respostas_dirben.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdfs", nargs="+", type=Path)
    ap.add_argument("--gravar", action="store_true")
    ap.add_argument("--fracao-gabarito", type=float, default=0.3)
    a = ap.parse_args()
    import pymupdf

    no_acervo = {f.norma_id for f in corpus.carregar_fontes()}
    props, resumo, relatorio = [], [], []
    for pdf in a.pdfs:
        doc = pymupdf.open(pdf)
        lista = pares("\n".join(p.get_text() for p in doc))
        tema = re.sub(r"^OrientacoesPeR", "", pdf.stem)
        anos = [int(x["data"][:4]) for x in lista if x["data"]] or [int((doc.metadata or {}).get("creationDate", "D:2023")[2:6])]
        ano = max(anos)
        nid = f"FAQ-{re.sub(r'[^A-Z0-9]', '', tema.upper())[:12]}-{ano}"
        # gabarito: a cada 1/fração, entre as perguntas com citação resolvida no acervo (determinístico)
        operacionais = [x for x in lista if RX_OPERACIONAL.search(x["pergunta"])]
        lista = [x for x in lista if not RX_OPERACIONAL.search(x["pergunta"])]
        passo = max(2, round(1 / a.fracao_gabarito))
        cit_ok = [x for x in lista if any(n in no_acervo for n, _ in x["citacoes"])]
        reserva = {id(x) for i, x in enumerate(cit_ok) if i % passo == passo // 2}
        corpo = [x for x in lista if id(x) not in reserva]
        gab = [x for x in lista if id(x) in reserva]
        resumo.append((pdf.name, len(lista) + len(operacionais), len(cit_ok), len(corpo), len(gab), nid))
        relatorio.append((pdf.name, nid, corpo, gab, operacionais))
        for x in gab:
            cits = [(n, art) for n, art in x["citacoes"] if n in no_acervo]
            principal = cits[0]
            props.append({"id": f"d{len(props) + 1:02d}", "pergunta": x["pergunta"][:600], "respondivel": True,
                          "normas": [principal[0]], "artigos": [principal[1]], "palavras_chave": [],
                          "categoria": f"dirben_{tema}", "origem": "proposta_revisar",
                          "fonte_resposta": f"{pdf.name}, questão {x['numero']} ({x['data'] or ano})",
                          "resposta_dirben": x["resposta"][:1200],
                          "aceitos": [{"norma": n, "artigos": [art]} for n, art in cits[1:]]})
        if a.gravar:
            pasta = CFG.dir_normativos / nid
            (pasta / "originais").mkdir(parents=True, exist_ok=True)
            (pasta / "fonte_pdf").mkdir(parents=True, exist_ok=True)
            shutil.copy2(pdf, pasta / "fonte_pdf" / pdf.name)
            linhas = [f"QUESTÃO {x['numero']} – {x['pergunta']}\nRESPOSTA DIRBEN ({x['data'] or ano}) – {x['resposta']}\n"
                      for x in corpo]
            (pasta / "originais" / f"{nid}.txt").write_text("\n".join(linhas), encoding="utf-8")
            ingestao.registrar_no_toml(corpus.Fonte(
                norma_id=nid, tipo="Perguntas e Respostas", numero=tema, ano=ano,
                titulo=f"Perguntas e Respostas DIRBEN/INSS – {tema} (material orientativo)",
                tema=["beneficios"], obs=f"material orientativo; {len(gab)} perguntas reservadas para o gabarito"))
    if a.gravar:
        escrever_relatorio(relatorio)
    print(f"{'arquivo':42} {'pares':>5} {'c/ citação':>10} {'corpus':>6} {'gabarito':>8}  id")
    for r in resumo:
        print(f"{r[0]:42} {r[1]:5} {r[2]:10} {r[3]:6} {r[4]:8}  {r[5]}")
    if a.gravar:
        destino = CFG.dir_dados / "gabarito" / "perguntas_propostas_dirben.jsonl"
        destino.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in props), encoding="utf-8")
        print(f"\n{len(props)} perguntas para o gabarito em {destino.relative_to(CFG.dir_dados.parent)}")
    else:
        print(f"\n(prévia: {len(props)} perguntas iriam para o gabarito; use --gravar)")
        for p in props[:4]:
            print(f"  - {p['pergunta'][:110]}\n    esperado: {p['normas'][0]} art. {p['artigos'][0]} · {p['fonte_resposta']}")


if __name__ == "__main__":
    main()
