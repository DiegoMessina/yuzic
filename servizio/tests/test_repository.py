"""Test della porta RepositoryAnalisi.

I controlli comuni girano su ogni realizzazione elencata nella fixture `repository`: chi usa la
porta non deve vedere la differenza.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import pytest

from flowradio.adattatori.repository_memoria import RepositoryInMemoria
from flowradio.adattatori.sqlite import RepositorySqlite
from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import ArchivioNonDisponibile

ADESSO = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def _analisi(id: str, stato: StatoAnalisi = StatoAnalisi.ANALIZZATO, *, artista: str = "Artista",
             titolo: str = "Titolo", durata: float = 200.0) -> AnalisiBrano:
    analizzato = stato is StatoAnalisi.ANALIZZATO
    return AnalisiBrano(
        id=id, artista=artista, titolo=titolo, durata=durata, mbid=None, dimensione=1000,
        embedding=np.arange(200, dtype=np.float32) if analizzato else None,
        arousal=5.0 if analizzato else None, valenza=4.0 if analizzato else None,
        p_sad=0.3 if analizzato else None, versione_modello="finto", stato=stato,
        filtro_fallito="decodifica" if stato is StatoAnalisi.NON_ANALIZZABILE else None,
        motivo="file illeggibile" if stato is StatoAnalisi.NON_ANALIZZABILE else None,
        analizzata_il=ADESSO, orfana_dal=ADESSO if stato is StatoAnalisi.ORFANO else None)


def _uguali(a: AnalisiBrano | None, b: AnalisiBrano) -> bool:
    if a is None:
        return False
    ea, eb = a.embedding, b.embedding
    stessi_vettori = (ea is None and eb is None) or (
        ea is not None and eb is not None and ea.dtype == eb.dtype and np.array_equal(ea, eb))
    return stessi_vettori and replace(a, embedding=None) == replace(b, embedding=None)


def _una_per_stato() -> list[AnalisiBrano]:
    return [_analisi("a"), _analisi("n", StatoAnalisi.NON_ANALIZZABILE), _analisi("o", StatoAnalisi.ORFANO)]


class Registro:
    def __init__(self) -> None:
        self.eventi: list[tuple[str, str]] = []

    def analisi_salvata(self, a: AnalisiBrano) -> None:
        self.eventi.append(("salvata", a.id))

    def analisi_rimossa(self, id: str) -> None:
        self.eventi.append(("rimossa", id))


def _accendi_memoria(r: RepositoryInMemoria, acceso: bool) -> None:
    r.disponibile = acceso


def _accendi_sqlite(r: RepositorySqlite, acceso: bool) -> None:
    """Spento = al posto del file c'è una cartella, che SQLite non riesce ad aprire."""
    da_parte = r.percorso.with_name("da_parte.sqlite")
    if acceso:
        r.percorso.rmdir()
        da_parte.rename(r.percorso)
    else:
        r.percorso.rename(da_parte)
        r.percorso.mkdir()


# nome → (costruttore dalla cartella temporanea, come accendere o spegnere il database)
REALIZZAZIONI = {
    "memoria": (lambda _: RepositoryInMemoria(), _accendi_memoria),
    "sqlite": (lambda cartella: RepositorySqlite(cartella / "analisi.sqlite"), _accendi_sqlite),
}


@pytest.fixture(params=list(REALIZZAZIONI))
def realizzazione(request):
    return REALIZZAZIONI[request.param]


@pytest.fixture
def repository(realizzazione, tmp_path):
    return realizzazione[0](tmp_path)


@pytest.fixture
def registro(repository) -> Registro:
    r = Registro()
    repository.iscrivi(r)
    return r


def test_salva_e_trova(repository):
    for a in _una_per_stato():
        repository.salva(a)
        assert _uguali(repository.trova(a.id), a)


def test_trova_un_id_sconosciuto(repository):
    assert repository.trova("non-esiste") is None


def test_salva_sovrascrive(repository):
    repository.salva(_analisi("a"))
    repository.salva(_analisi("a", titolo="Nuovo"))
    assert repository.trova("a").titolo == "Nuovo"
    assert len(repository.tutte()) == 1


def test_rimuovi(repository):
    repository.salva(_analisi("a"))
    repository.rimuovi("a")
    assert repository.trova("a") is None
    repository.rimuovi("a")   # già rimossa: nessun errore


def test_tutte_e_id_noti_comprendono_ogni_stato(repository):
    for a in _una_per_stato():
        repository.salva(a)
    assert sorted(a.id for a in repository.tutte()) == ["a", "n", "o"]
    assert repository.id_noti() == {"a", "n", "o"}


def test_repository_vuoto(repository):
    assert repository.tutte() == [] and repository.id_noti() == set()


def test_trova_orfane_su_artista_titolo_e_durata_entro_un_secondo(repository):
    repository.salva(_analisi("o1", StatoAnalisi.ORFANO, durata=200.0))
    repository.salva(_analisi("o2", StatoAnalisi.ORFANO, durata=201.0))
    repository.salva(_analisi("lontana", StatoAnalisi.ORFANO, durata=201.5))
    repository.salva(_analisi("altro-titolo", StatoAnalisi.ORFANO, titolo="Altro"))
    repository.salva(_analisi("altro-artista", StatoAnalisi.ORFANO, artista="Altro"))
    repository.salva(_analisi("non-orfana"))
    trovate = repository.trova_orfane("Artista", "Titolo", 200.4)
    assert sorted(a.id for a in trovate) == ["o1", "o2"]
    assert repository.trova_orfane("Nessuno", "Titolo", 200.0) == []


