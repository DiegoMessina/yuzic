"""Test della composizione del servizio con i finti: CatalogoInMemoria, RepositoryInMemoria,
ProcessoDiLavoro vero ed EstrattoreFinto."""
from __future__ import annotations

import multiprocessing
import time
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flowradio.adattatori.catalogo_memoria import DATI_DI_PROVA, CatalogoInMemoria, catalogo_di_prova
from flowradio.adattatori.estrattore_finto import VERSIONE_FINTA, EstrattoreFinto
from flowradio.adattatori.repository_memoria import RepositoryInMemoria
from flowradio.avvio import componi, crea_filtri_da, servizio
from flowradio.configurazione import Configurazione, ConfigurazioneNonValida
from flowradio.dominio.tipi import BranoCatalogo
from flowradio.nucleo.pipeline.filtri import crea_filtri


def _configurazione(cartella: Path, **campi: object) -> Configurazione:
    ambiente = {"FLOWRADIO_SUBSONIC_UTENTE": "u", "FLOWRADIO_SUBSONIC_PASSWORD": "p",
                "FLOWRADIO_DB": str(cartella / "db.sqlite"), "FLOWRADIO_TEMP": str(cartella / "temp"),
                "FLOWRADIO_MODELLI": str(cartella / "modelli")}
    ambiente.update({f"FLOWRADIO_{k.upper()}": str(v) for k, v in campi.items()})
    return Configurazione.da_ambiente(ambiente)


def _attendi(condizione, secondi: float = 30.0) -> None:
    fine = time.monotonic() + secondi
    while not condizione():
        assert time.monotonic() < fine, "tempo scaduto"
        time.sleep(0.1)


def _servizio(cartella: Path, **campi: object) -> tuple[TestClient, CatalogoInMemoria]:
    catalogo = catalogo_di_prova()
    app = componi(_configurazione(cartella, **campi), catalogo, catalogo, RepositoryInMemoria(),
                  partial(crea_filtri, EstrattoreFinto, VERSIONE_FINTA))
    return TestClient(app), catalogo


def test_dopo_il_giro_di_avvio_stato_e_simili_rispondono(tmp_path: Path) -> None:
    client, _ = _servizio(tmp_path)
    with client:
        assert client.get("/stato").status_code == 200
        _attendi(lambda: client.get("/stato").json() == {"versione": "0.1.0", "brani_analizzati": 3,
                                                          "in_coda": 0})
        risposta = client.get("/simili", params={"brano": "b1"})
        assert risposta.status_code == 200
        assert sorted(risposta.json()["brani"]) == ["b2", "b3"]


def test_un_brano_nuovo_si_analizza_subito_alla_richiesta(tmp_path: Path) -> None:
    client, catalogo = _servizio(tmp_path)
    with client:
        _attendi(lambda: client.get("/stato").json()["brani_analizzati"] == 3)
        catalogo.aggiungi(BranoCatalogo("b4", "Artista Tre", "Nuovo", 1.0, None, 100),
                          DATI_DI_PROVA / "esempio_1.wav")
        risposta = client.get("/simili", params={"brano": "b4"})
        assert risposta.status_code == 200
        assert sorted(risposta.json()["brani"]) == ["b1", "b2", "b3"]


def test_analisi_che_non_finisce_in_tempo(tmp_path: Path) -> None:
    client, _ = _servizio(tmp_path, attesa_analisi=0.001)
    with client:
        risposta = client.get("/simili", params={"brano": "b1"})
        assert risposta.status_code == 503
        assert risposta.json()["errore"] == "analisi_in_corso"


def test_brano_che_il_catalogo_non_conosce(tmp_path: Path) -> None:
    client, _ = _servizio(tmp_path)
    with client:
        risposta = client.get("/simili", params={"brano": "nessuno"})
        assert risposta.status_code == 404
        assert risposta.json()["errore"] == "brano_sconosciuto"


def test_alla_chiusura_si_ferma_e_chiude_il_catalogo(tmp_path: Path) -> None:
    catalogo = catalogo_di_prova()
    chiusure: list[str] = []

    async def chiudi() -> None:
        chiusure.append("catalogo")

    app = componi(_configurazione(tmp_path), catalogo, catalogo, RepositoryInMemoria(),
                  partial(crea_filtri, EstrattoreFinto, VERSIONE_FINTA), chiudi=chiudi)
    with TestClient(app):
        assert chiusure == []
        assert multiprocessing.active_children()     # il processo di lavoro è partito
    assert chiusure == ["catalogo"]
    assert not multiprocessing.active_children()


def test_l_estrattore_finto_si_usa_solo_se_richiesto(tmp_path: Path) -> None:
    filtri = crea_filtri_da(_configurazione(tmp_path, estrattore="finto"))()
    assert [f.nome for f in filtri] == ["decodifica", "estrai", "stima"]
    uscita = filtri[2].elabora(filtri[1].elabora(filtri[0].elabora(str(Path(__file__)))))
    assert uscita["versione_modello"] == VERSIONE_FINTA


def test_con_essentia_e_senza_cartella_dei_modelli_il_servizio_non_parte(tmp_path: Path) -> None:
    with pytest.raises(ConfigurazioneNonValida, match="FLOWRADIO_MODELLI"):
        servizio(_configurazione(tmp_path))
    assert not (tmp_path / "db.sqlite").exists()


def test_con_la_cartella_dei_modelli_si_usa_essentia(tmp_path: Path) -> None:
    (tmp_path / "modelli").mkdir()
    crea = crea_filtri_da(_configurazione(tmp_path))
    # l'estrattore nasce solo nel processo di lavoro: qui si guarda che cosa riceverà
    assert crea.args[0].func.__name__ == "EstrattoreEssentia"
    assert crea.args[0].args == (tmp_path / "modelli",)
