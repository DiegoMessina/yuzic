"""RepositoryInMemoria: repository delle analisi finto, per provare gli altri componenti senza SQLite.

Realizza la stessa porta del repository SQLite (RepositoryAnalisi), notifiche comprese.
"""
from __future__ import annotations

from copy import deepcopy

from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import ArchivioNonDisponibile
from flowradio.porte.repository import OsservatoreAnalisi

TOLLERANZA_DURATA = 1.0   # secondi


class RepositoryInMemoria:
    def __init__(self) -> None:
        self._analisi: dict[str, AnalisiBrano] = {}
        self._osservatori: list[OsservatoreAnalisi] = []
        self.disponibile = True   # False simula un database che non risponde

    def trova(self, id: str) -> AnalisiBrano | None:
        self._controlla()
        return deepcopy(self._analisi.get(id))

    def salva(self, a: AnalisiBrano) -> None:
        self._controlla()
        prima = self._analisi.get(a.id)
        self._analisi[a.id] = deepcopy(a)   # come il database: chi salva o legge ha la sua copia
        if a.stato is StatoAnalisi.ANALIZZATO:
            for o in self._osservatori:
                o.analisi_salvata(a)
        elif a.stato is StatoAnalisi.ORFANO or (prima is not None and prima.stato is StatoAnalisi.ANALIZZATO):
            self._notifica_rimossa(a.id)

    def rimuovi(self, id: str) -> None:
        self._controlla()
        if self._analisi.pop(id, None) is not None:
            self._notifica_rimossa(id)

    def tutte(self) -> list[AnalisiBrano]:
        self._controlla()
        return deepcopy(list(self._analisi.values()))

    def id_noti(self) -> set[str]:
        self._controlla()
        return set(self._analisi)

    def trova_orfane(self, artista: str, titolo: str, durata: float) -> list[AnalisiBrano]:
        self._controlla()
        return deepcopy([a for a in self._analisi.values()
                         if a.stato is StatoAnalisi.ORFANO and a.artista == artista and a.titolo == titolo
                         and abs(a.durata - durata) <= TOLLERANZA_DURATA])

    def iscrivi(self, o: OsservatoreAnalisi) -> None:
        self._osservatori.append(o)

    def _notifica_rimossa(self, id: str) -> None:
        for o in self._osservatori:
            o.analisi_rimossa(id)

    def _controlla(self) -> None:
        if not self.disponibile:
            raise ArchivioNonDisponibile("repository finto spento")
