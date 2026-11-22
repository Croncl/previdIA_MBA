"""Cliente LLM OpenAI-compativel (Ollama) com politica de sigilo (falha fechada)."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import jsonschema

from .config import Settings

HOSTS_LOCAIS = {"localhost", "127.0.0.1", "::1"}


class SigiloError(RuntimeError):
    """Endpoint externo bloqueado pela politica de sigilo."""


class JsonInvalidoError(ValueError):
    """Resposta do LLM nao validou no schema apos o retry."""


def endpoint_local(url: str, sigilo: str = "sigiloso") -> str:
    """Devolve a URL se permitida. Fora de 'publico', so aceita loopback (falha fechada)."""
    p = urlparse(url)
    if p.scheme not in {"http", "https"} or not p.hostname:
        raise SigiloError(f"URL invalida: {url!r}")
    if sigilo.lower() != "publico" and p.hostname.lower() not in HOSTS_LOCAIS:
        raise SigiloError(f"SIGILO={sigilo!r} bloqueia endpoint externo: {p.hostname}")
    return url


def criar_cliente(s: Settings | None = None):
    """Cria o cliente OpenAI apontando para o endpoint validado."""
    from openai import OpenAI

    s = s or Settings.carregar()
    return OpenAI(base_url=endpoint_local(s.llm_base_url, s.sigilo), api_key=s.llm_api_key)


def _args(s: Settings, modelo: str | None, mensagens: list[dict], temperatura: float | None) -> dict:
    return dict(
        model=modelo or s.llm_model,
        messages=mensagens,
        temperature=s.temperatura if temperatura is None else temperatura,
        max_tokens=s.llm_max_tokens,
        # Ollama pode ignorar 'options' no endpoint /v1; o num_ctx efetivo e medido no M05.
        extra_body={"options": {"num_ctx": s.num_ctx}},
    )


def chat(mensagens: list[dict], s: Settings | None = None, modelo: str | None = None,
         temperatura: float | None = None, cliente=None) -> str:
    s = s or Settings.carregar()
    cliente = cliente or criar_cliente(s)
    r = cliente.chat.completions.create(**_args(s, modelo, mensagens, temperatura))
    return r.choices[0].message.content or ""


def _extrair_json(texto: str) -> object:
    limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip())
    return json.loads(limpo)


def chat_json(mensagens: list[dict], schema: dict, s: Settings | None = None,
              modelo: str | None = None, cliente=None, tentativas: int = 2) -> dict:
    """Pede JSON, valida com jsonschema; 1 retry informando o erro ao modelo."""
    s = s or Settings.carregar()
    cliente = cliente or criar_cliente(s)
    msgs = list(mensagens)
    ultimo_erro = ""
    for _ in range(tentativas):
        r = cliente.chat.completions.create(
            **_args(s, modelo, msgs, None), response_format={"type": "json_object"})
        bruto = r.choices[0].message.content or ""
        try:
            obj = _extrair_json(bruto)
            jsonschema.validate(obj, schema)
            return obj
        except (json.JSONDecodeError, jsonschema.ValidationError) as e:
            ultimo_erro = str(e).splitlines()[0]
            msgs = msgs + [
                {"role": "assistant", "content": bruto},
                {"role": "user", "content": f"JSON invalido ({ultimo_erro}). Responda so com JSON valido."},
            ]
    raise JsonInvalidoError(ultimo_erro)


@dataclass
class Medicao:
    modelo: str
    resposta: str
    ttft_s: float
    total_s: float
    tokens: int
    tokens_por_s: float


def medir(mensagens: list[dict], s: Settings | None = None, modelo: str | None = None,
          cliente=None) -> Medicao:
    """Chamada em streaming: tempo ate o 1o token (ttft), total e tokens/s."""
    s = s or Settings.carregar()
    cliente = cliente or criar_cliente(s)
    args = _args(s, modelo, mensagens, None)
    t0 = time.perf_counter()
    ttft, partes, n_chunks, usados = None, [], 0, 0
    for ch in cliente.chat.completions.create(
            **args, stream=True, stream_options={"include_usage": True}):
        if getattr(ch, "usage", None):
            usados = ch.usage.completion_tokens or 0
        if ch.choices and ch.choices[0].delta.content:
            if ttft is None:
                ttft = time.perf_counter() - t0
            partes.append(ch.choices[0].delta.content)
            n_chunks += 1
    total = time.perf_counter() - t0
    tokens = usados or n_chunks
    ttft = ttft if ttft is not None else total
    geracao = total - ttft
    return Medicao(args["model"], "".join(partes), round(ttft, 3), round(total, 3), tokens,
                   round(tokens / geracao, 1) if geracao > 0 else 0.0)
