"""RepositorySqlite: le analisi in un file SQLite, così sopravvivono al riavvio del servizio.

Ogni operazione apre la sua connessione e lavora in una transazione; le notifiche agli
osservatori partono solo dopo il commit. Qualsiasi errore di SQLite diventa ArchivioNonDisponibile.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

import numpy as np

from flowradio.dominio.analisi import TOLLERANZA_DURATA, AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import ArchivioNonDisponibile
from flowradio.porte.repository import OsservatoreAnalisi

SCHEMA = """
CREATE TABLE IF NOT EXISTS analisi (
    id TEXT PRIMARY KEY, artista TEXT, titolo TEXT, durata REAL, mbid TEXT,
    dimensione INTEGER, embedding BLOB,  -- 200 float32 = 800 byte
    arousal REAL, valenza REAL, p_sad REAL, versione_modello TEXT NOT NULL,
    stato TEXT NOT NULL CHECK (stato IN ('analizzato','non_analizzabile','orfano')),
    filtro_fallito TEXT, motivo TEXT, analizzata_il TEXT NOT NULL, orfana_dal TEXT
);
CREATE INDEX IF NOT EXISTS analisi_riconciliazione ON analisi(artista, titolo);
"""

COLONNE = ("id, artista, titolo, durata, mbid, dimensione, embedding, arousal, valenza, p_sad, "
           "versione_modello, stato, filtro_fallito, motivo, analizzata_il, orfana_dal")
SEGNAPOSTI = ", ".join("?" * (COLONNE.count(",") + 1))


class RepositorySqlite:
    def __init__(self, percorso: Path) -> None:
        self.percorso = percorso
        self._osservatori: list[OsservatoreAnalisi] = []
        with self._transazione() as c:
            c.executescript(SCHEMA)

    def trova(self, id: str) -> AnalisiBrano | None:
        with self._transazione() as c:
            riga = c.execute(f"SELECT {COLONNE} FROM analisi WHERE id = ?", (id,)).fetchone()
        return None if riga is None else _da_riga(riga)

    def salva(self, a: AnalisiBrano) -> None:
        with self._transazione() as c:
            prima = c.execute("SELECT stato FROM analisi WHERE id = ?", (a.id,)).fetchone()
            c.execute(f"INSERT OR REPLACE INTO analisi ({COLONNE}) VALUES ({SEGNAPOSTI})",
                      _in_riga(a))
        if a.stato is StatoAnalisi.ANALIZZATO:
            for o in self._osservatori:
                o.analisi_salvata(a)
        elif a.stato is StatoAnalisi.ORFANO or (prima is not None and StatoAnalisi(prima[0]) is StatoAnalisi.ANALIZZATO):
            self._notifica_rimossa(a.id)

    def rimuovi(self, id: str) -> None:
        with self._transazione() as c:
            rimosse = c.execute("DELETE FROM analisi WHERE id = ?", (id,)).rowcount
        if rimosse:
            self._notifica_rimossa(id)

    def tutte(self) -> list[AnalisiBrano]:
        with self._transazione() as c:
            righe = c.execute(f"SELECT {COLONNE} FROM analisi").fetchall()
        return [_da_riga(r) for r in righe]

    def id_noti(self) -> set[str]:
        with self._transazione() as c:
            return {id for (id,) in c.execute("SELECT id FROM analisi")}

    def trova_orfane(self, artista: str, titolo: str, durata: float) -> list[AnalisiBrano]:
        with self._transazione() as c:
            righe = c.execute(
                f"SELECT {COLONNE} FROM analisi WHERE stato = ? AND artista = ? AND titolo = ? "
                "AND abs(durata - ?) <= ?",
                (StatoAnalisi.ORFANO.value, artista, titolo, durata, TOLLERANZA_DURATA)).fetchall()
        return [_da_riga(r) for r in righe]

    def iscrivi(self, o: OsservatoreAnalisi) -> None:
        self._osservatori.append(o)

    def _notifica_rimossa(self, id: str) -> None:
        for o in self._osservatori:
            o.analisi_rimossa(id)

    @contextmanager
    def _transazione(self) -> Iterator[sqlite3.Connection]:
        """Connessione in una transazione: commit all'uscita, rollback se qualcosa fallisce."""
        try:
            with closing(sqlite3.connect(self.percorso, autocommit=False)) as c:
                yield c
                c.commit()
        except sqlite3.Error as e:
            raise ArchivioNonDisponibile(f"{self.percorso}: {e}") from e


def _in_riga(a: AnalisiBrano) -> tuple:
    embedding = None if a.embedding is None else a.embedding.astype(np.float32).tobytes()
    return (a.id, a.artista, a.titolo, a.durata, a.mbid, a.dimensione, embedding, a.arousal,
            a.valenza, a.p_sad, a.versione_modello, a.stato.value, a.filtro_fallito, a.motivo,
            a.analizzata_il.isoformat(), None if a.orfana_dal is None else a.orfana_dal.isoformat())


def _da_riga(r: tuple) -> AnalisiBrano:
    (id, artista, titolo, durata, mbid, dimensione, embedding, arousal, valenza, p_sad,
     versione_modello, stato, filtro_fallito, motivo, analizzata_il, orfana_dal) = r
    return AnalisiBrano(
        id=id, artista=artista, titolo=titolo, durata=durata, mbid=mbid, dimensione=dimensione,
        embedding=None if embedding is None else np.frombuffer(embedding, dtype=np.float32).copy(),
        arousal=arousal, valenza=valenza, p_sad=p_sad, versione_modello=versione_modello,
        stato=StatoAnalisi(stato), filtro_fallito=filtro_fallito, motivo=motivo,
        analizzata_il=datetime.fromisoformat(analizzata_il),
        orfana_dal=None if orfana_dal is None else datetime.fromisoformat(orfana_dal))
