"""RicercaSimili: i brani più vicini per suono a un brano seme."""
from __future__ import annotations

from typing import TYPE_CHECKING

from flowradio.dominio.errori import NessunSimile

if TYPE_CHECKING:
    from flowradio.nucleo.indice import IndiceVettori


class RicercaSimili:
    def __init__(self, indice: IndiceVettori) -> None:
        self._indice = indice

    def simili(self, seme: str, n: int, escludi: frozenset[str] = frozenset()) -> list[str]:
        """Fino a n ID nell'ordine dell'indice; NessunSimile se non resta nessun candidato,
        BranoNonAnalizzato se il seme non è nell'indice."""
        brani = self._indice.vicini(seme, n, escludi=escludi)
        if not brani:
            raise NessunSimile(f"nessun brano simile a {seme} oltre agli esclusi")
        return brani
