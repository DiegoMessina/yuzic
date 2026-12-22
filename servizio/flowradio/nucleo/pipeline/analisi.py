"""PipelineAnalisi: giro sul catalogo, orfani, analisi immediata e filtri 1 e 5.

Tutto gira nel ciclo di eventi. La coda vera è qui: si scarica un brano alla volta e al processo
di lavoro arriva un lavoro alla volta, così un urgente passa davanti agli altri senza interrompere
quello in corso. Chi attende un brano con `anticipa` lo rende urgente.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import shutil
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import (AnalisiInCorso, BranoNonTrovato, BranoSconosciuto, ErroreFlowRadio,
                                      NonAnalizzabile, ServerNonRaggiungibile)
from flowradio.porte.estrattore import Descrittori, Lavoro

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from flowradio.dominio.tipi import BranoCatalogo
    from flowradio.lavoro.processo import ProcessoDiLavoro
    from flowradio.porte.catalogo import CatalogoMusicale, SorgenteAudio
    from flowradio.porte.estrattore import ErroreLavoro
    from flowradio.porte.repository import RepositoryAnalisi

GIORNI_ORFANE = 30

log = logging.getLogger(__name__)


def _adesso() -> datetime:
    return datetime.now(timezone.utc)


def _ritira_errore(futuro: asyncio.Future[None]) -> None:
    """Chi attendeva può essere già andato via (tempo scaduto): l'errore non resta orfano."""
    if not futuro.cancelled():
        futuro.exception()


