"""Filtri 2–4 della pipeline (Decodifica, Estrai, Stima), eseguiti in fila nel processo di lavoro.

Il processo di lavoro parte con spawn: chi compone il servizio gli passa
`functools.partial(crea_filtri, ClasseEstrattore, versione_modello)`, e l'estrattore nasce solo
nel processo di lavoro, dove si caricano i modelli.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flowradio.porte.estrattore import EstrattoreDescrittori, Filtro


@dataclass
class Passo:
    nome: str
    elabora: Callable[[Any], Any]


def crea_filtri(crea_estrattore: Callable[[], EstrattoreDescrittori], versione_modello: str) -> list[Filtro]:
    estrattore = crea_estrattore()

    def stima(embedding: Any) -> dict[str, Any]:
        s = estrattore.stima(embedding)
        return {"embedding": embedding, "arousal": s.arousal, "valenza": s.valenza, "p_sad": s.p_sad,
                "versione_modello": versione_modello}

    return [Passo("decodifica", estrattore.decodifica), Passo("estrai", estrattore.estrai), Passo("stima", stima)]
