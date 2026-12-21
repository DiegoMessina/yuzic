"""Soglia di tristezza: «più tranquillo» non deve portare verso brani più tristi."""
from __future__ import annotations

from flowradio.dominio.tipi import Direzione


def soglia_tristezza(p_sad_partenza: float, direzione: Direzione,
                     tau: float) -> float | None:
    """p_sad massimo ammesso nei passi del percorso; None se non c'è limite."""
    if direzione is Direzione.TRANQUILLO:
        return p_sad_partenza + tau
    return None
