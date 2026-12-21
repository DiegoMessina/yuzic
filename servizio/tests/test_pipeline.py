"""Test di PipelineAnalisi con CatalogoInMemoria, RepositoryInMemoria, ProcessoDiLavoro vero ed
EstrattoreFinto.

L'ID del brano finisce nel nome del file scaricato e dice all'estrattore di prova che cosa fare:
«rotto» fa fallire la decodifica, «crolla» fa cadere il processo, «crolla1» lo fa cadere solo la
prima volta, «lento» dura un secondo.
"""
from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import numpy as np
import pytest

from flowradio.adattatori.catalogo_memoria import DATI_DI_PROVA, CatalogoInMemoria
from flowradio.adattatori.estrattore_finto import VERSIONE_FINTA, EstrattoreFinto, analisi_sintetiche
from flowradio.adattatori.repository_memoria import RepositoryInMemoria
from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import AnalisiInCorso, BranoSconosciuto, NonAnalizzabile
from flowradio.dominio.tipi import BranoCatalogo
from flowradio.lavoro.processo import ProcessoDiLavoro
from flowradio.nucleo.pipeline.analisi import PipelineAnalisi
from flowradio.nucleo.pipeline.filtri import crea_filtri

ADESSO = datetime(2026, 12, 21, tzinfo=timezone.utc)
FILE = DATI_DI_PROVA / "esempio_1.wav"


class EstrattoreDiProva(EstrattoreFinto):
    def decodifica(self, file: str):
        nome = Path(file).stem
        if "rotto" in nome:
            raise ValueError("file rotto")
        if "crolla1" in nome:
            segno = Path(file).with_suffix(".caduto")
            if not segno.exists():
                segno.touch()
                os._exit(1)
        elif "crolla" in nome:
            os._exit(1)
        if "lento" in nome:
            time.sleep(1.0)
        return super().decodifica(file)


def _brano(id: str, artista: str = "Artista", titolo: str | None = None, durata: float = 1.0,
           dimensione: int | None = 100) -> BranoCatalogo:
    return BranoCatalogo(id, artista, titolo or f"Titolo {id}", durata, None, dimensione)


class Osservatore:
    def __init__(self) -> None:
        self.rimosse: list[str] = []

    def analisi_salvata(self, a: AnalisiBrano) -> None: ...

    def analisi_rimossa(self, id: str) -> None:
        self.rimosse.append(id)


class Banco:
    def __init__(self, temp: Path, *ids: str) -> None:
        self.temp = temp
        self.catalogo = CatalogoInMemoria()
        for id in ids:
            self.catalogo.aggiungi(_brano(id), FILE)
        self.repository = RepositoryInMemoria()
        self.osservatore = Osservatore()
        self.repository.iscrivi(self.osservatore)
        processo = ProcessoDiLavoro(partial(crea_filtri, EstrattoreDiProva, VERSIONE_FINTA))
        self.pipeline = PipelineAnalisi(self.catalogo, self.catalogo, self.repository, processo, temp,
                                        adesso=lambda: ADESSO)

    def stato(self, id: str) -> StatoAnalisi | None:
        a = self.repository.trova(id)
        return a.stato if a else None

    async def finisci_coda(self) -> None:
        while self.pipeline.in_coda():
            await asyncio.sleep(0.05)


def _con_pipeline(prova: Callable[[Banco], Awaitable[None]], temp: Path, *ids: str) -> None:
    async def esegui() -> None:
        banco = Banco(temp, *ids)
        banco.pipeline.avvia()
        try:
            await prova(banco)
        finally:
            await banco.pipeline.ferma()
    asyncio.run(asyncio.wait_for(esegui(), timeout=60))


def _orfana(id: str, giorni: float, **campi) -> AnalisiBrano:
    return replace(analisi_sintetiche(1)[0], id=id, stato=StatoAnalisi.ORFANO,
                   orfana_dal=ADESSO - timedelta(days=giorni), **campi)


