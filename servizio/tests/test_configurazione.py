"""Test della configurazione letta dalle variabili FLOWRADIO_*."""
from __future__ import annotations

from pathlib import Path

import pytest

from flowradio.configurazione import Configurazione, ConfigurazioneNonValida

CREDENZIALI = {"FLOWRADIO_SUBSONIC_UTENTE": "diego", "FLOWRADIO_SUBSONIC_PASSWORD": "segreta"}


def test_senza_variabili_valgono_i_default():
    c = Configurazione.da_ambiente(CREDENZIALI)
    assert c == Configurazione(
        subsonic_url="http://navidrome:4533", subsonic_utente="diego", subsonic_password="segreta",
        db=Path("/dati/flowradio.sqlite"), temp=Path("/tmp/flowradio"), modelli=Path("/modelli"),
        estrattore="essentia", giro_minuti=60, attesa_analisi=10.0, delta=0.10, tau=0.10, porta=8000)


def test_legge_i_valori_delle_variabili():
    c = Configurazione.da_ambiente({
        **CREDENZIALI,
        "FLOWRADIO_SUBSONIC_URL": "http://192.168.1.10:4533",
        "FLOWRADIO_DB": "/altrove/fr.sqlite",
        "FLOWRADIO_TEMP": "/scratch",
        "FLOWRADIO_MODELLI": "/m",
        "FLOWRADIO_ESTRATTORE": "finto",
        "FLOWRADIO_GIRO_MINUTI": "15",
        "FLOWRADIO_ATTESA_ANALISI": "2.5",
        "FLOWRADIO_DELTA": "0.2",
        "FLOWRADIO_TAU": "0.05",
        "FLOWRADIO_PORTA": "9000",
    })
    assert (c.subsonic_url, c.db, c.temp, c.modelli, c.estrattore) == (
        "http://192.168.1.10:4533", Path("/altrove/fr.sqlite"), Path("/scratch"), Path("/m"), "finto")
    assert (c.giro_minuti, c.attesa_analisi, c.delta, c.tau, c.porta) == (15, 2.5, 0.2, 0.05, 9000)


@pytest.mark.parametrize("mancante", ["FLOWRADIO_SUBSONIC_PASSWORD", "FLOWRADIO_SUBSONIC_UTENTE"])
def test_credenziale_mancante_ferma_l_avvio_con_un_errore_chiaro(mancante):
    ambiente = {k: v for k, v in CREDENZIALI.items() if k != mancante}
    with pytest.raises(ConfigurazioneNonValida, match=mancante):
        Configurazione.da_ambiente(ambiente)


def test_credenziale_vuota_conta_come_mancante():
    with pytest.raises(ConfigurazioneNonValida, match="FLOWRADIO_SUBSONIC_PASSWORD"):
        Configurazione.da_ambiente({**CREDENZIALI, "FLOWRADIO_SUBSONIC_PASSWORD": ""})


def test_numero_non_valido_nomina_la_variabile():
    with pytest.raises(ConfigurazioneNonValida, match="FLOWRADIO_PORTA"):
        Configurazione.da_ambiente({**CREDENZIALI, "FLOWRADIO_PORTA": "ottomila"})


def test_estrattore_sconosciuto_nomina_la_variabile():
    with pytest.raises(ConfigurazioneNonValida, match="FLOWRADIO_ESTRATTORE"):
        Configurazione.da_ambiente({**CREDENZIALI, "FLOWRADIO_ESTRATTORE": "Essentia"})
