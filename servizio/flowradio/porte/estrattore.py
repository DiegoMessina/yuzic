"""Processo di lavoro e filtri 2–4.

I messaggi passano tra processo principale e processo di lavoro: contengono solo tipi semplici
serializzabili, mai oggetti del dominio.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    import numpy as np

    from flowradio.dominio.tipi import Stime


@dataclass
class Lavoro:
    id: str
    file: str               # già scaricato dal filtro 1
    urgente: bool           # passa davanti agli altri, senza interrompere quello in corso


@dataclass
class Descrittori:
    id: str
    embedding: list[float]  # 200 valori float32, non normalizzato
    arousal: float
    valenza: float
    p_sad: float
    versione_modello: str


@dataclass
class ErroreLavoro:
    id: str
    filtro: str             # decodifica | estrai | stima | processo
    motivo: str


class EstrattoreDescrittori(Protocol):
    def decodifica(self, file: str) -> np.ndarray:
        """60 s centrali, mono 16 kHz."""
        ...

    def estrai(self, audio: np.ndarray) -> np.ndarray:
        """Embedding di forma (200,)."""
        ...

    def stima(self, embedding: np.ndarray) -> Stime: ...


class Filtro(Protocol):
    """Un passo della catena dei filtri 2–4, eseguita in fila nel processo di lavoro.

    Il primo filtro riceve il percorso del file, ognuno riceve l'uscita del precedente e l'ultimo
    restituisce un dizionario con i campi di `Descrittori` tranne `id`.
    """
    nome: str               # decodifica | estrai | stima: finisce in ErroreLavoro.filtro

    def elabora(self, ingresso: Any) -> Any: ...
