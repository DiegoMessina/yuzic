"""Tipi condivisi del dominio.

PROVVISORIO: questo file è di Luigi (scheletro). Contiene solo ciò che serve al contratto C4
(BranoCatalogo); quando lo scheletro di Luigi entra in master si tiene la sua versione.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BranoCatalogo:
    id: str
    artista: str
    titolo: str
    durata: float              # secondi
    mbid: str | None           # MusicBrainz ID se presente
    dimensione: int | None     # byte del file, per accorgersi che il file è cambiato
