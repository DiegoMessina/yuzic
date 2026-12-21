"""Test del ProcessoDiLavoro con una catena di filtri finta.

Il nome del file dice al filtro finto che cosa fare: «rotto» solleva un errore, «crolla» fa cadere
il processo, «lento» dura mezzo secondo, «forma» fa uscire dall'ultimo filtro un dizionario
incompleto.
"""
from __future__ import annotations

import asyncio
import os
import time

from flowradio.lavoro.processo import ProcessoDiLavoro
from flowradio.porte.estrattore import Descrittori, ErroreLavoro, Lavoro


class FiltroFinto:
    def __init__(self, nome: str) -> None:
        self.nome = nome

    def elabora(self, ingresso):
        if "rotto" in ingresso:
            raise ValueError("file rotto")
        if "crolla" in ingresso:
            os._exit(1)
        if "lento" in ingresso:
            time.sleep(0.5)
        return ingresso


class StimaFinta:
    nome = "stima"

    def elabora(self, ingresso):
        if "forma" in ingresso:
            return {"embedding": [0.5] * 3}
        return {"embedding": [0.5] * 3, "arousal": 5.0, "valenza": 4.0, "p_sad": 0.2,
                "versione_modello": ingresso}


def crea_filtri_finti():
    return [FiltroFinto("decodifica"), FiltroFinto("estrai"), StimaFinta()]


def _esegui(lavori: list[Lavoro], attesa_dopo_il_primo: float = 0.0, attesi: int | None = None):
    """Invia i lavori e restituisce i risultati (uno per lavoro, salvo `attesi`) in ordine di arrivo."""
    attesi = attesi or len(lavori)
    async def prova():
        processo = ProcessoDiLavoro(crea_filtri_finti)
        processo.avvia()
        try:
            processo.invia(lavori[0])
            await asyncio.sleep(attesa_dopo_il_primo)
            for lavoro in lavori[1:]:
                processo.invia(lavoro)
            risultati = []
            async for r in processo.risultati():
                risultati.append(r)
                if len(risultati) == attesi:
                    return risultati
        finally:
            await processo.ferma()
    return asyncio.run(asyncio.wait_for(prova(), timeout=30))


def test_descrittori_dalla_catena():
    [r] = _esegui([Lavoro("b1", "file-b1", urgente=False)])
    assert r == Descrittori("b1", [0.5] * 3, 5.0, 4.0, 0.2, "file-b1")


def test_urgente_passa_davanti_ma_non_interrompe_quello_in_corso():
    risultati = _esegui([
        Lavoro("in-corso", "lento", urgente=False),
        Lavoro("normale", "n", urgente=False),
        Lavoro("urgente", "u", urgente=True),
    ], attesa_dopo_il_primo=0.1)
    assert [r.id for r in risultati] == ["in-corso", "urgente", "normale"]
    assert all(isinstance(r, Descrittori) for r in risultati)


def test_urgente_gia_in_attesa_si_sposta_davanti_senza_doppioni():
    risultati = _esegui([
        Lavoro("in-corso", "lento", urgente=False),
        Lavoro("altro", "a", urgente=False),
        Lavoro("chiesto", "c", urgente=False),
        Lavoro("chiesto", "c", urgente=True),
        Lavoro("ultimo", "u", urgente=False),
    ], attesa_dopo_il_primo=0.1, attesi=4)
    assert [r.id for r in risultati] == ["in-corso", "chiesto", "altro", "ultimo"]


def test_errore_di_un_filtro_porta_il_suo_nome():
    errore, dopo = _esegui([Lavoro("b1", "rotto", urgente=False), Lavoro("b2", "ok", urgente=False)])
    assert errore == ErroreLavoro("b1", "decodifica", "file rotto")
    assert isinstance(dopo, Descrittori) and dopo.id == "b2"


def test_processo_che_cade_riparte_senza_perdere_i_lavori_in_attesa():
    caduto, dopo = _esegui([Lavoro("b1", "crolla", urgente=False), Lavoro("b2", "ok", urgente=False)])
    assert isinstance(caduto, ErroreLavoro)
    assert (caduto.id, caduto.filtro) == ("b1", "processo")
    assert isinstance(dopo, Descrittori) and dopo.id == "b2"


def test_uscita_non_valida_dell_ultimo_filtro_porta_il_suo_nome():
    errore, dopo = _esegui([Lavoro("b1", "forma", urgente=False), Lavoro("b2", "ok", urgente=False)])
    assert isinstance(errore, ErroreLavoro)
    assert (errore.id, errore.filtro) == ("b1", "stima")
    assert isinstance(dopo, Descrittori) and dopo.id == "b2"
