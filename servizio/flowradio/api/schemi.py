"""Schemi di richiesta e risposta dell'API HTTP."""
from __future__ import annotations

from pydantic import BaseModel, Field

from flowradio.dominio.tipi import Direzione

MAX_N = 50
MAX_ESCLUSI = 200


class RichiestaPercorso(BaseModel):
    brano: str = Field(min_length=1)
    direzione: Direzione
    escludi: list[str] = Field(default=[], max_length=MAX_ESCLUSI)


class Brani(BaseModel):
    brani: list[str]
    # coseno di ogni brano con quello della richiesta, nello stesso ordine di `brani`
    somiglianze: list[float]
    # quanto ogni brano è più energico (> 0) o più tranquillo (< 0) di quello della richiesta: differenza
    # fra i percentili di energia nella libreria, da −1 a 1, nello stesso ordine di `brani`
    differenze_energia: list[float]


class Stato(BaseModel):
    versione: str
    brani_analizzati: int
    in_coda: int


class Errore(BaseModel):
    errore: str
    motivo: str
