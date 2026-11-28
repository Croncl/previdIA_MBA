"""Aplica docs/revisao_gabarito.md ao data/gabarito/perguntas.jsonl.

Uso:  python scripts/aplicar_revisao_gabarito.py docs/revisao_gabarito.md [--simular]

Em cada seção "## qNN — pergunta":
  - [x] `NORMA-ID` art. N   -> entra em "aceitos" da pergunta (desmarcado = sai; o campo reflete só o marcado)
  - [x] revisada            -> origem "revisado"
  - [x] incluir `p01`        -> acrescenta a pergunta proposta (data/gabarito/perguntas_propostas.jsonl)
  - [x] restringir artigos esperados a: `NORMA` art. 1, 2  -> troca normas/artigos esperados (pergunta que aceitava
                              qualquer artigo da norma)
Decisões gerais reconhecidas: a troca de palavra-chave da q22 (se marcada). A remoção do Decreto 10.410 só é
avisada (rode a ingestão incremental e tire a entrada do fontes.toml).
Depois: python scripts/avaliar.py --so-recuperacao
"""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
GABARITO = RAIZ / "data" / "gabarito" / "perguntas.jsonl"
RX_SECAO = re.compile(r"^## (q\d+)\b")
RX_ITEM = re.compile(r"^- \[([ xX])\] `([A-Z0-9-]+)`(?: art\. ([\w-]+))?")
RX_REVISADA = re.compile(r"^- \[([ xX])\] revisada\s*$")
RX_INCLUIR = re.compile(r"^- \[([ xX])\] incluir `(p\d+)`")  # p = proposta (n = não respondível)
PROPOSTAS = RAIZ / "data" / "gabarito" / "perguntas_propostas.jsonl"
RX_RESTRINGIR = re.compile(r"^- \[([ xX])\] restringir artigos esperados a: `([A-Z0-9-]+)` art\. ([\w\-, ]+?)\s*(?:—|$)")


def ler_revisao(texto: str) -> tuple[dict, dict]:
    por_q: dict[str, dict] = {}
    gerais: dict[str, bool] = {}
    atual = None
    for ln in texto.splitlines():
        if m := RX_SECAO.match(ln):
            atual = por_q.setdefault(m.group(1), {"aceitos": {}, "revisada": False, "restringir": None})
            continue
        if m := RX_INCLUIR.match(ln):
            gerais.setdefault("incluir", set())
            if m.group(1).lower() == "x":
                gerais["incluir"].add(m.group(2))
            continue
        if atual is None:
            if ln.startswith("- [") and "Decreto 10.410" in ln:
                gerais["remover_10410"] = ln[3].lower() == "x"
            elif ln.startswith("- [") and "**q22**" in ln:
                gerais["q22_palavra"] = ln[3].lower() == "x"
            continue
        if m := RX_RESTRINGIR.match(ln):
            if m.group(1).lower() == "x":
                atual["restringir"] = (m.group(2), [a.strip() for a in m.group(3).split(",") if a.strip()])
            continue
        if m := RX_ITEM.match(ln):
            if m.group(1).lower() == "x":
                atual["aceitos"].setdefault(m.group(2), [])
                if m.group(3):
                    atual["aceitos"][m.group(2)].append(m.group(3))
        elif m := RX_REVISADA.match(ln):
            atual["revisada"] = m.group(1).lower() == "x"
    return por_q, gerais


def aplicar(itens: list[dict], por_q: dict, gerais: dict) -> list[str]:
    log = []
    for it in itens:
        r = por_q.get(it["id"])
        if not r:
            continue
        novos = [{"norma": n, "artigos": sorted(set(a))} for n, a in sorted(r["aceitos"].items())]
        if novos != it.get("aceitos", []):
            log.append(f"{it['id']}: aceitos = {', '.join(n['norma'] + ' ' + '/'.join(n['artigos']) for n in novos) or '(nenhum)'}")
        if novos:
            it["aceitos"] = novos
        else:
            it.pop("aceitos", None)
        if r.get("restringir"):
            norma, arts = r["restringir"]
            if it.get("normas") != [norma] or it.get("artigos") != arts:
                it["normas"], it["artigos"] = [norma], arts
                log.append(f"{it['id']}: artigos esperados = {norma} art. {', '.join(arts)}")
        if r["revisada"] and it.get("origem", "").startswith("rascunho"):
            it["origem"] = "revisado"
            log.append(f"{it['id']}: revisado")
        if gerais.get("q22_palavra") and it["id"] == "q22" and "100%|cem por cento" in it["palavras_chave"]:
            it["palavras_chave"] = ["período adicional|periodo adicional"]
            log.append("q22: palavra-chave '100%' -> 'período adicional'")
    if gerais.get("incluir") and PROPOSTAS.exists():
        existentes = {it["id"] for it in itens}
        for ln in PROPOSTAS.read_text(encoding="utf-8").splitlines():
            if ln.strip() and (nova := json.loads(ln))["id"] in gerais["incluir"] and nova["id"] not in existentes:
                itens.append({**nova, "origem": "proposta_aprovada"})
                log.append(f"{nova['id']}: incluída no gabarito ({nova['categoria']})")
    if gerais.get("remover_10410"):
        log.append("AVISO: remoção do Decreto 10.410 marcada -> python scripts/ingerir.py --remover DEC-10410-2020 "
                   "e tire a entrada [[norma]] dele do data/fontes.toml")
    return log


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    por_q, gerais = ler_revisao(Path(sys.argv[1]).read_text(encoding="utf-8"))
    itens = [json.loads(ln) for ln in GABARITO.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for linha in aplicar(itens, por_q, gerais):
        print(linha)
    if "--simular" in sys.argv:
        print("(simulação: nada gravado)")
    else:
        GABARITO.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in itens), encoding="utf-8")
        print(f"gravado: {GABARITO.relative_to(RAIZ)}")