# Filtri 2–4

def test_crea_filtri_dalla_decodifica_ai_descrittori():
    filtri = crea_filtri(EstrattoreFinto, "versione")
    assert [f.nome for f in filtri] == ["decodifica", "estrai", "stima"]
    dato: object = str(FILE)
    for f in filtri:
        dato = f.elabora(dato)
    assert isinstance(dato, dict)
    assert dato["versione_modello"] == "versione"
    assert len(dato["embedding"]) == 200
    assert {"arousal", "valenza", "p_sad"} <= dato.keys()


# Giro e filtri 1 e 5

def test_giro_analizza_i_nuovi_e_cancella_i_file(tmp_path):
    async def prova(b: Banco) -> None:
        await b.pipeline.giro()
        await b.finisci_coda()
        for id in ("b1", "b2"):
            a = b.repository.trova(id)
            assert a is not None and a.stato is StatoAnalisi.ANALIZZATO
            assert a.versione_modello == VERSIONE_FINTA and a.embedding is not None
            assert a.dimensione == 100 and a.analizzata_il == ADESSO
        assert list(tmp_path.iterdir()) == []
    _con_pipeline(prova, tmp_path, "b1", "b2")


def test_giro_salta_se_il_server_non_risponde(tmp_path):
    async def prova(b: Banco) -> None:
        b.catalogo.raggiungibile = False
        await b.pipeline.giro()
        assert b.pipeline.in_coda() == 0
        assert b.repository.tutte() == []
    _con_pipeline(prova, tmp_path, "b1")


def test_avvio_svuota_la_cartella_temporanea(tmp_path):
    (tmp_path / "rimasto.wav").write_bytes(b"x")
    (tmp_path / "sotto").mkdir()

    async def prova(b: Banco) -> None:
        assert list(tmp_path.iterdir()) == []
    _con_pipeline(prova, tmp_path)


def test_errore_di_un_filtro_segna_non_analizzabile_e_cancella_il_file(tmp_path):
    async def prova(b: Banco) -> None:
        await b.pipeline.giro()
        await b.finisci_coda()
        a = b.repository.trova("rotto")
        assert a is not None and a.stato is StatoAnalisi.NON_ANALIZZABILE
        assert (a.filtro_fallito, a.motivo) == ("decodifica", "file rotto")
        assert b.stato("b1") is StatoAnalisi.ANALIZZATO
        assert list(tmp_path.iterdir()) == []
    _con_pipeline(prova, tmp_path, "rotto", "b1")


def test_dopo_una_caduta_un_solo_nuovo_tentativo(tmp_path):
    async def prova(b: Banco) -> None:
        await b.pipeline.giro()
        await b.finisci_coda()
        assert b.stato("crolla1") is StatoAnalisi.ANALIZZATO
        a = b.repository.trova("crolla")
        assert a is not None and a.stato is StatoAnalisi.NON_ANALIZZABILE
        assert a.filtro_fallito == "processo"
        assert not [f for f in tmp_path.iterdir() if f.suffix == ".wav"]
    _con_pipeline(prova, tmp_path, "crolla1", "crolla")


def test_non_analizzabile_torna_in_coda_solo_se_cambia_la_dimensione(tmp_path):
    async def prova(b: Banco) -> None:
        b.repository.salva(replace(analisi_sintetiche(1)[0], id="b1", embedding=None,
                                   stato=StatoAnalisi.NON_ANALIZZABILE, dimensione=100))
        await b.pipeline.giro()
        assert b.pipeline.in_coda() == 0
        b.catalogo.aggiungi(_brano("b1", dimensione=200), FILE)
        await b.pipeline.giro()
        await b.finisci_coda()
        a = b.repository.trova("b1")
        assert a is not None and a.stato is StatoAnalisi.ANALIZZATO and a.dimensione == 200
    _con_pipeline(prova, tmp_path, "b1")


