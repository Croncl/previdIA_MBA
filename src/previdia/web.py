"""Ferramentas web do agente (herdadas do "MCP da comunidade" do LegIA0ff): buscar_web e buscar_url.

DESLIGADAS POR PADRÃO. Só entram no agente com SIGILO=publico E AGENTE_WEB=true (CFG.web_liberada), porque a
consulta digitada sai da máquina. Mesmo ligadas:
  * buscar_url só aceita http/https para endereço público (recusa IP privado/loopback: evita SSRF) e
    revalida cada redirecionamento;
  * o resultado entra como artefato de origem "web": a fonte anexada avisa que NÃO é o acervo oficial.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

MAX_CAR_PAGINA = 3000
TIMEOUT = 20
MAX_REDIRECIONAMENTOS = 4


def url_segura(url: str) -> bool:
    """Só http/https cujo host resolve para endereço público."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        enderecos = {i[4][0] for i in socket.getaddrinfo(p.hostname, p.port or None)}
    except OSError:
        return False
    for e in enderecos:
        ip = ipaddress.ip_address(e.split("%")[0])
        if not ip.is_global:
            return False
    return bool(enderecos)


def _buscar_ddg(consulta: str, n: int) -> list[dict]:
    from ddgs import DDGS  # dependência opcional: pip install ddgs

    return list(DDGS().text(consulta, region="br-pt", max_results=n))


def buscar_web(consulta: str, n: int = 5, buscar_fn=None) -> tuple[str, list[dict]]:
    try:
        res = (buscar_fn or _buscar_ddg)(consulta, n)
    except Exception as e:  # rede fora, pacote ausente, limite do buscador
        return f"Falha na busca web: {e}", []
    if not res:
        return "Nenhum resultado na web.", []
    txt = "\n\n".join(f"[{i}] {r.get('title', '')}\n{r.get('href', '')}\n{r.get('body', '')}"
                      for i, r in enumerate(res, 1))
    art = [{"rotulo": r.get("href", ""), "texto": r.get("body", ""), "origem": "web"} for r in res]
    return "Snippets da web (não são o texto oficial; use buscar_url para ler a página):\n\n" + txt, art


def _baixar(url: str) -> tuple[str, str]:
    import requests

    for _ in range(MAX_REDIRECIONAMENTOS + 1):
        if not url_segura(url):
            raise PermissionError(f"URL recusada (não pública ou esquema inválido): {url}")
        r = requests.get(url, timeout=TIMEOUT, allow_redirects=False, headers={"User-Agent": "previdia/1.0"})
        if r.is_redirect and r.headers.get("location"):
            url = urljoin(url, r.headers["location"])
            continue
        r.raise_for_status()
        return url, r.text
    raise PermissionError("redirecionamentos demais")


def buscar_url(url: str, baixar_fn=None) -> tuple[str, list[dict]]:
    try:
        final, html = (baixar_fn or _baixar)(url)
    except Exception as e:
        return f"Não foi possível ler a URL: {e}", []
    from bs4 import BeautifulSoup

    sopa = BeautifulSoup(html, "lxml")
    for tag in sopa(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    texto = " ".join(sopa.get_text(" ").split())[:MAX_CAR_PAGINA]
    if not texto:
        return "Página sem texto legível.", []
    return f"Conteúdo de {final} (texto da web, conferir no oficial):\n{texto}", \
        [{"rotulo": final, "texto": texto, "origem": "web"}]
