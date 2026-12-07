"""Uma aba por vez (controlada pelo servidor) e desligamento quando o navegador fecha.

Cada aba abre uma conexão permanente (Server-Sent Events) em /api/presenca. A trava fica no servidor, então vale
entre navegadores diferentes e janelas anônimas, não só entre abas do mesmo navegador.
  - A primeira aba conectada é a "dona". Outra aba recebe "ocupado" e só passa a funcionar se a pessoa pedir
    ("Usar nesta aba"): aí a antiga recebe "desativada" e a nova vira dona.
  - Recarregar a página (F5) não conta como outra aba: a página manda o id que tinha antes ("anterior").
  - Sem nenhuma aba conectada por `desligar_apos` segundos, chama `ao_ocioso` (o lançador do Windows encerra o
    servidor). Nunca desliga com um pedido pesado em andamento (ingestão, reindexação): espera ele terminar.

Conexão permanente, e não um "ping" por timer: Chrome e Edge reduzem os timers de abas em segundo plano a uma vez
por minuto, e o app morreria com a janela apenas minimizada.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Callable

PING_S = 15  # comentário SSE periódico: mantém a conexão viva em proxies e antivírus que cortam conexão parada


class Presenca:
    def __init__(self, desligar_apos: float = 0, espera_inicial: float = 120,
                 ocupado: Callable[[], bool] | None = None, ao_ocioso: Callable[[], None] | None = None,
                 relogio: Callable[[], float] = time.monotonic):
        self.desligar_apos = desligar_apos      # 0 = nunca desliga (uso pelo Docker ou em desenvolvimento)
        self.espera_inicial = espera_inicial    # tolerância até a 1ª aba conectar (navegador lento para abrir)
        self.ocupado = ocupado or (lambda: False)
        self.ao_ocioso = ao_ocioso
        self._relogio = relogio
        self._trava = threading.Lock()
        self.dona: str | None = None
        self._filas: dict[str, asyncio.Queue] = {}  # abas conectadas -> avisos para cada uma
        self._ja_conectou = False
        self._sem_aba_desde = relogio()
        self._vigia: threading.Thread | None = None
        self._parar = threading.Event()

    # ------------------------------------------------------------ abas
    def entrar(self, aba: str, anterior: str = "", assumir: bool = False) -> asyncio.Queue | None:
        """Fila de avisos da aba, se ela pode usar o app; None se outra aba está em uso."""
        with self._trava:
            dona_conectada = self.dona in self._filas
            if dona_conectada and self.dona not in (aba, anterior) and not assumir:
                return None
            antiga = self._filas.get(self.dona) if self.dona and self.dona != aba else None
            if antiga is not None:
                antiga.put_nowait("desativada")
            self.dona = aba
            fila = asyncio.Queue()
            self._filas[aba] = fila
            self._ja_conectou = True
            return fila

    def sair(self, aba: str, fila: asyncio.Queue | None = None) -> None:
        """A conexão da aba caiu (aba fechada, recarregada ou desativada)."""
        with self._trava:
            if aba in self._filas and (fila is None or self._filas[aba] is fila):
                del self._filas[aba]
            if not self._filas:
                self._sem_aba_desde = self._relogio()

    def liberar(self, aba: str) -> None:
        """A página avisou que está saindo (pagehide): solta a vaga na hora, sem esperar a conexão cair."""
        with self._trava:
            fila = self._filas.pop(aba, None)
            if fila is not None:
                fila.put_nowait("encerrar")
            if self.dona == aba:
                self.dona = None
            if not self._filas:
                self._sem_aba_desde = self._relogio()

    def pode_usar(self, aba: str) -> bool:
        """Chamada à API vinda de uma aba que não é a dona (desativada) é recusada."""
        with self._trava:
            return self.dona is None or aba == self.dona or self.dona not in self._filas

    def estado(self) -> dict:
        with self._trava:
            return {"app": "corregia", "conectada": self.dona in self._filas, "desligar_apos": self.desligar_apos}

    async def fluxo(self, aba: str, fila: asyncio.Queue):
        """Corpo da resposta SSE da aba dona: "ok", pings e, no fim, "desativada" se outra aba assumir."""
        try:
            yield _evento("ok", {"aba": aba, "desligar_apos": self.desligar_apos})
            while True:
                try:
                    aviso = await asyncio.wait_for(fila.get(), PING_S)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield _evento(aviso, {})
                if aviso in ("desativada", "encerrar"):
                    return
        finally:
            self.sair(aba, fila)

    # ------------------------------------------------------------ desligamento
    def ocioso(self) -> bool:
        with self._trava:
            if self._filas or self.desligar_apos <= 0:
                return False
            limite = self.desligar_apos if self._ja_conectou else max(self.espera_inicial, self.desligar_apos)
            parado = self._relogio() - self._sem_aba_desde
        return parado >= limite and not self.ocupado()

    def iniciar_vigia(self, intervalo: float = 1.0) -> None:
        if self.desligar_apos <= 0 or self._vigia:
            return

        def vigiar():
            while not self._parar.wait(intervalo):
                if self.ocioso():
                    if self.ao_ocioso:
                        self.ao_ocioso()
                    return

        self._vigia = threading.Thread(target=vigiar, name="presenca", daemon=True)
        self._vigia.start()

    def parar_vigia(self) -> None:
        self._parar.set()


def _evento(nome: str, dados: dict) -> str:
    return f"event: {nome}\ndata: {json.dumps(dados)}\n\n"