def test_il_numero_in_coda_si_legge(tmp_path):
    async def prova() -> None:
        b = Banco(tmp_path, "b1", "b2", "b3")      # senza avvia: la coda non si svuota
        await b.pipeline.giro()
        assert b.pipeline.in_coda() == 3
        await b.pipeline.giro()                     # un secondo giro non li accoda due volte
        assert b.pipeline.in_coda() == 3
    asyncio.run(prova())


# Orfani e riconciliazione

def _giro_senza_processo(temp: Path, preparazione: Callable[[Banco], None]) -> Banco:
    b = Banco(temp)
    preparazione(b)
    asyncio.run(b.pipeline.giro())
    return b


def test_brano_sparito_diventa_orfano(tmp_path):
    b = _giro_senza_processo(tmp_path, lambda b: b.repository.salva(analisi_sintetiche(1)[0]))
    a = b.repository.trova("s0000")
    assert a is not None and a.stato is StatoAnalisi.ORFANO and a.orfana_dal == ADESSO
    assert b.osservatore.rimosse == ["s0000"]


def test_brano_spostato_riprende_l_analisi_orfana(tmp_path):
    vecchia = _orfana("vecchio", 3, artista="A", titolo="T", durata=200.0)

    def prepara(b: Banco) -> None:
        b.repository.salva(vecchia)
        b.catalogo.aggiungi(_brano("nuovo", "A", "T", 200.8), FILE)
    b = _giro_senza_processo(tmp_path, prepara)
    assert b.pipeline.in_coda() == 0
    assert b.repository.trova("vecchio") is None
    a = b.repository.trova("nuovo")
    assert a is not None and a.stato is StatoAnalisi.ANALIZZATO and a.orfana_dal is None
    assert a.embedding is not None and vecchia.embedding is not None
    assert np.array_equal(a.embedding, vecchia.embedding)


def test_brano_con_durata_diversa_non_riprende_l_orfana(tmp_path):
    def prepara(b: Banco) -> None:
        b.repository.salva(_orfana("vecchio", 3, artista="A", titolo="T", durata=200.0))
        b.catalogo.aggiungi(_brano("nuovo", "A", "T", 201.5), FILE)
    b = _giro_senza_processo(tmp_path, prepara)
    assert b.pipeline.in_coda() == 1
    assert b.stato("vecchio") is StatoAnalisi.ORFANO


def test_brano_ricomparso_con_lo_stesso_id_esce_dagli_orfani(tmp_path):
    def prepara(b: Banco) -> None:
        b.repository.salva(_orfana("b1", 3))
        b.catalogo.aggiungi(_brano("b1"), FILE)
    b = _giro_senza_processo(tmp_path, prepara)
    assert b.pipeline.in_coda() == 0
    assert b.stato("b1") is StatoAnalisi.ANALIZZATO


def test_orfane_piu_vecchie_di_30_giorni_cancellate(tmp_path):
    def prepara(b: Banco) -> None:
        b.repository.salva(_orfana("vecchia", 31))
        b.repository.salva(_orfana("recente", 29))
    b = _giro_senza_processo(tmp_path, prepara)
    assert b.repository.trova("vecchia") is None
    assert b.stato("recente") is StatoAnalisi.ORFANO


# anticipa

def test_anticipa_ritorna_quando_l_analisi_e_salvata(tmp_path):
    async def prova(b: Banco) -> None:
        await b.pipeline.anticipa("b1", tempo_max=30)
        assert b.stato("b1") is StatoAnalisi.ANALIZZATO
        await b.pipeline.anticipa("b1", tempo_max=0)   # già analizzato: ritorna subito
    _con_pipeline(prova, tmp_path, "b1")


def test_anticipa_brano_sconosciuto(tmp_path):
    async def prova(b: Banco) -> None:
        with pytest.raises(BranoSconosciuto):
            await b.pipeline.anticipa("nessuno", tempo_max=5)
    _con_pipeline(prova, tmp_path)


