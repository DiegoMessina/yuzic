"""Tipi condivisi del dominio."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class BranoCatalogo:
    id: str
    artista: str
    titolo: str
    durata: float              # secondi
    mbid: str | None           # MusicBrainz ID se presente
    dimensione: int | None     # byte del file, per accorgersi che il file è cambiato


class Direzione(str, Enum):
    TRANQUILLO = "tranquillo"
    ENERGICO = "energico"


@dataclass(frozen=True)
class Fascia:
    """Fascia di energia in percentili assoluti, estremi inclusi."""
    da: float
    a: float


@dataclass(frozen=True)
class Stime:
    arousal: float
    valenza: float
    p_sad: float
