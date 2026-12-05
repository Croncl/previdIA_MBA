"""Portal da Transparência (API de dados da CGU): servidores, remuneração, viagens, cartão corporativo, pessoas,
contratos e cadastros de sanções. Endpoints e campos conferidos no Swagger oficial
(https://api.portaldatransparencia.gov.br/swagger-ui/index.html, /v3/api-docs).

Chave: cadastro pelo gov.br (conta prata/ouro ou CPF+senha com verificação em duas etapas); a chave chega por
e-mail. Fica SÓ no .env local (TRANSPARENCIA_API_KEY) e vai apenas no cabeçalho "chave-api-dados" das requisições.
Limites da API: 400 req/min (700 de 00h às 06h); APIs restritas, 180 req/min.

Privacidade (LGPD): consultas a dados de pessoas só para a finalidade da apuração. A interface manda CPF direto à
API oficial (não passa pelo modelo de IA, não é gravado); no agente, o CPF digitado é mascarado antes de chegar ao
modelo, então as ferramentas do agente buscam por nome/CNPJ/id.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from .config import CFG, RAIZ

API = "https://api.portaldatransparencia.gov.br/api-de-dados"

# nome -> rota, parâmetros aceitos (whitelist), rótulo; "paginada" = exige `pagina`
CONSULTAS = {
    "servidores": {"rota": "servidores", "rotulo": "Servidores do Poder Executivo Federal",
                   "params": ["nome", "cpf", "orgaoServidorLotacao", "orgaoServidorExercicio", "situacaoServidor",
                              "tipoServidor", "codigoFuncaoCargo"]},
    "servidor": {"rota": "servidores/{id}", "rotulo": "Servidor (ficha completa)", "params": ["id"],
                 "paginada": False},
    "remuneracao": {"rota": "servidores/remuneracao", "rotulo": "Remuneração do servidor no mês",
                    "params": ["id", "cpf", "mesAno"]},
    "viagens": {"rota": "viagens-por-cpf", "rotulo": "Viagens a serviço (por CPF)", "params": ["cpf"]},
    "cartoes": {"rota": "cartoes", "rotulo": "Cartão de pagamento (CPGF) por portador",
                "params": ["cpfPortador", "mesExtratoInicio", "mesExtratoFim", "codigoOrgao", "cpfCnpjFavorecido"]},
    "pessoa_fisica": {"rota": "pessoa-fisica", "rotulo": "Pessoa física (vínculos e benefícios)",
                      "params": ["cpf", "nis"], "paginada": False},
    "pessoa_juridica": {"rota": "pessoa-juridica", "rotulo": "Pessoa jurídica", "params": ["cnpj"],
                        "paginada": False},
    "contratos": {"rota": "contratos/cpf-cnpj", "rotulo": "Contratos com o Executivo Federal (por CPF/CNPJ)",
                  "params": ["cpfCnpj"]},
    "ceaf": {"rota": "ceaf", "rotulo": "CEAF — expulsões da Administração Federal",
             "params": ["cpfSancionado", "nomeSancionado", "orgaoLotacao", "dataPublicacaoInicio",
                        "dataPublicacaoFim"]},
    "ceis": {"rota": "ceis", "rotulo": "CEIS — empresas inidôneas e suspensas",
             "params": ["codigoSancionado", "nomeSancionado", "orgaoSancionador"]},
    "cnep": {"rota": "cnep", "rotulo": "CNEP — empresas punidas (Lei 12.846, resultado de PAR)",
             "params": ["codigoSancionado", "nomeSancionado", "orgaoSancionador"]},
    "cepim": {"rota": "cepim", "rotulo": "CEPIM — entidades sem fins lucrativos impedidas",
              "params": ["cnpjSancionado", "nomeSancionado", "orgaoEntidade"]},
    "leniencia": {"rota": "acordos-leniencia", "rotulo": "Acordos de leniência",
                  "params": ["cnpjSancionado", "nomeSancionado", "situacao"]},
}
SANCOES = ("ceaf", "ceis", "cnep", "cepim", "leniencia")
SO_DIGITOS = {"cpf", "cpfSancionado", "cpfPortador", "cnpj", "cpfCnpj", "codigoSancionado", "cnpjSancionado",
              "cpfCnpjFavorecido", "nis"}


class SemChave(RuntimeError):
    pass


# ---------------------------------------------------------------- limite de requisições (regras da API)
# Oficial: 700/min de 00h às 06h, 400/min no resto do dia, 180/min nas APIs restritas. Usamos 90% disso (folga para
# relógio e outros usos da mesma chave). Janela deslizante de 60 s, compartilhada por todas as threads do app.
ROTAS_RESTRITAS = {"despesas/documentos-por-favorecido", "bolsa-familia-disponivel-por-cpf-ou-nis",
                   "bolsa-familia-por-municipio", "bolsa-familia-sacado-por-nis",
                   "auxilio-emergencial-beneficiario-por-municipio", "auxilio-emergencial-por-cpf-ou-nis",
                   "auxilio-emergencial-por-municipio", "seguro-defeso-codigo"}
FOLGA = 0.9


def limite_por_minuto(rota: str, agora: float | None = None) -> int:
    if rota in ROTAS_RESTRITAS:
        return int(180 * FOLGA)
    hora = time.localtime(agora if agora is not None else time.time()).tm_hour
    return int((700 if hora < 6 else 400) * FOLGA)


class Limitador:
    """Janela deslizante: antes de cada requisição, espera se já houve `limite` chamadas nos últimos 60 s."""

    def __init__(self, relogio=time.monotonic, dormir=time.sleep):
        import threading
        self._chamadas: dict[str, list[float]] = {}
        self._trava = threading.Lock()
        self.relogio, self.dormir = relogio, dormir

    def aguardar(self, rota: str, espera_max: float = 65.0) -> float:
        grupo = "restrita" if rota in ROTAS_RESTRITAS else "geral"
        esperou = 0.0
        while True:
            with self._trava:
                agora = self.relogio()
                fila = [t for t in self._chamadas.get(grupo, []) if agora - t < 60]
                if len(fila) < limite_por_minuto(rota):
                    fila.append(agora)
                    self._chamadas[grupo] = fila
                    return esperou
                pausa = 60 - (agora - fila[0]) + 0.05
                self._chamadas[grupo] = fila
            if esperou + pausa > espera_max:
                raise RuntimeError("limite de requisições por minuto da API atingido; tente de novo em instantes")
            self.dormir(pausa)
            esperou += pausa


LIMITADOR = Limitador()


# ---------------------------------------------------------------- chave (só no .env local)
def chave() -> str:
    """Lida a cada chamada: a chave salva pela interface vale sem reiniciar."""
    return (os.environ.get("TRANSPARENCIA_API_KEY") or CFG.transparencia_chave or "").strip()


def disponivel() -> bool:
    return bool(chave())


def chave_mascarada() -> str:
    c = chave()
    return f"••••{c[-4:]}" if len(c) >= 8 else ("definida" if c else "")


def salvar_chave(valor: str, env: Path | None = None) -> None:
    """Grava TRANSPARENCIA_API_KEY no .env local (cria a partir do .env.example se não existir). Vazio = remove."""
    valor = (valor or "").strip()
    if valor and not re.fullmatch(r"[A-Za-z0-9_\-]{8,128}", valor):
        raise ValueError("chave em formato inesperado (esperado: letras e números, sem espaços)")
    env = env or RAIZ / ".env"
    if not env.exists():
        exemplo = RAIZ / ".env.example"
        env.write_text(exemplo.read_text(encoding="utf-8") if exemplo.exists() else "", encoding="utf-8")
    linhas = [ln for ln in env.read_text(encoding="utf-8").splitlines()
              if not ln.strip().startswith("TRANSPARENCIA_API_KEY=")]
    linhas.append(f"TRANSPARENCIA_API_KEY={valor}")
    env.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    try:
        env.chmod(0o600)  # só o dono lê
    except OSError:
        pass
    os.environ["TRANSPARENCIA_API_KEY"] = valor


# ---------------------------------------------------------------- consulta
def consultar(nome: str, pagina: int = 1, sessao=None, **params) -> list | dict:
    if nome not in CONSULTAS:
        raise ValueError(f"consulta desconhecida: {nome!r}")
    if not disponivel():
        raise SemChave("Portal da Transparência: cadastre a chave em Configurações (fica só no .env local).")
    c = CONSULTAS[nome]
    q = {}
    for k, v in params.items():
        if k not in c["params"] or v in (None, ""):
            continue
        v = str(v).strip()
        q[k] = re.sub(r"\D", "", v) if k in SO_DIGITOS else v
    if not q:
        raise ValueError(f"informe ao menos um destes campos: {', '.join(c['params'])}")
    rota = c["rota"]
    if "{id}" in rota:
        rota = rota.replace("{id}", q.pop("id"))
    if c.get("paginada", True):
        q["pagina"] = int(pagina or 1)
    from .corpus import sessao_http

    s = sessao or sessao_http()
    for tentativa in range(2):
        LIMITADOR.aguardar(c["rota"])
        r = s.get(f"{API}/{rota}", params=q, timeout=CFG.download_timeout,
                  headers={"chave-api-dados": chave(), "Accept": "application/json"})
        if r.status_code != 429 or tentativa:
            break
        espera = min(60.0, float(r.headers.get("Retry-After") or 30))  # a API pediu calma: respeita e tenta 1 vez
        time.sleep(espera)
    if r.status_code in (401, 403):
        raise SemChave("a API recusou a chave (confira em Configurações)")
    if r.status_code == 429:
        raise RuntimeError("limite de requisições da API atingido; aguarde um minuto")
    r.raise_for_status()
    return r.json() if r.content else []


def testar_chave() -> str:
    """Chamada barata para validar a chave."""
    t0 = time.time()
    consultar("ceis", nomeSancionado="teste")
    return f"chave aceita ({time.time() - t0:.1f} s)"


# ---------------------------------------------------------------- resumo legível
def _v(d, caminho: str):
    for p in caminho.split("."):
        if isinstance(d, list):
            d = d[0] if d else None
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d


def _achatar(d, prefixo="", saida=None, limite=40):
    saida = saida if saida is not None else []
    if len(saida) >= limite:
        return saida
    if isinstance(d, dict):
        for k, v in d.items():
            _achatar(v, f"{prefixo}{k}.", saida, limite)
    elif isinstance(d, list):
        for i, v in enumerate(d[:3]):
            _achatar(v, f"{prefixo}{i}.", saida, limite)
    elif d not in (None, "", "Sem informação"):
        saida.append((prefixo.rstrip("."), str(d)))
    return saida


def _ficha(item):
    for k in ("fichasCargoEfetivo", "fichasFuncao", "fichasAposentadoria", "fichasPensaoCivil", "fichasMilitar",
              "fichasDemaisSituacoes", "fichasReformado", "fichasPensaoMilitar"):
        if item.get(k):
            return item[k][0]
    return {}


CAMPOS = {
    "servidores": lambda it: [
        ("Nome", _v(it, "servidor.pessoa.nome") or _ficha(it).get("nome")),
        ("CPF", _v(it, "servidor.pessoa.cpfFormatado") or _ficha(it).get("cpfDescaracterizado")),
        ("Matrícula", _v(it, "servidor.codigoMatriculaFormatado")),
        ("Situação", _v(it, "servidor.situacao") or _ficha(it).get("situacaoServidor")),
        ("Tipo", _v(it, "servidor.tipoServidor")),
        ("Cargo", _ficha(it).get("cargo")), ("Função", _ficha(it).get("funcao")),
        ("Lotação", _v(it, "servidor.orgaoServidorLotacao.nome") or _ficha(it).get("orgaoLotacao")),
        ("Exercício", _v(it, "servidor.orgaoServidorExercicio.nome") or _ficha(it).get("orgaoExercicio")),
        ("UORG exercício", _ficha(it).get("uorgExercicio")),
        ("Regime jurídico", _ficha(it).get("regimeJuridico")), ("Jornada", _ficha(it).get("jornadaTrabalho")),
        ("Ingresso no serviço público", _ficha(it).get("dataIngressoServicoPublico")),
        ("Ingresso no órgão", _ficha(it).get("dataIngressoOrgao")),
        ("Afastado", "sim" if _v(it, "servidor.flagAfastado") == 1 else None),
        ("id (para remuneração)", _v(it, "servidor.id")),
    ],
    "remuneracao": lambda it: [("Servidor", _v(it, "servidor.pessoa.nome"))] + [
        x for r in (it.get("remuneracoesDTO") or []) for x in [
            ("Mês", r.get("mesAnoPorExtenso") or r.get("mesAno")),
            ("Remuneração básica bruta", r.get("remuneracaoBasicaBruta")),
            ("Gratificação natalina", r.get("gratificacaoNatalina")), ("Férias", r.get("ferias")),
            ("Outras remunerações eventuais", r.get("outrasRemuneracoesEventuais")),
            ("Verbas indenizatórias", r.get("verbasIndenizatorias") or r.get("verbasIndenizatoriasCivil")),
            ("Jetons", r.get("valorTotalJetons")), ("Honorários advocatícios", r.get("valorTotalHonorariosAdvocaticios")),
            ("Imposto de renda retido", r.get("impostoRetidoNaFonte")),
            ("Previdência oficial", r.get("previdenciaOficial")),
            ("Abate-teto", r.get("abateRemuneracaoBasicaBruta")),
            ("Total após deduções", r.get("valorTotalRemuneracaoAposDeducoes")),
        ]],
    "viagens": lambda it: [
        ("Beneficiário", _v(it, "beneficiario.nome")), ("Cargo", _v(it, "cargo.descricao")),
        ("Período", f"{it.get('dataInicioAfastamento', '')} a {it.get('dataFimAfastamento', '')}"),
        ("Motivo", _v(it, "viagem.motivo")), ("Órgão", _v(it, "orgao.nome")), ("Situação", it.get("situacao")),
        ("Diárias", it.get("valorTotalDiarias")), ("Passagens", it.get("valorTotalPassagem")),
        ("Total", it.get("valorTotalViagem")), ("Urgente", _v(it, "viagem.urgenciaViagem")),
    ],
    "ceaf": lambda it: [
        ("Nome", _v(it, "punicao.nomePunido") or _v(it, "pessoa.nome")),
        ("CPF", _v(it, "punicao.cpfPunidoFormatado")), ("Punição", _v(it, "tipoPunicao.descricao")),
        ("Publicação", it.get("dataPublicacao")), ("Portaria", _v(it, "punicao.portaria")),
        ("Processo", _v(it, "punicao.processo")),
        ("DOU", " ".join(x for x in [f"seção {_v(it, 'punicao.secaoDOU')}" if _v(it, "punicao.secaoDOU") else "",
                                     f"pág. {_v(it, 'punicao.paginaDOU')}" if _v(it, "punicao.paginaDOU") else ""] if x)),
        ("Órgão de lotação", _v(it, "orgaoLotacao.nome")), ("Cargo efetivo", it.get("cargoEfetivo")),
        ("Cargo em comissão", it.get("cargoComissao")),
        ("Fundamentação", "; ".join(f.get("descricao", "") for f in it.get("fundamentacao") or [])),
    ],
}


def resumir(nome: str, item) -> list[tuple[str, str]]:
    """[(campo, valor)] legíveis; consultas sem resumo próprio: campos achatados (até 40)."""
    if not isinstance(item, dict):
        return [("valor", str(item))]
    f = CAMPOS.get(nome)
    pares = [(k, v) for k, v in (f(item) if f else []) if v not in (None, "", "None", " a ")]
    return pares or [(k.replace(".", " › "), v) for k, v in _achatar(item)]


def formatar(nome: str, dados, maximo: int = 10) -> str:
    """Texto para o agente."""
    itens = dados if isinstance(dados, list) else [dados]
    if not itens or itens == [{}]:
        return f"Nenhum registro em {CONSULTAS[nome]['rotulo']} para essa busca."
    ln = [f"{CONSULTAS[nome]['rotulo']} — {len(itens)} registro(s) nesta página:"]
    for i, it in enumerate(itens[:maximo], 1):
        ln.append(f"[{i}] " + "; ".join(f"{k}: {v}" for k, v in resumir(nome, it)))
    return "\n".join(ln)


def para_json(nome: str, dados) -> dict:
    itens = dados if isinstance(dados, list) else ([dados] if dados else [])
    return {"consulta": nome, "rotulo": CONSULTAS[nome]["rotulo"],
            "itens": [{"campos": resumir(nome, it), "bruto": json.dumps(it, ensure_ascii=False)[:6000]}
                      for it in itens]}