def test_anticipa_brano_gia_fallito_risponde_subito(tmp_path):
    async def prova(b: Banco) -> None:
        b.repository.salva(replace(analisi_sintetiche(1)[0], id="b1", embedding=None,
                                   stato=StatoAnalisi.NON_ANALIZZABILE, filtro_fallito="decodifica",
                                   motivo="file rotto"))
        with pytest.raises(NonAnalizzabile, match="file rotto"):
            await b.pipeline.anticipa("b1", tempo_max=0)
    _con_pipeline(prova, tmp_path, "b1")


def test_anticipa_che_fallisce_durante_l_analisi(tmp_path):
    async def prova(b: Banco) -> None:
        with pytest.raises(NonAnalizzabile):
            await b.pipeline.anticipa("rotto", tempo_max=30)
    _con_pipeline(prova, tmp_path, "rotto")


def test_anticipa_scaduto_l_analisi_continua(tmp_path):
    async def prova(b: Banco) -> None:
        with pytest.raises(AnalisiInCorso):
            await b.pipeline.anticipa("lento", tempo_max=0.1)
        await b.finisci_coda()
        assert b.stato("lento") is StatoAnalisi.ANALIZZATO
    _con_pipeline(prova, tmp_path, "lento")


def test_anticipa_passa_davanti_alla_coda_normale(tmp_path):
    async def prova(b: Banco) -> None:
        await b.pipeline.giro()
        await b.pipeline.anticipa("ultimo", tempo_max=30)
        # «ultimo» è stato accodato per ultimo: è già salvato mentre gli altri attendono ancora
        assert b.pipeline.in_coda() > 0
        await b.finisci_coda()
    _con_pipeline(prova, tmp_path, "lento", "b1", "b2", "b3", "ultimo")


def test_avvia_con_intervallo_fa_subito_il_primo_giro(tmp_path):
    async def esegui() -> None:
        b = Banco(tmp_path, "b1")
        b.pipeline.avvia(giro_minuti=60)
        try:
            while b.stato("b1") is not StatoAnalisi.ANALIZZATO:
                await asyncio.sleep(0.05)
        finally:
            await b.pipeline.ferma()
    asyncio.run(asyncio.wait_for(esegui(), timeout=60))


# Filtro 1: un brano che non si scarica non si segna e si riprova al giro dopo

def test_brano_sparito_prima_dello_scarico(tmp_path):
    async def prova(b: Banco) -> None:
        b.catalogo.aggiungi(_brano("senza_file"))
        with pytest.raises(BranoSconosciuto):
            await b.pipeline.anticipa("senza_file", tempo_max=30)
        assert b.repository.trova("senza_file") is None
        assert list(tmp_path.iterdir()) == []
    _con_pipeline(prova, tmp_path)


def test_server_spento_durante_lo_scarico(tmp_path):
    async def prova() -> None:
        b = Banco(tmp_path, "b1")
        await b.pipeline.giro()
        b.catalogo.raggiungibile = False
        b.pipeline.avvia()
        try:
            await b.finisci_coda()
            assert b.repository.trova("b1") is None
            b.catalogo.raggiungibile = True
            await b.pipeline.giro()
            assert b.pipeline.in_coda() == 1
        finally:
            await b.pipeline.ferma()
    asyncio.run(asyncio.wait_for(prova(), timeout=60))


def test_orfana_tornata_al_suo_id_non_va_al_doppione(tmp_path):
    def prepara(b: Banco) -> None:
        b.repository.salva(_orfana("vecchio", 3, artista="A", titolo="T", durata=200.0))
        b.catalogo.aggiungi(_brano("doppione", "A", "T", 200.0), FILE)
        b.catalogo.aggiungi(_brano("vecchio", "A", "T", 200.0), FILE)
    b = _giro_senza_processo(tmp_path, prepara)
    assert b.stato("vecchio") is StatoAnalisi.ANALIZZATO
    assert b.pipeline.in_coda() == 1      # il doppione si analizza
