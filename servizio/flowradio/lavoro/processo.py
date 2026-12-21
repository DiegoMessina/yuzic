"""ProcessoDiLavoro: i filtri 2–4 in un processo separato a priorità bassa.

Le due code (urgente e normale) restano nel processo principale e al processo di lavoro arriva un
lavoro alla volta: così un urgente passa davanti agli altri senza interrompere quello in corso, e
se il processo cade i lavori in attesa non si perdono. Il processo di lavoro non riceve né il
repository né il catalogo, quindi non scrive mai sul database.
"""
from __future__ import annotations

import asyncio
import contextlib
import multiprocessing
import os
from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence
from multiprocessing.connection import Connection, wait
from typing import TYPE_CHECKING, Any

from flowradio.porte.estrattore import Descrittori, ErroreLavoro, Filtro, Lavoro

if TYPE_CHECKING:
    # su Windows Pipe() restituisce PipeConnection: la base comune è _ConnectionBase
    from multiprocessing.connection import _ConnectionBase as Canale

Risultato = Descrittori | ErroreLavoro

# spawn anche su Linux: un fork del processo principale copierebbe il ciclo di eventi e i suoi fili
_contesto = multiprocessing.get_context("spawn")


def _esegui_catena(filtri: Sequence[Filtro], lavoro: Lavoro) -> Risultato:
    dato: Any = lavoro.file
    for filtro in filtri:
        try:
            dato = filtro.elabora(dato)
        except Exception as e:
            return ErroreLavoro(lavoro.id, filtro.nome, str(e) or type(e).__name__)
    try:
        # si converte in tipi semplici qui, così sul canale non passano array NumPy
        return Descrittori(lavoro.id, [float(x) for x in dato["embedding"]],
                           float(dato["arousal"]), float(dato["valenza"]), float(dato["p_sad"]),
                           str(dato["versione_modello"]))
    except Exception as e:     # uscita dell'ultimo filtro non valida: la colpa è sua
        return ErroreLavoro(lavoro.id, filtri[-1].nome, f"uscita non valida: {e!r}")


def _lavora(canale: Connection, crea_filtri: Callable[[], Sequence[Filtro]]) -> None:
    """Corpo del processo di lavoro: un lavoro ricevuto, un risultato restituito."""
    if hasattr(os, "nice"):    # non esiste su Windows, dove girano solo i test
        os.nice(10)
    filtri = crea_filtri()
    while True:
        try:
            lavoro = canale.recv()
        except EOFError:       # il processo principale ha chiuso il canale
            return
        canale.send(_esegui_catena(filtri, lavoro))


class ProcessoDiLavoro:
    """`crea_filtri` si esegue nel processo di lavoro, che parte con spawn: deve essere una
    funzione definita a livello di modulo (o un `functools.partial` di argomenti serializzabili),
    non una lambda o una funzione annidata. `risultati()` va letto da un solo consumatore.
    """

    def __init__(self, crea_filtri: Callable[[], Sequence[Filtro]]) -> None:
        self._crea_filtri = crea_filtri
        self._urgenti: deque[Lavoro] = deque()
        self._normali: deque[Lavoro] = deque()
        self._arrivato = asyncio.Event()
        self._risultati: asyncio.Queue[Risultato] = asyncio.Queue()
        self._processo: multiprocessing.process.BaseProcess | None = None
        self._canale: Canale | None = None
        self._ciclo: asyncio.Task[None] | None = None

    def avvia(self) -> None:
        """Da chiamare dentro il ciclo di eventi."""
        self._avvia_processo()
        self._ciclo = asyncio.get_running_loop().create_task(self._smista())

    def invia(self, lavoro: Lavoro) -> None:
        """Un urgente già in attesa tra i normali passa davanti, non si analizza due volte."""
        if lavoro.urgente:
            self._normali = deque(n for n in self._normali if n.id != lavoro.id)
        (self._urgenti if lavoro.urgente else self._normali).append(lavoro)
        self._arrivato.set()

    async def risultati(self) -> AsyncIterator[Risultato]:
        while True:
            yield await self._risultati.get()

    async def ferma(self) -> None:
        if self._ciclo is not None:
            self._ciclo.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._ciclo
        if self._processo is not None:
            # il processo non tiene stato da salvare: si può terminare anche a metà di un lavoro
            self._processo.terminate()
            await asyncio.get_running_loop().run_in_executor(None, self._processo.join)
        if self._canale is not None:
            self._canale.close()

    def _avvia_processo(self) -> None:
        if self._canale is not None:
            self._canale.close()
        self._canale, figlio = _contesto.Pipe()
        self._processo = _contesto.Process(target=_lavora, args=(figlio, self._crea_filtri),
                                           name="flowradio-lavoro", daemon=True)
        self._processo.start()
        figlio.close()

    async def _smista(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            await self._arrivato.wait()
            lavoro = (self._urgenti or self._normali).popleft()
            if not self._urgenti and not self._normali:
                self._arrivato.clear()
            if self._processo is None or not self._processo.is_alive():
                self._avvia_processo()
            risultato = await loop.run_in_executor(None, self._attendi_risultato, lavoro)
            await self._risultati.put(risultato)

    def _attendi_risultato(self, lavoro: Lavoro) -> Risultato:
        """Gira in un filo a parte: attende il risultato oppure la caduta del processo."""
        assert self._canale is not None and self._processo is not None
        try:
            self._canale.send(lavoro)
            wait([self._canale, self._processo.sentinel])
            if self._canale.poll():
                return self._canale.recv()
        except (OSError, EOFError):
            pass
        self._processo.join()
        # riparte al prossimo lavoro, in _smista
        return ErroreLavoro(lavoro.id, "processo",
                            f"il processo di lavoro è caduto (codice {self._processo.exitcode})")
