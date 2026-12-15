"""Porte verso il server musicale (contratto C4: Paolo realizza, Diego usa).

PROVVISORIO: file di Luigi (scheletro); le firme sono quelle della bozza C4.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from flowradio.dominio.tipi import BranoCatalogo


class CatalogoMusicale(Protocol):
    async def elenca_brani(self) -> list[BranoCatalogo]:
        """Tutto il catalogo. Solleva ServerNonRaggiungibile."""
        ...

    async def dettaglio(self, id: str) -> BranoCatalogo | None:
        """None se l'ID non esiste più. Solleva ServerNonRaggiungibile."""
        ...


class SorgenteAudio(Protocol):
    async def scarica(self, id: str, cartella: Path) -> Path:
        """Scarica il file originale (non transcodificato) in `cartella` e ne restituisce il
        percorso. Solleva BranoNonTrovato o ServerNonRaggiungibile."""
        ...
