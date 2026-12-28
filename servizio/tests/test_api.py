"""Test dell'API HTTP sull'applicazione composta con i finti: repository in memoria, indice,
ricerca, pianificatore e una pipeline finta al posto dell'analisi vera."""
from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from flowradio.adattatori.estrattore_finto import analisi_sintetiche
from flowradio.adattatori.repository_memoria import RepositoryInMemoria
from flowradio.api.app import crea_app
from flowradio.dominio.analisi import AnalisiBrano
from flowradio.dominio.errori import (AnalisiInCorso, ArchivioNonDisponibile, BranoSconosciuto, ErroreFlowRadio,
                                      NonAnalizzabile)
from flowradio.dominio.tipi import Direzione
from flowradio.nucleo.indice import IndiceVettori
from flowradio.nucleo.percorso import PianificatorePercorso
from flowradio.nucleo.ricerca import RicercaSimili

ATTESA = 7.0
ANALISI = analisi_sintetiche(31)
NUOVO = replace(ANALISI[30], id="nuovo")   # non ancora analizzato: lo salva la pipeline finta


class PipelineFinta:
    """Al posto di `anticipa` salva l'analisi preparata o solleva l'errore preparato."""

    def __init__(self, repository: RepositoryInMemoria) -> None:
        self._repository = repository
        self.da_salvare: dict[str, AnalisiBrano] = {}
        self.errori: dict[str, Exception] = {}
        self.chiamate: list[tuple[str, float]] = []
        self.coda = 0

    async def anticipa(self, id: str, tempo_max: float) -> None:
        self.chiamate.append((id, tempo_max))
        if id in self.errori:
            raise self.errori[id]
        if id in self.da_salvare:
            self._repository.salva(self.da_salvare[id])

    def in_coda(self) -> int:
        return self.coda


class Servizio:
    def __init__(self) -> None:
        self.repository = RepositoryInMemoria()
        for a in ANALISI[:30]:
            self.repository.salva(a)
        self.indice = IndiceVettori(self.repository)
        self.repository.iscrivi(self.indice)
        self.ricerca = RicercaSimili(self.indice)
        self.pianificatore = PianificatorePercorso(self.indice, delta=0.10, tau=0.10)
        self.pipeline = PipelineFinta(self.repository)
        # un guasto deve diventare una risposta 500, non un'eccezione nel test
        self.client = TestClient(crea_app(self.repository, self.indice, self.ricerca, self.pianificatore,
                                          self.pipeline, ATTESA), raise_server_exceptions=False)


@pytest.fixture
def s() -> Servizio:
    return Servizio()


def _errore(risposta, stato: int, codice: str) -> None:
    assert risposta.status_code == stato
    corpo = risposta.json()
    assert set(corpo) == {"errore", "motivo"}
    assert corpo["errore"] == codice
    assert corpo["motivo"]


# --- /simili ---

def test_simili_restituisce_i_brani_della_ricerca_nel_suo_ordine(s: Servizio) -> None:
    r = s.client.get("/simili", params={"brano": "s0000", "n": 5, "escludi": "s0001,s0002"})
    assert r.status_code == 200
    assert r.json()["brani"] == s.ricerca.simili("s0000", 5, frozenset({"s0001", "s0002"}))
    assert s.pipeline.chiamate == []   # già analizzato: niente analisi immediata


def test_simili_senza_n_ne_da_venti(s: Servizio) -> None:
    assert len(s.client.get("/simili", params={"brano": "s0000"}).json()["brani"]) == 20


def test_lista_piu_corta_di_n_e_un_successo(s: Servizio) -> None:
    # 30 brani, il seme e 15 esclusi: ne restano 14
    escludi = ",".join(a.id for a in ANALISI[1:16])
    r = s.client.get("/simili", params={"brano": "s0000", "n": 20, "escludi": escludi})
    assert r.status_code == 200
    assert len(r.json()["brani"]) == 14


