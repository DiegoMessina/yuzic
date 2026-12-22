"""Punto di composizione: crea adattatori e nucleo, li collega e avvia giro e processo di lavoro.

`uvicorn flowradio.avvio:app` (o `python -m flowradio.avvio`, che ascolta su FLOWRADIO_PORTA).
L'applicazione si compone quando uvicorn chiede `app`, così il modulo resta importabile senza
le variabili FLOWRADIO_*.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from functools import cache, partial

from fastapi import FastAPI

from flowradio.adattatori.essentia import VERSIONE_MODELLO, EstrattoreEssentia
from flowradio.adattatori.estrattore_finto import VERSIONE_FINTA, EstrattoreFinto
from flowradio.adattatori.sqlite import RepositorySqlite
from flowradio.adattatori.subsonic import AdattatoreSubsonic
from flowradio.api.app import crea_app
from flowradio.configurazione import Configurazione, ConfigurazioneNonValida
from flowradio.lavoro.processo import ProcessoDiLavoro
from flowradio.nucleo.indice import IndiceVettori
from flowradio.nucleo.percorso import PianificatorePercorso
from flowradio.nucleo.pipeline.analisi import PipelineAnalisi
from flowradio.nucleo.pipeline.filtri import crea_filtri
from flowradio.nucleo.ricerca import RicercaSimili
from flowradio.porte.catalogo import CatalogoMusicale, SorgenteAudio
from flowradio.porte.estrattore import Filtro
from flowradio.porte.repository import RepositoryAnalisi

log = logging.getLogger(__name__)


def componi(cfg: Configurazione, catalogo: CatalogoMusicale, sorgente: SorgenteAudio,
            repository: RepositoryAnalisi, filtri: Callable[[], Sequence[Filtro]],
            chiudi: Callable[[], Awaitable[None]] | None = None) -> FastAPI:
    """`filtri` parte nel processo di lavoro (vedi ProcessoDiLavoro); `chiudi` si chiama alla
    chiusura, dopo aver fermato la pipeline."""
    indice = IndiceVettori(repository)
    repository.iscrivi(indice)
    pipeline = PipelineAnalisi(catalogo, sorgente, repository, ProcessoDiLavoro(filtri), cfg.temp)
    app = crea_app(repository, indice, RicercaSimili(indice), PianificatorePercorso(indice, cfg.delta, cfg.tau),
                   pipeline, cfg.attesa_analisi)

    @asynccontextmanager
    async def ciclo_di_vita(_: FastAPI) -> AsyncIterator[None]:
        try:
            pipeline.avvia(cfg.giro_minuti)
            yield
        finally:
            try:
                await pipeline.ferma()
            finally:
                if chiudi is not None:
                    await chiudi()

    app.router.lifespan_context = ciclo_di_vita
    return app


def crea_filtri_da(cfg: Configurazione) -> partial[list[Filtro]]:
    """Essentia, o l'estrattore finto se FLOWRADIO_ESTRATTORE=finto (prove senza modelli).

    Solleva ConfigurazioneNonValida se con Essentia manca la cartella dei modelli: meglio non
    partire che salvare analisi finte come vere."""
    if cfg.estrattore == "finto":
        log.warning("FLOWRADIO_ESTRATTORE=finto: le analisi non sono vere")
        return partial(crea_filtri, EstrattoreFinto, VERSIONE_FINTA)
    if not cfg.modelli.is_dir():
        raise ConfigurazioneNonValida(
            f"FLOWRADIO_MODELLI={str(cfg.modelli)!r} non è una cartella: servono i modelli di Essentia "
            "(o FLOWRADIO_ESTRATTORE=finto per le prove)")
    # l'estrattore (e con lui Essentia) nasce solo nel processo di lavoro
    return partial(crea_filtri, partial(EstrattoreEssentia, cfg.modelli), VERSIONE_MODELLO)


def servizio(cfg: Configurazione) -> FastAPI:
    filtri = crea_filtri_da(cfg)    # prima di tutto: se la configurazione non va, non si apre niente
    subsonic = AdattatoreSubsonic(cfg.subsonic_url, cfg.subsonic_utente, cfg.subsonic_password)
    cfg.db.parent.mkdir(parents=True, exist_ok=True)
    return componi(cfg, subsonic, subsonic, RepositorySqlite(cfg.db), filtri, chiudi=subsonic.chiudi)


@cache
def _app() -> FastAPI:
    return servizio(Configurazione.da_ambiente())


def __getattr__(nome: str) -> FastAPI:
    # uvicorn può chiedere `app` più di una volta: il servizio si compone una volta sola
    if nome == "app":
        return _app()
    raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")


if __name__ == "__main__":
    import uvicorn

    configurazione = Configurazione.da_ambiente()
    uvicorn.run(servizio(configurazione), host="0.0.0.0", port=configurazione.porta)
