"""Analisi di un brano, come la salva il repository."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

TOLLERANZA_DURATA = 1.0   # secondi, per riconoscere un'orfana ricomparsa con un altro ID


class StatoAnalisi(str, Enum):
    ANALIZZATO = "analizzato"
    NON_ANALIZZABILE = "non_analizzabile"
    ORFANO = "orfano"              # sparito dal catalogo; resta 30 giorni per la riconciliazione


@dataclass
class AnalisiBrano:
    id: str
    artista: str
    titolo: str
    durata: float                  # secondi
    mbid: str | None
    dimensione: int | None         # byte del file analizzato
    embedding: np.ndarray | None   # (200,) float32, non normalizzato
    arousal: float | None
    valenza: float | None
    p_sad: float | None
    versione_modello: str          # es. "msd-musicnn-1+deam-2+mood_sad-1"
    stato: StatoAnalisi
    filtro_fallito: str | None     # solo per i non analizzabili
    motivo: str | None
    analizzata_il: datetime
    orfana_dal: datetime | None