def test_tutti_esclusi_da_nessun_simile(s: Servizio) -> None:
    escludi = ",".join(a.id for a in ANALISI[1:30])
    _errore(s.client.get("/simili", params={"brano": "s0000", "escludi": escludi}), 422, "nessun_simile")


@pytest.mark.parametrize("params", [
    {"brano": "s0000", "n": 0},
    {"brano": "s0000", "n": 51},
    {"brano": "s0000", "n": "venti"},
    {"brano": "s0000", "escludi": ",".join(f"x{i}" for i in range(201))},
    {"brano": ""},
    {},
])
def test_simili_con_parametri_fuori_limite(s: Servizio, params: dict) -> None:
    _errore(s.client.get("/simili", params=params), 422, "parametri_non_validi")


def test_simili_conta_anche_gli_esclusi_ripetuti(s: Servizio) -> None:
    r = s.client.get("/simili", params={"brano": "s0000", "escludi": ",".join(["s0001"] * 201)})
    _errore(r, 422, "parametri_non_validi")


def test_simili_toglie_gli_spazi_dagli_esclusi(s: Servizio) -> None:
    r = s.client.get("/simili", params={"brano": "s0000", "n": 5, "escludi": "s0001, s0002"})
    assert r.json()["brani"] == s.ricerca.simili("s0000", 5, frozenset({"s0001", "s0002"}))


def test_simili_accetta_duecento_esclusi(s: Servizio) -> None:
    escludi = ",".join(f"x{i}" for i in range(200))
    assert s.client.get("/simili", params={"brano": "s0000", "escludi": escludi}).status_code == 200


# --- /percorso ---

def test_percorso_restituisce_la_lista_del_pianificatore(s: Servizio) -> None:
    r = s.client.post("/percorso", json={"brano": "s0013", "direzione": "tranquillo", "escludi": ["s0001"]})
    assert r.status_code == 200
    assert r.json()["brani"] == s.pianificatore.percorso("s0013", Direzione.TRANQUILLO, frozenset({"s0001"}))


def test_percorso_senza_esclusi(s: Servizio) -> None:
    r = s.client.post("/percorso", json={"brano": "s0000", "direzione": "energico"})
    assert r.json()["brani"] == s.pianificatore.percorso("s0000", Direzione.ENERGICO)


def test_percorso_dal_brano_piu_energico_da_fascia_vuota(s: Servizio) -> None:
    piu_energico = max(ANALISI[:30], key=lambda a: a.arousal or 0).id
    r = s.client.post("/percorso", json={"brano": piu_energico, "direzione": "energico"})
    _errore(r, 422, "fascia_vuota")


@pytest.mark.parametrize("corpo", [
    {"brano": "s0000", "direzione": "triste"},
    {"brano": "s0000"},
    {"direzione": "energico"},
    {"brano": "", "direzione": "energico"},
    {"brano": "s0000", "direzione": "energico", "escludi": [f"x{i}" for i in range(201)]},
    {"brano": "s0000", "direzione": "energico", "escludi": "s0001"},
])
def test_percorso_con_parametri_non_validi(s: Servizio, corpo: dict) -> None:
    _errore(s.client.post("/percorso", json=corpo), 422, "parametri_non_validi")


def test_percorso_con_corpo_che_non_e_json(s: Servizio) -> None:
    r = s.client.post("/percorso", content=b"non json", headers={"content-type": "application/json"})
    _errore(r, 422, "parametri_non_validi")


# --- somiglianze ---

def test_simili_da_il_coseno_col_seme_nell_ordine_dei_brani(s: Servizio) -> None:
    corpo = s.client.get("/simili", params={"brano": "s0000", "n": 5}).json()
    attese = s.indice.somiglianze("s0000", corpo["brani"])
    assert corpo["somiglianze"] == pytest.approx(attese, abs=1e-4)
    assert corpo["somiglianze"] == sorted(corpo["somiglianze"], reverse=True)


def test_percorso_da_il_coseno_col_brano_di_partenza(s: Servizio) -> None:
    corpo = s.client.post("/percorso", json={"brano": "s0013", "direzione": "tranquillo"}).json()
    assert corpo["somiglianze"] == pytest.approx(s.indice.somiglianze("s0013", corpo["brani"]), abs=1e-4)


