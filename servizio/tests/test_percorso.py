"""Test di PianificatorePercorso su analisi costruite a mano e sui dati sintetici."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from flowradio.adattatori.estrattore_finto import analisi_sintetiche
from flowradio.adattatori.repository_memoria import RepositoryInMemoria
from flowradio.dominio.analisi import AnalisiBrano
from flowradio.dominio.errori import BranoNonAnalizzato, FasciaVuota
from flowradio.dominio.tipi import Direzione
from flowradio.nucleo.indice import IndiceVettori
from flowradio.nucleo.percorso import PianificatorePercorso

BASE = analisi_sintetiche(1)[0]


def _analisi(id: str, embedding: np.ndarray, *, arousal: float, p_sad: float) -> AnalisiBrano:
    return replace(BASE, id=id, embedding=embedding.astype(np.float32), arousal=arousal, p_sad=p_sad)


def _angolo(gradi: float) -> np.ndarray:
    """Vettore nel piano delle prime due componenti: il coseno tra due brani dipende solo
    dalla differenza degli angoli."""
    v = np.zeros(200)
    v[0], v[1] = math.cos(math.radians(gradi)), math.sin(math.radians(gradi))
    return v


def _asse(i: int) -> np.ndarray:
    v = np.zeros(200)
    v[i] = 1.0
    return v


def _indice(analisi: list[AnalisiBrano]) -> IndiceVettori:
    repository = RepositoryInMemoria()
    for a in analisi:
        repository.salva(a)
    return IndiceVettori(repository)


def _esempio_progettazione() -> IndiceVettori:
    """Tabella 13 del documento di progettazione con 101 brani, così percentile = posizione/100.
    I brani dell'esempio stanno nel piano (0°, 1°): più vicini gli angoli, più simili i brani.
    Gli altri 93 riempiono le posizioni rimaste, ortogonali a tutti e troppo tristi per i passi."""
    esempio = {  # id: (q, angolo, p_sad)
        "s0": (0.62, 0, 0.20),
        "A": (0.55, 10, 0.18),
        "B": (0.50, 15, 0.41),   # più simile di D ad A, ma troppo triste
        "C": (0.52, 40, 0.25),
        "D": (0.46, 20, 0.22),
        "E": (0.42, 50, 0.12),
        "F": (0.38, 30, 0.29),
        "G": (0.33, 25, 0.35),   # più simile di F a D, ma troppo triste
    }
    analisi = [_analisi(id, _angolo(angolo), arousal=round(q * 100), p_sad=p_sad)
               for id, (q, angolo, p_sad) in esempio.items()]
    occupate = {round(q * 100) for q, _, _ in esempio.values()}
    libere = [p for p in range(101) if p not in occupate]
    analisi += [_analisi(f"r{p:03d}", _asse(2 + i), arousal=p, p_sad=0.90) for i, p in enumerate(libere)]
    return _indice(analisi)


def test_esempio_del_documento_di_progettazione():
    pianificatore = PianificatorePercorso(_esempio_progettazione(), delta=0.10, tau=0.10)

    brani = pianificatore.percorso("s0", Direzione.TRANQUILLO)

    assert brani[:3] == ["A", "D", "F"]
    # i 17 simili a F non hanno il limite di tristezza: G e B, scartati nei passi, tornano qui
    assert brani[3:7] == ["G", "C", "B", "E"]
    assert len(brani) == 20
    assert "s0" not in brani
    assert len(set(brani)) == 20


def test_senza_limite_di_tristezza_i_passi_prendono_il_piu_simile():
    # energico non ha p_max: il primo passo può essere più triste della partenza
    indice = _indice([
        _analisi("seme", _angolo(0), arousal=0, p_sad=0.0),
        _analisi("triste", _angolo(5), arousal=1, p_sad=1.0),
        _analisi("allegro", _angolo(40), arousal=1, p_sad=0.0),
        *[_analisi(f"x{i}", _angolo(10 * i), arousal=1 + i, p_sad=0.0) for i in range(1, 9)],
    ])
    pianificatore = PianificatorePercorso(indice, delta=0.10, tau=0.10)

    assert pianificatore.percorso("seme", Direzione.ENERGICO)[0] == "triste"
    with pytest.raises(FasciaVuota):
        # stessi brani, ma più tranquillo dal brano più calmo
        pianificatore.percorso("seme", Direzione.TRANQUILLO)


def _scala(n: int) -> IndiceVettori:
    """n brani con energia crescente: «b<i>» ha percentile i/(n−1); suoni tutti diversi."""
    return _indice([_analisi(f"b{i:02d}", _asse(i), arousal=i, p_sad=0.0) for i in range(n)])


def test_fascia_vuota_si_allarga_una_volta_fino_a_cinque_mezzi_delta():
    # 11 brani: percentili a 0,1 di distanza; con δ = 0,05 la fascia [0,025; 0,075] è sempre vuota,
    # allargata a [0,025; 0,125] contiene il brano accanto
    pianificatore = PianificatorePercorso(_scala(11), delta=0.05, tau=0.10)

    brani = pianificatore.percorso("b10", Direzione.TRANQUILLO)

    assert brani[:3] == ["b09", "b08", "b07"]
    # suoni tutti ortogonali: a pari coseno vince l'ID più basso
    assert brani[3:] == ["b00", "b01", "b02", "b03", "b04", "b05", "b06"]


def test_fascia_vuota_anche_dopo_l_allargamento():
    # δ = 0,02: anche allargata a 5/2δ = 0,05 la fascia non arriva al brano accanto (0,1)
    pianificatore = PianificatorePercorso(_scala(11), delta=0.02, tau=0.10)

    with pytest.raises(FasciaVuota):
        pianificatore.percorso("b05", Direzione.ENERGICO)


def test_l_allargamento_non_torna_verso_il_brano_precedente():
    # da b05 più energico: b04 è più vicino per energia ma va nella direzione sbagliata
    pianificatore = PianificatorePercorso(_scala(11), delta=0.05, tau=0.10)

    assert pianificatore.percorso("b05", Direzione.ENERGICO)[:3] == ["b06", "b07", "b08"]


def test_gli_esclusi_non_entrano_ne_nei_passi_ne_nei_simili():
    pianificatore = PianificatorePercorso(_scala(11), delta=0.10, tau=0.10)

    brani = pianificatore.percorso("b00", Direzione.ENERGICO, escludi=frozenset({"b01", "b09"}))

    assert brani[:3] == ["b02", "b03", "b04"]
    assert "b01" not in brani and "b09" not in brani
    assert len(brani) == 3 + 5


def test_brano_non_nell_indice():
    with pytest.raises(BranoNonAnalizzato):
        PianificatorePercorso(_scala(3), delta=0.10, tau=0.10).percorso("ignoto", Direzione.ENERGICO)


def test_stesso_ingresso_stessa_lista():
    analisi = analisi_sintetiche(300)
    escludi = frozenset({"s0007", "s0042"})

    def percorso() -> list[str]:
        return PianificatorePercorso(_indice(analisi), delta=0.10, tau=0.10).percorso(
            "s0100", Direzione.TRANQUILLO, escludi)

    primo = percorso()
    assert len(primo) == 20
    assert percorso() == primo
