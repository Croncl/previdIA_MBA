"""Etapas 1-2 (carregar o LLM e parâmetros de geração): cliente da API NATIVA do Ollama.

No template da disciplina o Phi-3 era carregado com transformers (pesos em fp16/fp32 no processo Python).
Aqui o modelo roda no servidor Ollama (GGUF quantizado, llama.cpp): menos RAM, mesma API para qualquer
modelo, troca de modelo por variável de ambiente, e o notebook/Gradio só fazem requisições HTTP.

Parâmetros de geração expostos (options do Ollama):
  temperature  aleatoriedade (0 = determinístico; RAG usa 0-0.2)
  top_p/top_k  amostragem por núcleo / pelos k tokens mais prováveis
  num_predict  teto de tokens gerados (resposta curta = menos alucinação e menos latência)
  repeat_penalty  penaliza repetição
  num_ctx      janela de contexto (o padrão do Ollama é pequeno: truncaria o prompt de RAG em silêncio)
  seed         reprodutibilidade
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

import requests

from .config import CFG, validar_sigilo


@dataclass
class Geracao:
    texto: str
    modelo: str
    segundos: float
    tokens_prompt: int = 0
    tokens_saida: int = 0
    tok_s: float = 0.0
    fim: str = ""
    pensamento: str = ""
    bruto: dict = field(default_factory=dict, repr=False)


def memoria_disponivel_gb() -> float:
    """MemAvailable do Linux, em GB (0 se não der para ler)."""
    try:
        for ln in open("/proc/meminfo", encoding="utf-8"):
            if ln.startswith("MemAvailable:"):
                return int(ln.split()[1]) / 1e6
    except OSError:
        pass
    return 0.0


class LLMLocal:
    def __init__(self, modelo: str | None = None, url: str | None = None, **opcoes):
        validar_sigilo(CFG)
        self.modelo = modelo or CFG.llm_modelo
        self.url = (url or CFG.llm_url).rstrip("/").removesuffix("/v1")
        self.opcoes = {"temperature": CFG.llm_temperatura, "num_ctx": CFG.llm_num_ctx,
                       "num_predict": CFG.llm_max_tokens, "seed": 42, **opcoes}
        self.pensar: bool | None = None        # None = LLM_PENSAR do .env; chat(pensar=...) prevalece

    # ---------------------------------------------------------------- servidor
    def disponivel(self) -> bool:
        try:
            return requests.get(f"{self.url}/api/version", timeout=3).ok
        except requests.RequestException:
            return False

    # ---------------------------------------------------------------- memória (GPU integrada: a RAM é a VRAM)
    def carregados(self) -> list[str]:
        try:
            r = requests.get(f"{self.url}/api/ps", timeout=10)
            return [m["name"] for m in r.json().get("models", [])] if r.ok else []
        except requests.RequestException:
            return []

    def descarregar(self, modelo: str | None = None) -> None:
        """Tira o modelo da memória agora (keep_alive=0)."""
        try:
            requests.post(f"{self.url}/api/generate", json={"model": modelo or self.modelo, "keep_alive": 0},
                          timeout=60)
        except requests.RequestException:
            pass

    def descarregar_todos(self) -> list[str]:
        nomes = self.carregados()
        for n in nomes:
            self.descarregar(n)
        return nomes

    def tamanho_gb(self) -> float:
        try:
            return next((m["gb"] for m in self.modelos() if m["nome"] == self.modelo), 0.0)
        except requests.RequestException:
            return 0.0

    def proteger_memoria(self, margem_gb: float | None = None) -> str:
        """GPU integrada fixa os pesos na RAM (GTT, não recuperável): se o modelo não couber com folga na memória
        disponível, roda na CPU (pesos mapeados do disco, recuperáveis) em vez de deixar o OOM killer fechar
        janelas (DIARIO M20). Devolve o aviso (vazio = coube)."""
        margem = CFG.margem_memoria_gb if margem_gb is None else margem_gb
        disp, tam = memoria_disponivel_gb(), self.tamanho_gb()
        if tam and disp and tam + margem > disp:
            # CPU + mmap: os pesos ficam como cache do arquivo (recuperável). Só num_gpu=0 NÃO basta: o Ollama
            # carregava tudo em memória anônima e a disponível caiu a 5 GB; com use_mmap ficou em 16 GB (M20).
            self.opcoes.update(num_gpu=0, use_mmap=True)
            return (f"{self.modelo}: {tam:.1f} GB + folga de {margem:.0f} GB > {disp:.1f} GB disponíveis -> "
                    "roda na CPU com mmap (pesos recuperáveis) para não esgotar a memória")
        return ""

    def modelos(self) -> list[dict]:
        r = requests.get(f"{self.url}/api/tags", timeout=10)
        r.raise_for_status()
        return [{"nome": m["name"], "gb": round(m["size"] / 1e9, 1),
                 "parametros": m.get("details", {}).get("parameter_size"),
                 "quant": m.get("details", {}).get("quantization_level"),
                 "familia": m.get("details", {}).get("family", "")} for m in r.json().get("models", [])]

    @staticmethod
    def eh_embedding(m: dict) -> bool:
        """Modelo só de embedding (bge-m3, nomic-embed...): não gera texto, fica fora da escolha de LLM."""
        return "embed" in m["nome"] or m.get("familia", "") in ("bert", "nomic-bert", "xlm-roberta")

    def info(self, modelo: str | None = None) -> dict:
        """Capacidades (tools, thinking, vision), contexto máximo e arquitetura (inclui MoE: expert_count)."""
        r = requests.post(f"{self.url}/api/show", json={"model": modelo or self.modelo}, timeout=30)
        r.raise_for_status()
        d = r.json()
        mi = d.get("model_info", {})
        arq = mi.get("general.architecture", "")
        return {"modelo": modelo or self.modelo, "capacidades": d.get("capabilities", []),
                "arquitetura": arq, "parametros": d.get("details", {}).get("parameter_size"),
                "quantizacao": d.get("details", {}).get("quantization_level"),
                "contexto_max": mi.get(f"{arq}.context_length"),
                "especialistas_moe": mi.get(f"{arq}.expert_count"),
                "especialistas_ativos": mi.get(f"{arq}.expert_used_count")}

    def baixar(self, modelo: str) -> None:
        with requests.post(f"{self.url}/api/pull", json={"model": modelo}, stream=True, timeout=None) as r:
            for ln in r.iter_lines():
                if ln:
                    st = json.loads(ln).get("status", "")
                    if "pulling" not in st:
                        print(st)

    # ---------------------------------------------------------------- geração
    def chat(self, mensagens: list[dict], formato: str | dict | None = None, pensar: bool | None = None,
             ferramentas: list | None = None, **opcoes) -> Geracao:
        corpo = {"model": self.modelo, "messages": mensagens, "stream": False,
                 "options": {**self.opcoes, **opcoes}, "keep_alive": "15m"}
        if formato:
            corpo["format"] = formato          # "json" ou JSON Schema (saída estruturada)
        if ferramentas:
            corpo["tools"] = ferramentas
        if pensar is None:
            pensar = CFG.llm_pensar if self.pensar is None else self.pensar
        corpo["think"] = pensar                # modelos com raciocínio: desligado = mais rápido no RAG
        t0 = time.time()
        r = requests.post(f"{self.url}/api/chat", json=corpo, timeout=600)
        if r.status_code == 400 and "think" in r.text:  # modelo sem suporte a think
            corpo.pop("think")
            r = requests.post(f"{self.url}/api/chat", json=corpo, timeout=600)
        for tentativa in (1, 2):  # 5xx esporádico do Ollama (ex.: falha ao reaproveitar o cache do prompt)
            if r.status_code < 500:
                break
            print(f"  ↻ Ollama {r.status_code} ({r.text[:150]}); nova tentativa {tentativa}/2")
            time.sleep(3)
            r = requests.post(f"{self.url}/api/chat", json=corpo, timeout=600)
        r.raise_for_status()
        d = r.json()
        seg = time.time() - t0
        msg = d.get("message", {})
        ev, dur = d.get("eval_count", 0), d.get("eval_duration", 0) or 1
        return Geracao(texto=(msg.get("content") or "").strip(), modelo=self.modelo, segundos=round(seg, 2),
                       tokens_prompt=d.get("prompt_eval_count", 0), tokens_saida=ev,
                       tok_s=round(ev / (dur / 1e9), 1), fim=d.get("done_reason", ""),
                       pensamento=msg.get("thinking", "") or "", bruto=d)

    def gerar(self, prompt: str, sistema: str | None = None, **kw) -> Geracao:
        msgs = ([{"role": "system", "content": sistema}] if sistema else []) + [{"role": "user", "content": prompt}]
        return self.chat(msgs, **kw)


def benchmark_parametros(llm: LLMLocal, prompt: str, grade: list[dict], repeticoes: int = 2) -> list[dict]:
    """Mesma pergunta, várias configurações: mostra o efeito de temperature/top_p/num_predict."""
    linhas = []
    for op in grade:
        saidas = [llm.gerar(prompt, **op) for _ in range(repeticoes)]
        linhas.append({**op, "segundos": round(sum(s.segundos for s in saidas) / repeticoes, 2),
                       "tok_s": saidas[-1].tok_s, "tokens": saidas[-1].tokens_saida,
                       "iguais": len({s.texto for s in saidas}) == 1, "exemplo": saidas[0].texto[:200]})
    return linhas
