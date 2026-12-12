"""Abre o CorregIA instalado no Windows (é o que o atalho da área de trabalho chama, com pythonw.exe, sem console).

1. Se o CorregIA já está rodando: abre a janela (ou avisa que ela já está aberta: uma por vez).
2. Senão: sobe o Ollama (se não estiver no ar), o servidor web e abre o navegador em modo aplicativo
   (Edge --app: janela própria, sem abas nem barra de endereço).
3. Fechada a janela, o servidor se encerra em 30 s (DESLIGAR_SEM_ABA, app/presenca.py) e desliga o Ollama,
   se foi este lançador que o ligou.

Mensagens vão para <instalação>/logs/corregia.log; erros aparecem numa caixa de diálogo.
Layout da instalação (feito por instalador/Instalar_CorregIA.bat): %LOCALAPPDATA%/CorregIA/
    programa/      este repositório (código, .venv, data_corr, index_corr)
    ollama/        Ollama portátil (se a máquina não tinha um)      modelos/   modelos desse Ollama
    cache/hf/      reranker                                          logs/      registros
    estado.json    o que o instalador fez (versão, modelo, onde está o Ollama)
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]   # programa/
BASE = RAIZ.parent                           # %LOCALAPPDATA%/CorregIA
WINDOWS = sys.platform == "win32"
SEM_JANELA = 0x08000000 if WINDOWS else 0    # CREATE_NO_WINDOW
OLLAMA = "http://127.0.0.1:11434"
_MUTEX = None  # handle do mutex: fica aberto enquanto o lançador roda


def ler_estado() -> dict:
    try:
        return json.loads((BASE / "estado.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def preparar_log() -> None:
    """pythonw não tem console (sys.stdout é None): tudo vai para o arquivo de log."""
    pasta = BASE / "logs"
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / "corregia.log"
        if arq.exists() and arq.stat().st_size > 5_000_000:
            arq.replace(pasta / "corregia.log.1")
        f = open(arq, "a", encoding="utf-8", buffering=1)
    except OSError:
        f = open(os.devnull, "w")
    if sys.stdout is None or WINDOWS:
        sys.stdout = sys.stderr = f
    print(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} iniciando", flush=True)


def mensagem(texto: str, erro: bool = False) -> None:
    print(("ERRO: " if erro else "") + texto, flush=True)
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, texto, "CorregIA", 0x10 if erro else 0x40)


def ler_json(url: str, tempo: float = 2) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=tempo) as r:
            return json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def porta_ocupada(porta: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", porta)) == 0


def outra_instancia() -> bool:
    """Mutex nomeado do Windows: dois cliques seguidos no atalho não sobem dois servidores."""
    if not WINDOWS:
        return False
    import ctypes
    global _MUTEX
    k = ctypes.windll.kernel32
    _MUTEX = k.CreateMutexW(None, False, "Local\\CorregIA-lancador")
    return k.GetLastError() == 183  # ERROR_ALREADY_EXISTS


# ---------------------------------------------------------------- Ollama
def achar_ollama(estado: dict) -> str | None:
    candidatos = [estado.get("ollama_exe"), str(BASE / "ollama" / "ollama.exe"), shutil.which("ollama"),
                  os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")]
    return next((c for c in candidatos if c and Path(c).is_file()), None)


def subir_ollama(estado: dict) -> subprocess.Popen | None:
    if ler_json(OLLAMA + "/api/version"):
        return None  # já no ar (o app do Ollama da máquina, por exemplo): não é nosso, não desligamos
    exe = achar_ollama(estado)
    if not exe:
        print("Ollama não encontrado: o CorregIA abre sem o modelo de linguagem", flush=True)
        return None
    env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434", OLLAMA_MAX_LOADED_MODELS="2", OLLAMA_NUM_PARALLEL="1")
    if estado.get("ollama_modelos"):
        env["OLLAMA_MODELS"] = estado["ollama_modelos"]
    log = open(BASE / "logs" / "ollama.log", "a", encoding="utf-8") if (BASE / "logs").is_dir() else subprocess.DEVNULL
    proc = subprocess.Popen([exe, "serve"], env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=SEM_JANELA)
    for _ in range(60):
        if ler_json(OLLAMA + "/api/version"):
            break
        if proc.poll() is not None:
            print(f"o Ollama saiu com código {proc.returncode} (veja logs/ollama.log)", flush=True)
            return None
        time.sleep(0.5)
    return proc


def parar(proc: subprocess.Popen | None) -> None:
    if not proc or proc.poll() is not None:
        return
    if WINDOWS:  # /T: o Ollama abre processos filhos (um por modelo carregado)
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=SEM_JANELA)
    else:
        proc.terminate()


# ---------------------------------------------------------------- navegador
def achar_navegador() -> str | None:
    if not WINDOWS:
        return None
    pastas = [os.environ.get(v, "") for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    nomes = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"]
    return next((str(Path(p) / n) for n in nomes for p in pastas if p and (Path(p) / n).is_file()), None)


def abrir_janela(url: str) -> None:
    exe = achar_navegador()
    if exe:  # modo aplicativo: janela própria do CorregIA, sem abas
        subprocess.Popen([exe, f"--app={url}", "--new-window"], creationflags=SEM_JANELA)
    else:
        webbrowser.open(url)


def abrir_quando_pronto(url: str) -> None:
    for _ in range(240):  # até 2 min (primeira abertura depois de ligar a máquina pode ser lenta)
        if ler_json(url + "/api/presenca/estado", 1):
            abrir_janela(url)
            return
        time.sleep(0.5)
    mensagem("O CorregIA demorou demais para abrir. Veja o arquivo logs\\corregia.log na pasta de instalação.", erro=True)


# ---------------------------------------------------------------- início
def main() -> int:
    preparar_log()
    estado = ler_estado()
    porta = int(estado.get("porta") or 7861)
    url = f"http://127.0.0.1:{porta}"

    no_ar = ler_json(url + "/api/presenca/estado")
    if no_ar and no_ar.get("app") == "corregia":
        if no_ar.get("conectada"):
            mensagem("O CorregIA já está aberto em outra janela. Ele funciona em uma janela por vez.")
        else:
            abrir_janela(url)
        return 0
    if outra_instancia():
        mensagem("O CorregIA já está abrindo. Aguarde a janela aparecer.")
        return 0
    if porta_ocupada(porta):
        mensagem(f"Outro programa está usando a porta {porta}. Feche-o e abra o CorregIA de novo.", erro=True)
        return 1

    os.environ.setdefault("DESLIGAR_SEM_ABA", str(estado.get("desligar_apos", 30)))
    os.environ.setdefault("WEB_HOST", "127.0.0.1")
    os.environ.setdefault("LLM_BASE_URL", OLLAMA)
    # confere a Base da CGU ao abrir, no máximo a cada N dias (estado.json "atualizar_base_dias"; 0 desliga)
    os.environ.setdefault("ATUALIZAR_BASE_DIAS", str(estado.get("atualizar_base_dias", 7)))
    if (BASE / "cache" / "hf").is_dir():
        os.environ.setdefault("HF_HOME", str(BASE / "cache" / "hf"))
    if estado.get("reranker_ok"):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")   # já baixado: não consulta o Hugging Face (travava)
    elif estado:
        os.environ.setdefault("RAG_RERANKER", "")      # não baixou na instalação: busca sem reordenar
    os.chdir(RAIZ)

    ollama = subir_ollama(estado)
    try:
        sys.path.insert(0, str(RAIZ / "app"))
        import web_app
        threading.Thread(target=abrir_quando_pronto, args=(url,), daemon=True).start()
        web_app.servir("127.0.0.1", porta)
        print("encerrado: nenhuma janela aberta", flush=True)
        return 0
    except SystemExit as e:
        if e.code not in (0, None):
            mensagem(f"O CorregIA não conseguiu iniciar: {e.code}", erro=True)
        return 1
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        mensagem(f"O CorregIA não conseguiu iniciar ({type(e).__name__}: {e}).\nVeja logs\\corregia.log.", erro=True)
        return 1
    finally:
        parar(ollama)


if __name__ == "__main__":
    sys.exit(main())