class PipelineAnalisi:
    def __init__(self, catalogo: CatalogoMusicale, sorgente: SorgenteAudio, repository: RepositoryAnalisi,
                 processo: ProcessoDiLavoro, temp: Path, adesso: Callable[[], datetime] = _adesso) -> None:
        self._catalogo = catalogo
        self._sorgente = sorgente
        self._repository = repository
        self._processo = processo
        self._temp = temp
        self._adesso = adesso
        self._brani: dict[str, BranoCatalogo] = {}     # in coda o in corso
        self._urgenti: deque[str] = deque()
        self._normali: deque[str] = deque()
        self._arrivato = asyncio.Event()
        self._attese: dict[str, asyncio.Future[None]] = {}
        self._caduti: set[str] = set()                  # già ritentati una volta dopo una caduta
        self._risultati: AsyncIterator[Descrittori | ErroreLavoro] | None = None
        self._compiti: list[asyncio.Task[None]] = []

    def avvia(self, giro_minuti: float | None = None) -> None:
        """Da chiamare dentro il ciclo di eventi. Svuota la cartella temporanea dai file rimasti da
        un crash del servizio; con `giro_minuti` fa subito il primo giro e poi uno a ogni intervallo."""
        self._temp.mkdir(parents=True, exist_ok=True)
        for f in self._temp.iterdir():
            if f.is_dir():
                shutil.rmtree(f)
            else:
                f.unlink()
        self._processo.avvia()
        self._risultati = aiter(self._processo.risultati())
        loop = asyncio.get_running_loop()
        self._compiti.append(loop.create_task(self._lavora()))
        if giro_minuti is not None:
            self._compiti.append(loop.create_task(self._ripeti_giri(giro_minuti * 60)))

    async def ferma(self) -> None:
        # prima il processo: il file in analisi resta aperto finché il processo vive
        await self._processo.ferma()
        for compito in self._compiti:
            compito.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await compito

    def in_coda(self) -> int:
        """Brani ancora da analizzare, compreso quello in corso."""
        return len(self._brani)

    async def giro(self) -> None:
        """Catalogo − analisi note → coda normale; spariti → orfani. Se il server non risponde
        il giro salta."""
        try:
            catalogo = await self._catalogo.elenca_brani()
        except ServerNonRaggiungibile as e:
            log.warning("giro saltato: %s", e)
            return
        adesso = self._adesso()
        analisi = {a.id: a for a in self._repository.tutte()}
        presenti = {b.id for b in catalogo}
        for a in analisi.values():
            if a.id in presenti:
                continue
            if a.stato is not StatoAnalisi.ORFANO:
                self._repository.salva(replace(a, stato=StatoAnalisi.ORFANO, orfana_dal=adesso))
            elif a.orfana_dal is not None and adesso - a.orfana_dal > timedelta(days=GIORNI_ORFANE):
                self._repository.rimuovi(a.id)
        # dopo gli orfani: un brano spostato in questo giro ritrova l'analisi del vecchio ID
        for b in catalogo:
            if b.id in self._brani:     # già in coda: l'analisi in arrivo vince
                continue
            nota = analisi.get(b.id)
            if nota is None:
                # un'orfana il cui ID è tornato nel catalogo resta a quell'ID
                orfane = [o for o in self._repository.trova_orfane(b.artista, b.titolo, b.durata)
                          if o.id not in presenti]
                if orfane:
                    self._riprendi(orfane[0], b)
                    self._repository.rimuovi(orfane[0].id)
                else:
                    self._accoda(b, urgente=False)
            elif nota.stato is StatoAnalisi.ORFANO:
                self._riprendi(nota, b)
            elif nota.stato is StatoAnalisi.NON_ANALIZZABILE and nota.dimensione != b.dimensione:
                self._accoda(b, urgente=False)

    async def anticipa(self, id: str, tempo_max: float = 10.0) -> None:
        """Ritorna quando l'analisi è salvata. Solleva BranoSconosciuto, NonAnalizzabile (subito se
        già fallito) o AnalisiInCorso allo scadere di `tempo_max` (l'analisi continua)."""
        nota = self._repository.trova(id)
        if nota is not None and nota.stato is StatoAnalisi.ANALIZZATO:
            return
        if nota is not None and nota.stato is StatoAnalisi.NON_ANALIZZABILE and id not in self._brani:
            raise NonAnalizzabile(f"{nota.filtro_fallito}: {nota.motivo}")
        brano = self._brani.get(id) or await self._catalogo.dettaglio(id)
        if brano is None:
            raise BranoSconosciuto(f"il catalogo non conosce il brano {id}")
        futuro = self._attese.get(id)
        if futuro is None:
            futuro = self._attese[id] = asyncio.get_running_loop().create_future()
            futuro.add_done_callback(_ritira_errore)
        self._accoda(brano, urgente=True)
        try:
            await asyncio.wait_for(asyncio.shield(futuro), tempo_max)
        except TimeoutError:
            raise AnalisiInCorso(f"analisi di {id} non finita in {tempo_max:g} s") from None

    def _accoda(self, brano: BranoCatalogo, urgente: bool) -> None:
        if brano.id not in self._brani:
            self._brani[brano.id] = brano
            (self._urgenti if urgente else self._normali).append(brano.id)
            self._arrivato.set()
        elif urgente and brano.id in self._normali:
            self._normali.remove(brano.id)
            self._urgenti.append(brano.id)

    def _riprendi(self, orfana: AnalisiBrano, brano: BranoCatalogo) -> None:
        """L'analisi orfana torna valida per `brano`, senza analizzarlo di nuovo. Resta la dimensione
        del file analizzato: se il file nuovo è diverso, un non analizzabile si riprova al giro dopo."""
        stato = StatoAnalisi.ANALIZZATO if orfana.embedding is not None else StatoAnalisi.NON_ANALIZZABILE
        self._repository.salva(replace(orfana, id=brano.id, artista=brano.artista, titolo=brano.titolo,
                                       durata=brano.durata, mbid=brano.mbid, stato=stato, orfana_dal=None))

    async def _ripeti_giri(self, secondi: float) -> None:
        while True:
            try:
                await self.giro()
            except ErroreFlowRadio as e:
                log.warning("giro interrotto: %s", e)
            await asyncio.sleep(secondi)

    async def _lavora(self) -> None:
        while True:
            await self._arrivato.wait()
            id = (self._urgenti or self._normali).popleft()
            if not self._urgenti and not self._normali:
                self._arrivato.clear()
            brano = self._brani[id]
            errore: Exception | None = None
            try:
                finito = await self._analizza(brano)
            except Exception as e:   # va a chi attende; il ciclo passa al brano dopo
                finito, errore = True, e
                log.warning("%s non analizzato: %s", id, e, exc_info=not isinstance(e, ErroreFlowRadio))
            del self._brani[id]
            if not finito:
                self._accoda(brano, urgente=id in self._attese)
                continue
            futuro = self._attese.pop(id, None)
            if futuro is not None and not futuro.done():
                if errore is None:
                    futuro.set_result(None)
                else:
                    futuro.set_exception(errore)

    async def _analizza(self, brano: BranoCatalogo) -> bool:
        """Filtri 1–5 su un brano. False se il processo è caduto per la prima volta e il brano va
        rimesso in coda; solleva l'errore da restituire a chi attende."""
        assert self._risultati is not None
        try:
            file = await self._sorgente.scarica(brano.id, self._temp)     # filtro 1
        except BranoNonTrovato as e:    # sparito dopo l'accodamento: il prossimo giro lo fa orfano
            raise BranoSconosciuto(e.motivo) from e
        try:
            self._processo.invia(Lavoro(brano.id, str(file), urgente=brano.id in self._attese))
            risultato = await anext(self._risultati)                       # filtri 2–4
        finally:
            file.unlink(missing_ok=True)
        # filtro 5
        if isinstance(risultato, Descrittori):
            self._caduti.discard(brano.id)
            self._repository.salva(self._analisi(
                brano, StatoAnalisi.ANALIZZATO, embedding=np.asarray(risultato.embedding, dtype=np.float32),
                arousal=risultato.arousal, valenza=risultato.valenza, p_sad=risultato.p_sad,
                versione_modello=risultato.versione_modello))
            return True
        if risultato.filtro == "processo" and brano.id not in self._caduti:
            self._caduti.add(brano.id)
            return False
        self._caduti.discard(brano.id)
        self._repository.salva(self._analisi(brano, StatoAnalisi.NON_ANALIZZABILE,
                                             filtro_fallito=risultato.filtro, motivo=risultato.motivo))
        raise NonAnalizzabile(f"{risultato.filtro}: {risultato.motivo}")

    def _analisi(self, brano: BranoCatalogo, stato: StatoAnalisi, **campi: Any) -> AnalisiBrano:
        """Analisi di `brano` salvata adesso; i campi non dati restano vuoti."""
        vuota = AnalisiBrano(
            id=brano.id, artista=brano.artista, titolo=brano.titolo, durata=brano.durata, mbid=brano.mbid,
            dimensione=brano.dimensione, embedding=None, arousal=None, valenza=None, p_sad=None,
            versione_modello="", stato=stato, filtro_fallito=None, motivo=None,
            analizzata_il=self._adesso(), orfana_dal=None)
        return replace(vuota, **campi)
