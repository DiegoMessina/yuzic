"""PianificatorePercorso: tre passi graduali di energia, poi i brani simili al terzo."""
from __future__ import annotations

from typing import TYPE_CHECKING

from flowradio.dominio.errori import FasciaVuota
from flowradio.dominio.tipi import Direzione, Fascia
from flowradio.nucleo.tristezza import soglia_tristezza

if TYPE_CHECKING:
    from flowradio.nucleo.indice import IndiceVettori

PASSI = 3
SIMILI = 17


class PianificatorePercorso:
    def __init__(self, indice: IndiceVettori, delta: float, tau: float) -> None:
        self._indice = indice
        self._delta = delta
        self._tau = tau

    def percorso(self, s0: str, direzione: Direzione, escludi: frozenset[str] = frozenset()) -> list[str]:
        """I PASSI passi verso `direzione` (ognuno il più simile al precedente nella sua fascia) e fino a
        SIMILI brani simili all'ultimo; FasciaVuota se un passo non trova candidati neanche allargando,
        BranoNonAnalizzato se s0 non è nell'indice."""
        # il limite vale per tutti i passi ed è sempre quello della partenza
        p_max = soglia_tristezza(self._indice.p_sad(s0), direzione, self._tau)
        esclusi = escludi | {s0}
        passi: list[str] = []
        precedente = s0
        for _ in range(PASSI):
            precedente = self._passo(precedente, direzione, esclusi, p_max)
            passi.append(precedente)
            esclusi |= {precedente}
        # meno simili del previsto, o nessuno, non è un errore: i passi da soli sono già un percorso
        return passi + self._indice.vicini(precedente, SIMILI, escludi=esclusi)

    def _passo(self, precedente: str, direzione: Direzione, esclusi: frozenset[str],
               p_max: float | None) -> str:
        q = self._indice.percentile(precedente)
        # prima la fascia [½δ, 3/2δ], poi un solo allargamento a 5/2δ, sempre lontano dal precedente
        for fine in (1.5, 2.5):
            trovati = self._indice.vicini(precedente, 1, self._fascia(q, direzione, fine), esclusi, p_max)
            if trovati:
                return trovati[0]
        raise FasciaVuota(f"nessun brano {direzione.value} dopo {precedente}, neanche allargando la fascia")

    def _fascia(self, q: float, direzione: Direzione, fine: float) -> Fascia:
        vicino, lontano = 0.5 * self._delta, fine * self._delta
        if direzione is Direzione.TRANQUILLO:
            return Fascia(q - lontano, q - vicino)
        return Fascia(q + vicino, q + lontano)
