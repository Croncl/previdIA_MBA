"""Conversas salvas do modo agente (herdado do LegIA0ff: data/historico_chats/<id>.json).

Cada arquivo: {"id", "titulo", "modelo", "criado", "atualizado", "mensagens": [{"role", "content"}], "resumo"}.
As mensagens já passaram pelo guardrail (CPF/NIT/NB/e-mail mascarados no nó entrada do agente).
A pasta está no .gitignore: não versionar conversas.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path

RX_ID = re.compile(r"^[0-9a-f]{8,32}$")


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


def _arquivo(pasta: Path, chat_id: str) -> Path:
    if not RX_ID.match(chat_id or ""):
        raise ValueError(f"id de conversa inválido: {chat_id!r}")
    return pasta / f"{chat_id}.json"


def texto(conteudo) -> str:
    """Conteúdo de uma mensagem como texto. O Gradio 6 devolve o histórico do Chatbot com o conteúdo em partes
    ([{"type": "text", "text": "..."}]); versões anteriores e o JSON salvo usam string."""
    if isinstance(conteudo, str):
        return conteudo
    if isinstance(conteudo, dict):
        return str(conteudo.get("text") or conteudo.get("content") or "")
    if isinstance(conteudo, (list, tuple)):
        return "\n".join(t for t in (texto(c) for c in conteudo) if t)
    return "" if conteudo is None else str(conteudo)


def normalizar(mensagens) -> list[dict]:
    """Histórico como [{"role", "content": str}] (descarta metadados do Gradio)."""
    return [{"role": m["role"], "content": texto(m.get("content"))} for m in (mensagens or [])
            if isinstance(m, dict) and m.get("role") in ("user", "assistant")]


def titulo_de(mensagens: list[dict], max_car: int = 60) -> str:
    primeira = next((texto(m["content"]) for m in mensagens if m["role"] == "user"), "conversa vazia")
    t = " ".join(primeira.split())
    return t if len(t) <= max_car else t[:max_car - 1] + "…"


def salvar(pasta: Path, chat_id: str, mensagens: list[dict], resumo: str = "", modelo: str = "",
           titulo: str = "") -> Path:
    arq = _arquivo(pasta, chat_id)
    agora = datetime.now().isoformat(timespec="seconds")
    anterior = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    criado = anterior.get("criado", agora)
    titulo = titulo or anterior.get("titulo_fixo", "")  # conversa juntada mantém o título dado na junção
    pasta.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps({"id": chat_id, "titulo": titulo or titulo_de(mensagens), "titulo_fixo": titulo,
                               "modelo": modelo, "criado": criado,
                               "atualizado": agora, "mensagens": normalizar(mensagens), "resumo": resumo},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    return arq


def carregar(pasta: Path, chat_id: str) -> dict:
    return json.loads(_arquivo(pasta, chat_id).read_text(encoding="utf-8"))


def listar(pasta: Path) -> list[dict]:
    """Mais recentes primeiro: [{"id", "titulo", "atualizado", "n"}]."""
    itens = []
    for arq in pasta.glob("*.json") if pasta.exists() else []:
        try:
            d = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if RX_ID.match(d.get("id", "")):
            itens.append({"id": d["id"], "titulo": d.get("titulo", ""), "atualizado": d.get("atualizado", ""),
                          "n": len(d.get("mensagens", []))})
    return sorted(itens, key=lambda x: x["atualizado"], reverse=True)


def excluir(pasta: Path, chat_id: str) -> None:
    _arquivo(pasta, chat_id).unlink(missing_ok=True)


def juntar(pasta: Path, ids: list[str]) -> str:
    """Junta conversas salvas numa nova, em ordem cronológica, com um separador antes de cada uma. As originais
    ficam como estão. Devolve o id da nova."""
    convs = sorted((carregar(pasta, i) for i in dict.fromkeys(ids)),
                   key=lambda d: (d.get("criado", ""), d.get("atualizado", "")))
    if len(convs) < 2:
        raise ValueError("escolha ao menos duas conversas para juntar")
    mensagens, resumos = [], []
    for d in convs:
        data = (d.get("criado") or "")[:16].replace("T", " ")
        mensagens.append({"role": "assistant", "content": f"**— Conversa “{d.get('titulo', '')}” ({data}) —**"})
        mensagens += normalizar(d.get("mensagens"))
        if d.get("resumo"):
            resumos.append(f"[{d.get('titulo', '')}] {d['resumo']}")
    novo = novo_id()
    salvar(pasta, novo, mensagens, "\n".join(resumos), convs[-1].get("modelo", ""),
           titulo=f"Junção de {len(convs)} conversas: {convs[0].get('titulo', '')}"[:80])
    return novo


def exportar_md(d: dict) -> str:
    """Conversa inteira em Markdown (para copiar num despacho, nota ou relatório)."""
    ln = [f"# {d.get('titulo', 'Conversa')}", "",
          f"Conversa com o CorregIA · criada em {(d.get('criado') or '')[:16].replace('T', ' ')} · "
          f"modelo {d.get('modelo') or '-'}", "",
          "> Respostas geradas por IA a partir do acervo indexado; confira as fontes citadas no texto oficial.", ""]
    for m in normalizar(d.get("mensagens")):
        ln += [f"**{'Pergunta' if m['role'] == 'user' else 'CorregIA'}:**", "", m["content"].strip(), ""]
    if d.get("resumo"):
        ln += ["---", "", "**Resumo da memória da conversa:**", "", d["resumo"].strip(), ""]
    return "\n".join(ln)


def sem_ultimo_turno(mensagens: list[dict]) -> list[dict]:
    """Remove a última pergunta do usuário e tudo o que veio depois dela."""
    i = max((j for j, m in enumerate(mensagens) if m["role"] == "user"), default=None)
    return mensagens if i is None else mensagens[:i]
