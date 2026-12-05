"""Cadastros de sanções do Portal da Transparência (API de dados da CGU). Opcional: exige chave gratuita.

  CEAF  Cadastro de Expulsões da Administração Federal: demissão, cassação de aposentadoria, destituição (servidor)
  CEIS  Cadastro de Empresas Inidôneas e Suspensas
  CNEP  Cadastro Nacional de Empresas Punidas (sanções da Lei 12.846: resultado de PAR)

Chave: https://portaldatransparencia.gov.br/api-de-dados/cadastrar-email -> TRANSPARENCIA_API_KEY no .env.
Como a busca no DOU, os termos saem da máquina (API pública da CGU). CPF digitado é recusado: busque por nome.
Os nomes dos campos da API mudam com o tempo: a formatação procura campos conhecidos e cai para o JSON resumido.
"""
from __future__ import annotations

import json

from .config import CFG

API = "https://api.portaldatransparencia.gov.br/api-de-dados"
CADASTROS = {"ceaf": "expulsões de servidores (CEAF)", "ceis": "empresas inidôneas e suspensas (CEIS)",
             "cnep": "empresas punidas — Lei 12.846 (CNEP)"}


class SemChave(RuntimeError):
    pass


def disponivel() -> bool:
    return bool(CFG.transparencia_chave)


def consultar(cadastro: str, nome: str = "", cnpj: str = "", pagina: int = 1, sessao=None) -> list[dict]:
    cadastro = cadastro.lower().strip()
    if cadastro not in CADASTROS:
        raise ValueError(f"cadastro inválido: {cadastro!r} (use {', '.join(CADASTROS)})")
    if not disponivel():
        raise SemChave("Portal da Transparência: defina TRANSPARENCIA_API_KEY no .env (chave gratuita em "
                       "portaldatransparencia.gov.br/api-de-dados/cadastrar-email).")
    from .corpus import sessao_http
    from .limpeza import mascarar_pii

    nome, pii = mascarar_pii((nome or "").strip())
    if pii:
        raise ValueError("não envie CPF/NIT/e-mail: busque pelo nome")
    params = {"pagina": pagina}
    if nome:
        params["nomeSancionado"] = nome
    if cnpj and cadastro != "ceaf":
        params["codigoSancionado"] = "".join(c for c in cnpj if c.isdigit())
    s = sessao or sessao_http()
    r = s.get(f"{API}/{cadastro}", params=params, headers={"chave-api-dados": CFG.transparencia_chave,
                                                           "Accept": "application/json"},
              timeout=CFG.download_timeout)
    r.raise_for_status()
    dados = r.json()
    return dados if isinstance(dados, list) else [dados]


def _achar(d, *chaves):
    """Primeiro valor encontrado (busca em profundidade) para qualquer das chaves."""
    if isinstance(d, dict):
        for k in chaves:
            if d.get(k) not in (None, "", [], {}):
                v = d[k]
                return v.get("descricao") or v.get("nome") or v if isinstance(v, dict) else v
        for v in d.values():
            achado = _achar(v, *chaves)
            if achado not in (None, ""):
                return achado
    elif isinstance(d, list):
        for v in d:
            achado = _achar(v, *chaves)
            if achado not in (None, ""):
                return achado
    return None


def formatar(cadastro: str, itens: list[dict], maximo: int = 10) -> str:
    if not itens:
        return f"Nenhum registro no {CADASTROS.get(cadastro, cadastro)} para essa busca."
    ln = [f"{CADASTROS[cadastro]} — {len(itens)} registro(s) nesta página:"]
    for i, it in enumerate(itens[:maximo], 1):
        campos = {
            "nome": _achar(it, "nomePunido", "nomeSancionado", "nome", "razaoSocialReceita", "nomeInformadoOrgaoSancionador"),
            "sanção": _achar(it, "tipoPunicao", "tipoSancao", "punicao"),
            "publicação": _achar(it, "dataPublicacao", "dataPublicacaoSancao"),
            "órgão": _achar(it, "orgaoLotacao", "orgaoSancionador"),
            "fundamento": _achar(it, "fundamentacao", "fundamentacaoLegal"),
            "processo": _achar(it, "numeroProcesso"),
            "DOU": _achar(it, "portaria", "paginaDOU", "secaoDOU"),
        }
        campos = {k: ("; ".join(x.get("descricao") or x.get("nome") or str(x) if isinstance(x, dict) else str(x)
                                for x in v) if isinstance(v, list) else v) for k, v in campos.items()}
        txt = "; ".join(f"{k}: {v}" for k, v in campos.items() if v not in (None, ""))
        ln.append(f"[{i}] {txt or json.dumps(it, ensure_ascii=False)[:400]}")
    return "\n".join(ln)