def test_notifica_salvata_solo_per_le_analizzate(repository, registro):
    repository.salva(_analisi("a"))
    repository.salva(_analisi("n", StatoAnalisi.NON_ANALIZZABILE))
    assert registro.eventi == [("salvata", "a")]


def test_la_notifica_porta_l_analisi_intera(repository):
    ricevute: list[AnalisiBrano] = []

    class Osservatore(Registro):
        def analisi_salvata(self, a: AnalisiBrano) -> None:
            ricevute.append(a)

    repository.iscrivi(Osservatore())
    a = _analisi("a")
    repository.salva(a)
    assert len(ricevute) == 1 and _uguali(ricevute[0], a)


def test_diventare_orfana_notifica_rimossa(repository, registro):
    repository.salva(_analisi("a"))
    repository.salva(_analisi("a", StatoAnalisi.ORFANO))
    assert registro.eventi == [("salvata", "a"), ("rimossa", "a")]


def test_analizzata_che_diventa_non_analizzabile_notifica_rimossa(repository, registro):
    repository.salva(_analisi("a"))
    repository.salva(_analisi("a", StatoAnalisi.NON_ANALIZZABILE))
    assert registro.eventi == [("salvata", "a"), ("rimossa", "a")]


def test_rimuovi_notifica_rimossa(repository, registro):
    repository.salva(_analisi("a"))
    repository.rimuovi("a")
    assert registro.eventi == [("salvata", "a"), ("rimossa", "a")]


def test_rimuovere_un_id_sconosciuto_non_notifica(repository, registro):
    repository.rimuovi("non-esiste")
    assert registro.eventi == []


def test_tutti_gli_iscritti_ricevono_le_notifiche(repository, registro):
    secondo = Registro()
    repository.iscrivi(secondo)
    repository.salva(_analisi("a"))
    assert registro.eventi == secondo.eventi == [("salvata", "a")]


def test_archivio_spento_solleva_errore_e_non_notifica(repository, registro, realizzazione):
    accendi = realizzazione[1]
    repository.salva(_analisi("a"))
    accendi(repository, False)
    r = repository
    for chiamata in (lambda: r.salva(_analisi("b")), lambda: r.rimuovi("a"), lambda: r.trova("a"),
                     r.tutte, r.id_noti, lambda: r.trova_orfane("Artista", "Titolo", 200.0)):
        with pytest.raises(ArchivioNonDisponibile):
            chiamata()
    assert registro.eventi == [("salvata", "a")]
    accendi(repository, True)
    assert r.id_noti() == {"a"}


def test_le_analisi_lette_sono_copie(repository):
    repository.salva(_analisi("a"))
    letta = repository.trova("a")
    letta.titolo = "Cambiato"
    letta.embedding[0] = 99
    repository.tutte()[0].artista = "Cambiato"
    assert _uguali(repository.trova("a"), _analisi("a"))


# Solo SQLite: persistenza, transazioni e file guasti.

def test_sqlite_le_analisi_sopravvivono_al_riavvio(tmp_path):
    for a in _una_per_stato():
        RepositorySqlite(tmp_path / "analisi.sqlite").salva(a)
    riaperto = RepositorySqlite(tmp_path / "analisi.sqlite")
    for a in _una_per_stato():
        assert _uguali(riaperto.trova(a.id), a)


def test_sqlite_embedding_salvato_come_800_byte_float32(tmp_path):
    percorso = tmp_path / "analisi.sqlite"
    RepositorySqlite(percorso).salva(_analisi("a"))
    with closing(sqlite3.connect(percorso)) as c:
        (blob,) = c.execute("SELECT embedding FROM analisi WHERE id = 'a'").fetchone()
    assert len(blob) == 800


def test_sqlite_la_notifica_parte_dopo_il_commit(tmp_path):
    percorso = tmp_path / "analisi.sqlite"
    visto_da_fuori: list[bool] = []

    class Osservatore(Registro):
        def analisi_salvata(self, a: AnalisiBrano) -> None:
            visto_da_fuori.append(RepositorySqlite(percorso).trova(a.id) is not None)

        def analisi_rimossa(self, id: str) -> None:
            visto_da_fuori.append(RepositorySqlite(percorso).trova(id) is None)

    r = RepositorySqlite(percorso)
    r.iscrivi(Osservatore())
    r.salva(_analisi("a"))
    r.rimuovi("a")
    assert visto_da_fuori == [True, True]


def test_sqlite_file_guasto_solleva_archivio_non_disponibile(tmp_path):
    guasto = tmp_path / "guasto.sqlite"
    guasto.write_bytes(b"questo non e un database SQLite" * 100)
    with pytest.raises(ArchivioNonDisponibile):
        RepositorySqlite(guasto)


def test_sqlite_cartella_inesistente_solleva_archivio_non_disponibile(tmp_path):
    with pytest.raises(ArchivioNonDisponibile):
        RepositorySqlite(tmp_path / "manca" / "analisi.sqlite")
