"""Test dell'EstrattoreFinto e delle analisi sintetiche."""
from __future__ import annotations

import numpy as np
import pytest

from flowradio.adattatori.catalogo_memoria import DATI_DI_PROVA
from flowradio.adattatori.estrattore_finto import EstrattoreFinto, analisi_sintetiche
from flowradio.dominio.analisi import StatoAnalisi


def _descrittori(file):
    e = EstrattoreFinto()
    embedding = e.estrai(e.decodifica(str(file)))
    return embedding, e.stima(embedding)


def test_stesso_file_stessi_descrittori():
    v1, s1 = _descrittori(DATI_DI_PROVA / "esempio_1.wav")
    v2, s2 = _descrittori(DATI_DI_PROVA / "esempio_1.wav")
    assert v1.shape == (200,) and v1.dtype == np.float32
    assert np.array_equal(v1, v2) and s1 == s2


def test_file_diversi_descrittori_diversi():
    v1, s1 = _descrittori(DATI_DI_PROVA / "esempio_1.wav")
    v2, s2 = _descrittori(DATI_DI_PROVA / "esempio_2.wav")
    assert not np.array_equal(v1, v2) and s1 != s2


def test_stime_negli_intervalli_dei_modelli():
    for i in (1, 2, 3):
        _, s = _descrittori(DATI_DI_PROVA / f"esempio_{i}.wav")
        assert 1 <= s.arousal <= 9 and 1 <= s.valenza <= 9 and 0 <= s.p_sad <= 1


def test_file_mancante_fallisce_alla_decodifica(tmp_path):
    with pytest.raises(OSError):
        EstrattoreFinto().decodifica(str(tmp_path / "non-esiste.wav"))


def test_analisi_sintetiche_complete_e_deterministiche():
    analisi = analisi_sintetiche(40)
    assert len(analisi) == 40 and len({a.id for a in analisi}) == 40
    for a in analisi:
        assert a.stato is StatoAnalisi.ANALIZZATO
        assert a.embedding.shape == (200,) and a.embedding.dtype == np.float32
    di_nuovo = analisi_sintetiche(40)
    assert [a.id for a in analisi] == [a.id for a in di_nuovo]
    assert all(np.array_equal(a.embedding, b.embedding) and a.arousal == b.arousal and a.p_sad == b.p_sad
               for a, b in zip(analisi, di_nuovo))


def test_analisi_sintetiche_ben_distribuite():
    analisi = analisi_sintetiche(40)
    arousal = np.array([a.arousal for a in analisi])
    p_sad = np.array([a.p_sad for a in analisi])
    assert len(set(arousal)) == 40 and len(set(p_sad)) == 40   # nessun pari merito
    for valori, (basso, alto) in ((arousal, (1, 9)), (p_sad, (0, 1))):
        quarti = np.histogram(valori, bins=4, range=(basso, alto))[0]
        assert list(quarti) == [10, 10, 10, 10]
    assert abs(np.corrcoef(arousal, p_sad)[0, 1]) < 0.5        # non legate tra loro
    assert abs(np.corrcoef(arousal, np.arange(40))[0, 1]) < 0.5  # né all'ordine degli ID


def test_zero_analisi_sintetiche():
    assert analisi_sintetiche(0) == []