@pytest.mark.parametrize("brano, direzione, segno", [("s0013", "tranquillo", -1), ("s0000", "energico", 1)])
def test_percorso_da_la_differenza_di_energia_dal_brano_di_partenza(
        s: Servizio, brano: str, direzione: str, segno: int) -> None:
    corpo = s.client.post("/percorso", json={"brano": brano, "direzione": direzione}).json()
    attese = [s.indice.percentile(b) - s.indice.percentile(brano) for b in corpo["brani"]]
    assert corpo["differenze_energia"] == pytest.approx(attese, abs=1e-4)
    # i tre passi si allontanano sempre di più nella direzione chiesta
    passi = [segno * d for d in corpo["differenze_energia"][:3]]
    assert 0 < passi[0] < passi[1] < passi[2]


def test_simili_da_la_differenza_di_energia_dal_seme(s: Servizio) -> None:
    corpo = s.client.get("/simili", params={"brano": "s0000", "n": 5}).json()
    attese = [s.indice.percentile(b) - s.indice.percentile("s0000") for b in corpo["brani"]]
    assert corpo["differenze_energia"] == pytest.approx(attese, abs=1e-4)


# --- analisi immediata ---

@pytest.mark.parametrize("richiesta", [
    lambda c: c.get("/simili", params={"brano": "nuovo"}),
    lambda c: c.post("/percorso", json={"brano": "nuovo", "direzione": "tranquillo"}),
])
def test_brano_non_ancora_analizzato_viene_analizzato_subito(s: Servizio, richiesta) -> None:
    s.pipeline.da_salvare["nuovo"] = NUOVO
    r = richiesta(s.client)
    assert r.status_code == 200
    assert r.json()["brani"]
    assert s.pipeline.chiamate == [("nuovo", ATTESA)]


@pytest.mark.parametrize("errore, stato", [
    (BranoSconosciuto("non nel catalogo"), 404),
    (NonAnalizzabile("decodifica fallita"), 422),
    (AnalisiInCorso("tempo scaduto"), 503),
    (ArchivioNonDisponibile("database spento"), 503),
])
def test_errori_dell_analisi_immediata(s: Servizio, errore: ErroreFlowRadio, stato: int) -> None:
    s.pipeline.errori["nuovo"] = errore
    _errore(s.client.get("/simili", params={"brano": "nuovo"}), stato, errore.codice)
    _errore(s.client.post("/percorso", json={"brano": "nuovo", "direzione": "energico"}), stato, errore.codice)


def test_analisi_finita_ma_brano_non_nell_indice_e_errore_interno(s: Servizio) -> None:
    # anticipa ritorna senza salvare nulla: l'indice non ha il brano
    _errore(s.client.get("/simili", params={"brano": "nuovo"}), 500, "brano_non_analizzato")


# --- /stato ---

def test_stato(s: Servizio) -> None:
    s.pipeline.coda = 3
    assert s.client.get("/stato").json() == {"versione": "0.1.0", "brani_analizzati": 30, "in_coda": 3}


def test_stato_con_archivio_spento(s: Servizio) -> None:
    s.repository.disponibile = False
    _errore(s.client.get("/stato"), 503, "archivio_non_disponibile")


# --- errori fuori dal dominio ---

def test_guasto_imprevisto_da_errore_interno(s: Servizio) -> None:
    s.pipeline.errori["nuovo"] = RuntimeError("guasto")
    _errore(s.client.get("/simili", params={"brano": "nuovo"}), 500, "errore_interno")


@pytest.mark.parametrize("richiesta, stato", [
    (lambda c: c.get("/inesistente"), 404),
    (lambda c: c.get("/percorso"), 405),
])
def test_rotta_o_metodo_inesistenti(s: Servizio, richiesta, stato: int) -> None:
    _errore(richiesta(s.client), stato, "rotta_non_valida")
