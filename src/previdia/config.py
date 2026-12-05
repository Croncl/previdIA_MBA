"""Configuração central (lida do .env). Edite o .env, não este arquivo.

Política de sigilo herdada do LegIA0ff:
  SIGILO=sigiloso -> só endpoint local/rede privada; qualquer URL externa é recusada (falha fechada).
  SIGILO=publico  -> permite endpoint externo e, com AGENTE_WEB=true, as ferramentas buscar_web/buscar_url.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv é opcional
    def load_dotenv(*_a, **_k):
        return False

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")


def chaves_faltando(env: Path = RAIZ / ".env", exemplo: Path = RAIZ / ".env.example") -> list[str]:
    """Chaves do .env.example ausentes no .env (o .env antigo esconde padrões novos: ver DIARIO M10)."""
    if not env.exists() or not exemplo.exists():
        return []

    def chaves(p: Path) -> set[str]:
        return {ln.split("=", 1)[0].strip() for ln in p.read_text(encoding="utf-8").splitlines()
                if "=" in ln and not ln.lstrip().startswith("#")}

    return sorted(chaves(exemplo) - chaves(env))


if _faltam := chaves_faltando():
    import sys as _sys
    print(f"aviso: o .env não tem {', '.join(_faltam)} (existem no .env.example); valem os padrões do código. "
          "Compare os dois arquivos.", file=_sys.stderr)


def _env(nome: str, padrao: str) -> str:
    return os.getenv(nome, padrao).strip()


@dataclass(frozen=True)
class Config:
    # LLM (Ollama, API nativa)
    llm_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", "http://127.0.0.1:11434"))
    llm_modelo: str = field(default_factory=lambda: _env("LLM_MODEL", "qwen3.5:4b"))
    llm_reserva: str = field(default_factory=lambda: _env("LLM_MODEL_RESERVA", "qwen3.5:9b-mtp-q8_0"))
    llm_num_ctx: int = field(default_factory=lambda: int(_env("LLM_NUM_CTX", "8192")))
    llm_temperatura: float = field(default_factory=lambda: float(_env("LLM_TEMPERATURE", "0.1")))
    llm_max_tokens: int = field(default_factory=lambda: int(_env("LLM_MAX_TOKENS", "400")))
    llm_pensar: bool = field(default_factory=lambda: _env("LLM_PENSAR", "false").lower() == "true")
    # folga mínima de RAM ao carregar um modelo (GPU integrada fixa os pesos na RAM): sem folga, roda na CPU
    margem_memoria_gb: float = field(default_factory=lambda: float(_env("MARGEM_MEMORIA_GB", "10")))
    sigilo: str = field(default_factory=lambda: _env("SIGILO", "sigiloso"))
    # Agente
    agente_web: bool = field(default_factory=lambda: _env("AGENTE_WEB", "false").lower() == "true")
    agente_max_msgs: int = field(default_factory=lambda: int(_env("AGENTE_MAX_MSGS", "10")))
    # Downloads (Planalto, Portal IN, DOU): tentativas com espera exponencial (espera, 2x, 4x... até 120 s)
    download_tentativas: int = field(default_factory=lambda: int(_env("DOWNLOAD_TENTATIVAS", "4")))
    download_timeout: int = field(default_factory=lambda: int(_env("DOWNLOAD_TIMEOUT", "60")))
    download_espera: float = field(default_factory=lambda: float(_env("DOWNLOAD_ESPERA", "5")))
    # Recuperação
    emb_modelo: str = field(default_factory=lambda: _env("RAG_EMB_MODEL", "ollama:bge-m3"))
    k: int = field(default_factory=lambda: int(_env("RAG_K", "5")))
    limiar_abstencao: float = field(default_factory=lambda: float(_env("RAG_LIMIAR", "0.0")))
    # hierarquia normativa na fusão híbrida: "Tipo=peso;Tipo=peso" (vazio = desligado). Ver D-25.
    # Branch correicional: lei/decreto/IN/portaria normativa no topo; entendimentos (nota técnica, parecer,
    # enunciado, formulação, jurisprudência) logo abaixo; manuais e guias como apoio.
    pesos_tipo_txt: str = field(default_factory=lambda: _env(
        "RAG_PESOS_TIPO", "Instrução Normativa=0.9;Portaria Normativa=0.9;Resolução=0.9;Parecer=0.85;Enunciado=0.85;Súmula Vinculante=0.9;Súmula=0.8;Tema=0.85;Portaria=0.8;Portaria Conjunta=0.8;Orientação Normativa=0.8;Nota Técnica=0.75;Formulação=0.7;Decisão Judicial=0.7;Acórdão=0.7;Ofício-Circular=0.6;Memorando-Circular=0.6;Despacho=0.6;Guia=0.55;Perguntas e Respostas=0.55;Manual=0.6;Estudo Técnico=0.6;Ementário=0.6;Cartilha=0.5"))
    # diversidade no top-k (0 = sem limite): partes do mesmo artigo (D-32) e trechos da mesma norma (D-27)
    # Reordenação por cross-encoder (vazio = desligado): modelo do Hugging Face, quantos candidatos, peso da hierarquia
    reranker: str = field(default_factory=lambda: _env("RAG_RERANKER", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"))
    rerank_n: int = field(default_factory=lambda: int(_env("RAG_RERANK_N", "20")))
    rerank_peso_tipo: bool = field(default_factory=lambda: _env("RAG_RERANK_PESO_TIPO", "true").lower() == "true")
    max_por_artigo: int = field(default_factory=lambda: int(_env("RAG_MAX_POR_ARTIGO", "1")))
    max_por_norma: int = field(default_factory=lambda: int(_env("RAG_MAX_POR_NORMA", "0")))
    peso_alteradora: float = field(default_factory=lambda: float(_env("RAG_PESO_ALTERADORA", "0.35")))
    # Busca no DOU (pesquisa.in.gov.br, sistema público da Imprensa Nacional). Os TERMOS da busca saem da máquina:
    # não pesquise nome de investigado em processo sigiloso sem necessidade. DOU_BUSCA=false desliga.
    dou_busca: bool = field(default_factory=lambda: _env("DOU_BUSCA", "true").lower() == "true")
    # Portal da Transparência (CEAF = expulsões de servidores; CEIS/CNEP = empresas sancionadas, PAR). Chave
    # gratuita: https://portaldatransparencia.gov.br/api-de-dados/cadastrar-email . Vazia = ferramenta desligada.
    transparencia_chave: str = field(default_factory=lambda: _env("TRANSPARENCIA_API_KEY", ""))
    # Edições antigas de manuais/guias/ementários e coletâneas (material orientativo histórico): fora do índice por
    # padrão — a regra da época vem da norma revogada, que continua na camada histórica (D-64). true = indexa.
    indexar_orientativo_historico: bool = field(
        default_factory=lambda: _env("INDEXAR_ORIENTATIVO_HISTORICO", "false").lower() == "true")
    # Interface web (FastAPI): endereço e porta
    web_host: str = field(default_factory=lambda: _env("WEB_HOST", "127.0.0.1"))
    web_porta: int = field(default_factory=lambda: int(_env("WEB_PORTA", "7861")))
    # Caminhos. Branch correicional: diretórios próprios (data_corr/, index_corr/, results_corr/), para não
    # misturar com o índice previdenciário do branch main na mesma pasta de trabalho.
    dir_dados: Path = field(default_factory=lambda: RAIZ / _env("DIR_DADOS", "data_corr"))
    dir_indice: Path = field(default_factory=lambda: RAIZ / _env("DIR_INDICE", "index_corr"))
    dir_resultados: Path = field(default_factory=lambda: RAIZ / _env("DIR_RESULTADOS", "results_corr"))

    @property
    def dir_normativos(self) -> Path:
        return self.dir_dados / "normativos"

    @property
    def arq_chunks(self) -> Path:
        return self.dir_dados / "chunks" / "chunks.jsonl"

    @property
    def arq_manifesto(self) -> Path:
        return self.dir_dados / "manifesto.json"

    @property
    def arq_fontes(self) -> Path:
        return self.dir_dados / "fontes.toml"

    @property
    def arq_gabarito(self) -> Path:
        return self.dir_dados / "gabarito" / "perguntas.jsonl"

    @property
    def pesos_tipo(self) -> dict[str, float]:
        pares = (x.split("=", 1) for x in self.pesos_tipo_txt.split(";") if "=" in x)
        return {k.strip(): float(v) for k, v in pares}

    @property
    def dir_chats(self) -> Path:
        return self.dir_dados / "historico_chats"

    @property
    def web_liberada(self) -> bool:
        """Busca na web só com SIGILO=publico E AGENTE_WEB=true (duas chaves; padrão: desligada)."""
        return self.sigilo == "publico" and self.agente_web

    @property
    def arq_ontologia(self) -> Path:
        return self.dir_dados / "ontologia" / "normas.ttl"


def endpoint_local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    privados = ("localhost", "127.", "10.", "192.168.", "ollama", "host.docker.internal")
    return host.startswith(privados) or any(host.startswith(f"172.{i}.") for i in range(16, 32))


def validar_sigilo(cfg: Config) -> None:
    """Falha fechada: em modo sigiloso, recusa LLM fora da máquina/rede privada."""
    if cfg.sigilo == "sigiloso" and not endpoint_local(cfg.llm_url):
        raise PermissionError(f"SIGILO=sigiloso: endpoint externo recusado ({cfg.llm_url}).")


def gravar_env(chave: str, valor: str, env: Path | None = None) -> Path:
    """Grava/troca CHAVE=valor no .env local (cria a partir do .env.example) e aplica no processo. Permissão 600."""
    env = env or RAIZ / ".env"
    if not env.exists():
        exemplo = RAIZ / ".env.example"
        env.write_text(exemplo.read_text(encoding="utf-8") if exemplo.exists() else "", encoding="utf-8")
    linhas = [ln for ln in env.read_text(encoding="utf-8").splitlines() if not ln.strip().startswith(f"{chave}=")]
    linhas.append(f"{chave}={valor}")
    env.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    try:
        env.chmod(0o600)
    except OSError:
        pass
    os.environ[chave] = valor
    return env


CFG = Config()
