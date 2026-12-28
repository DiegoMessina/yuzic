"""ApiFlowRadio: le rotte HTTP sopra ricerca, pianificatore e pipeline.

Le rotte sono tutte `async` così girano nel ciclo di eventi insieme alla pipeline, senza thread:
indice e repository non hanno bisogno di lucchetti. Ogni errore esce come
`{"errore": <codice>, "motivo": <testo>}`; il codice HTTP di ogni errore di dominio sta qui.
"""
from __future__ import annotations

from importlib.metadata import version
from typing import TYPE_CHECKING, Annotated, Protocol

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from flowradio.api.schemi import MAX_ESCLUSI, MAX_N, Brani, Errore, RichiestaPercorso, Stato
from flowradio.dominio.analisi import StatoAnalisi
from flowradio.dominio.errori import (AnalisiInCorso, ArchivioNonDisponibile, BranoSconosciuto, ErroreFlowRadio,
                                      FasciaVuota, NessunSimile, NonAnalizzabile)

if TYPE_CHECKING:
    from flowradio.nucleo.indice import IndiceVettori
    from flowradio.nucleo.percorso import PianificatorePercorso
    from flowradio.nucleo.ricerca import RicercaSimili
    from flowradio.porte.repository import RepositoryAnalisi

# gli errori che non sono qui (es. BranoNonAnalizzato) sono un guasto del servizio: 500
CODICI_HTTP: dict[type[ErroreFlowRadio], int] = {
    BranoSconosciuto: 404,
    NonAnalizzabile: 422,
    FasciaVuota: 422,
    NessunSimile: 422,
    AnalisiInCorso: 503,
    ArchivioNonDisponibile: 503,
}


class Pipeline(Protocol):
    async def anticipa(self, id: str, tempo_max: float) -> None:
        """Ritorna quando l'analisi del brano è salvata; altrimenti BranoSconosciuto,
        NonAnalizzabile o AnalisiInCorso."""
        ...

    def in_coda(self) -> int: ...


def _errore(stato: int, codice: str, motivo: str) -> JSONResponse:
    return JSONResponse(Errore(errore=codice, motivo=motivo).model_dump(), status_code=stato)


def crea_app(repository: RepositoryAnalisi, indice: IndiceVettori, ricerca: RicercaSimili,
             pianificatore: PianificatorePercorso, pipeline: Pipeline, attesa_analisi: float) -> FastAPI:
    app = FastAPI(title="FlowRadio")

    @app.exception_handler(ErroreFlowRadio)
    async def errore_di_dominio(_: Request, e: ErroreFlowRadio) -> JSONResponse:
        return _errore(CODICI_HTTP.get(type(e), 500), e.codice, e.motivo or e.codice)

    @app.exception_handler(RequestValidationError)
    async def parametri_non_validi(_: Request, e: RequestValidationError) -> JSONResponse:
        motivo = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
        return _errore(422, "parametri_non_validi", motivo)

    @app.exception_handler(HTTPException)
    async def rotta_non_valida(_: Request, e: HTTPException) -> JSONResponse:
        # rotta o metodo che non esistono: 404 e 405 di FastAPI, nella stessa forma degli altri
        return _errore(e.status_code, "rotta_non_valida", str(e.detail))

    @app.exception_handler(Exception)
    async def errore_interno(_: Request, e: Exception) -> JSONResponse:
        return _errore(500, "errore_interno", type(e).__name__)

    async def assicura_analizzato(brano: str) -> None:
        if not indice.contiene(brano):
            await pipeline.anticipa(brano, attesa_analisi)

    def con_misure(brano: str, brani: list[str]) -> Brani:
        # sempre rispetto al brano della richiesta, anche nel percorso, dove ogni passo segue il precedente
        partenza = indice.percentile(brano)
        return Brani(brani=brani, somiglianze=[round(s, 4) for s in indice.somiglianze(brano, brani)],
                     differenze_energia=[round(indice.percentile(b) - partenza, 4) for b in brani])

    @app.get("/simili")
    async def simili(brano: Annotated[str, Query(min_length=1)],
                     n: Annotated[int, Query(ge=1, le=MAX_N)] = 20, escludi: str = "") -> Brani:
        ids = [e.strip() for e in escludi.split(",") if e.strip()]
        if len(ids) > MAX_ESCLUSI:   # come il corpo di /percorso: si contano anche i ripetuti
            raise RequestValidationError([{"loc": ("query", "escludi"), "type": "too_long",
                                           "msg": f"al massimo {MAX_ESCLUSI} esclusi"}])
        await assicura_analizzato(brano)
        return con_misure(brano, ricerca.simili(brano, n, frozenset(ids)))

    @app.post("/percorso")
    async def percorso(richiesta: RichiestaPercorso) -> Brani:
        await assicura_analizzato(richiesta.brano)
        return con_misure(richiesta.brano, pianificatore.percorso(
            richiesta.brano, richiesta.direzione, frozenset(richiesta.escludi)))

    @app.get("/stato")
    async def stato() -> Stato:
        analizzati = sum(a.stato is StatoAnalisi.ANALIZZATO for a in repository.tutte())
        return Stato(versione=version("flowradio"), brani_analizzati=analizzati, in_coda=pipeline.in_coda())

    return app
