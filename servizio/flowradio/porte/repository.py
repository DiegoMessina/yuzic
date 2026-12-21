"""Porte dei dati delle analisi.

Il repository è il soggetto dell'Observer: dopo ogni transazione riuscita avvisa gli iscritti.
Tutti i metodi sono sincroni e sollevano ArchivioNonDisponibile se il database non risponde.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from flowradio.dominio.analisi import AnalisiBrano


class OsservatoreAnalisi(Protocol):
    def analisi_salvata(self, a: AnalisiBrano) -> None:
        """Transazione di salvataggio confermata; `a` è l'analisi intera, l'indice non rilegge."""
        ...

    def analisi_rimossa(self, id: str) -> None:
        """Analisi cancellata o diventata orfana."""
        ...


class RepositoryAnalisi(Protocol):
    def trova(self, id: str) -> AnalisiBrano | None: ...

    def salva(self, a: AnalisiBrano) -> None:
        """Salvare con stato «orfano» notifica «analisi rimossa»."""
        ...

    def rimuovi(self, id: str) -> None: ...

    def tutte(self) -> list[AnalisiBrano]: ...

    def id_noti(self) -> set[str]:
        """ID di tutte le analisi, comprese le non analizzabili (il giro non le riprova)."""
        ...

    def trova_orfane(self, artista: str, titolo: str, durata: float) -> list[AnalisiBrano]:
        """Orfane con stesso artista e titolo e durata entro ±1 s."""
        ...

    def iscrivi(self, o: OsservatoreAnalisi) -> None: ...
