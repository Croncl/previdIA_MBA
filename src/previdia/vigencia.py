"""Camada histórica: normas revogadas no acervo como REFERÊNCIA, sem virar resposta atual.

Por que ter normas revogadas (ex.: IN 77/2015, IN 45/2010): na previdência vale a norma da data do fato
(tempus regit actum) — revisões, processos antigos e direito adquirido pedem a regra da época.
Regras:
  * no fontes.toml: `vigente = false`, `revogada_por = "IN-128-2022"`, `vigencia_inicio`/`vigencia_fim` (ISO);
  * a busca normal só usa normas vigentes; as revogadas entram quando a pergunta indica época passada
    (`pede_historico`), cita a norma revogada, ou quando o usuário liga "incluir revogadas";
  * toda citação de trecho revogado leva o aviso de `aviso_revogada`;
  * a ontologia ganha a aresta curada "revoga" (revogada_por -> norma), confiança 1.0.
"""
from __future__ import annotations

import re
from datetime import date

# "em 2016", "antes de 2022", "na época", "à época", "redação anterior", "IN 77", "IN 45", "revogada"...
_ANO_PASSADO = r"(?:19[89]\d|20[01]\d|202[01])"
RX_HISTORICO = re.compile(
    rf"\b(?:em|no ano de|até|antes de|desde|entre|de)\s+{_ANO_PASSADO}\b|"
    r"\bna época\b|\bà época\b|\ba época\b|\bépoca d[oa]\b|\bnaquela época\b|"
    r"\bredação (?:anterior|antiga|original)\b|\bregra antiga\b|\bantes da (?:IN|instrução normativa) 128\b|"
    r"\b(?:IN|instru[çc][ãa]o normativa)\s*(?:n[º°o.]*\s*)?(?:77|45|20|11)\b|"
    r"\brevogad[ao]s?\b|\brevoga[çc][ãa]o\b|\bhist[óo]ric[oa]\b|\bdireito adquirido\b|\btempus regit\b|"
    r"\bem vigor\b|\bainda vale\b|\bainda est[áa] valendo\b|\bvig[êe]ncia\b",  # "vigente" fica de fora:
    # "qual a regra vigente?" pede a regra ATUAL, não a camada histórica
    re.IGNORECASE)


def pede_historico(pergunta: str) -> bool:
    """A pergunta pede a regra de uma época passada (ou cita norma revogada)?"""
    return bool(RX_HISTORICO.search(pergunta or ""))


def rotulo_norma(norma_id: str) -> str:
    """'IN-128-2022' -> 'IN 128/2022' (para avisos; o rótulo completo vem do Chunk quando há)."""
    partes = norma_id.split("-")
    return f"{partes[0]} {partes[1]}/{partes[2]}" if len(partes) == 3 else norma_id


def aviso_revogada(fonte: dict) -> str:
    """Aviso anexado à citação de um trecho de norma revogada (fonte = dict de montar_fontes/artefato)."""
    por = fonte.get("revogada_por")
    fim = fonte.get("vigencia_fim")
    quando = f" em {fim}" if fim else ""
    if not por and ", art." in fonte.get("rotulo", ""):  # norma vigente, só o dispositivo revogado
        return f"⚠️ {fonte['rotulo']}: dispositivo revogado (a nota de revogação está no texto oficial)."
    return (f"⚠️ {fonte.get('rotulo', '')}: norma revogada{' pela ' + rotulo_norma(por) if por else ''}{quando}. "
            "Referência histórica (regra da época do fato); para casos atuais use a norma vigente.")


def aplicar_metadados(docs: list[dict], fontes: list) -> list[dict]:
    """Copia vigência/revogação do fontes.toml para os documentos (vale mesmo para documento já extraído antes, que
    não é reprocessado quando o arquivo não muda)."""
    por_id = {f.norma_id: f for f in fontes}
    for d in docs:
        f = por_id.get(d["norma_id"])
        if f is None:
            continue
        if getattr(f, "tipo", ""):  # reclassificação no cadastro vale sem reextrair (ex.: Manual -> Ementário)
            d["tipo"] = f.tipo
        if getattr(f, "titulo", ""):
            d["titulo"] = f.titulo
        d["vigente"] = bool(getattr(f, "vigente", True))
        d["revogada_por"] = getattr(f, "revogada_por", "") or ""
        d["vigencia_fim"] = getattr(f, "vigencia_fim", "") or ""
        d["papel"] = getattr(f, "papel", "principal") or "principal"
    return docs


def vigente_em(inicio: str, fim: str, dia: date) -> bool:
    """A norma vigorava no dia? (strings ISO; vazio = sem limite)."""
    d = dia.isoformat()
    return (not inicio or inicio <= d) and (not fim or d < fim)
