"""Test di IndiceVettori e RicercaSimili sui dati sintetici e su analisi costruite a mano."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from flowradio.adattatori.estrattore_finto import analisi_sintetiche
from flowradio.adattatori.repository_memoria import RepositoryInMemoria
from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import BranoNonAnalizzato, NessunSimile
from flowradio.dominio.tipi import Fascia
from flowradio.nucleo import indice as modulo_indice
from flowradio.nucleo.indice import IndiceVettori
from flowradio.nucleo.ricerca import RicercaSimili

BASE = analisi_sintetiche(1)[0]


def _analisi(id: str, direzione: tuple[float, ...] = (1.0,), *, arousal: float = 5.0, p_sad: float = 0.5,
             stato: StatoAnalisi = StatoAnalisi.ANALIZZATO) -> AnalisiBrano:
    """Embedding con le prime componenti uguali a `direzione` e le altre a zero."""
    embedding = np.zeros(200, dtype=np.float32)
    embedding[:len(direzione)] = direzione
    return replace(BASE, id=id, embedding=embedding, arousal=arousal, p_sad=p_sad, stato=stato)


def _indice(*analisi: AnalisiBrano) -> IndiceVettori:
    repository = RepositoryInMemoria()
    for a in analisi:
        repository.salva(a)
    return IndiceVettori(repository)


def _vicino_al_seme() -> IndiceVettori:
    """Coseni con «seme»: a 1, b ≈ 0,99, c ≈ 0,89, d ≈ 0,71, e 0; arousal crescente da seme a e."""
    return _indice(
        _analisi("seme", (1, 0), arousal=1, p_sad=0.1),
        _analisi("a", (3, 0), arousal=2, p_sad=0.9),     # stessa direzione, norma diversa
        _analisi("b", (1, 0.1), arousal=3, p_sad=0.2),
        _analisi("c", (1, 0.5), arousal=4, p_sad=0.3),
        _analisi("d", (1, 1), arousal=5, p_sad=0.4),
        _analisi("e", (0, 1), arousal=6, p_sad=0.5))


# --- somiglianze ---

def test_somiglianze_sono_i_coseni_nell_ordine_chiesto():
    assert _vicino_al_seme().somiglianze("seme", ["e", "a", "d"]) == pytest.approx([0, 1, 0.7071], abs=1e-4)


def test_somiglianze_con_un_brano_fuori_dall_indice():
    with pytest.raises(BranoNonAnalizzato):
        _vicino_al_seme().somiglianze("seme", ["mai visto"])


# --- sbiancamento ---

def _libreria_schiacciata() -> list[AnalisiBrano]:
    """Due componenti enormi e diverse per tutti, e due gruppi distinti solo dalla terza, piccola."""
    caso = np.random.default_rng(0)
    return [_analisi(f"{'ab'[i % 2]}{i:03}",
                     (100 * caso.normal(), 100 * caso.normal(), (-1) ** i + 0.1 * caso.normal()))
            for i in range(200)]


def test_da_min_brani_in_su_contano_anche_le_componenti_piccole(monkeypatch: pytest.MonkeyPatch) -> None:
    def stesso_gruppo() -> float:
        analisi = _libreria_schiacciata()
        indice = _indice(*analisi)
        return float(np.mean([v[0] == a.id[0] for a in analisi for v in indice.vicini(a.id, 10)]))

    monkeypatch.setattr(modulo_indice, "MIN_BRANI", 201)
    senza = stesso_gruppo()
    monkeypatch.setattr(modulo_indice, "MIN_BRANI", 200)
    assert stesso_gruppo() > 0.85 > senza


def test_sbiancando_lo_stesso_suono_resta_a_uno_e_i_brani_a_caso_intorno_a_zero(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo_indice, "MIN_BRANI", 100)
    analisi = analisi_sintetiche(300)
    indice = _indice(*analisi, replace(analisi[0], id="copia"))
    assert indice.vicini(analisi[0].id, 1) == ["copia"]
    assert indice.somiglianze(analisi[0].id, ["copia"]) == pytest.approx([1], abs=1e-4)
    assert abs(np.mean(indice.somiglianze(analisi[0].id, [a.id for a in analisi[1:]]))) < 0.1


def test_sbiancare_brani_tutti_uguali_non_rompe_l_indice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo_indice, "MIN_BRANI", 3)
    indice = _indice(_analisi("a"), _analisi("b"), _analisi("c"))
    assert indice.vicini("a", 5) == ["b", "c"]
    assert indice.somiglianze("a", ["b"]) == [0]


# --- contenuto e aggiornamento ---

def test_contiene_solo_le_analizzate():
    indice = _indice(_analisi("a"), _analisi("n", stato=StatoAnalisi.NON_ANALIZZABILE),
                     _analisi("o", stato=StatoAnalisi.ORFANO))
    assert indice.contiene("a")
    assert not indice.contiene("n")
    assert not indice.contiene("o")
    assert not indice.contiene("mai visto")


def test_si_aggiorna_dalle_notifiche_del_repository():
    repository = RepositoryInMemoria()
    repository.salva(_analisi("seme", (1, 0)))
    indice = IndiceVettori(repository)
    repository.iscrivi(indice)

    repository.salva(_analisi("x", (1, 1)))
    repository.salva(_analisi("y", (0, 1)))
    assert indice.vicini("seme", 5) == ["x", "y"]

    repository.salva(_analisi("y", (1, 0.1)))            # rianalizzato: ora più vicino al seme
    assert indice.vicini("seme", 5) == ["y", "x"]

    repository.salva(_analisi("x", stato=StatoAnalisi.ORFANO))
    assert not indice.contiene("x")
    repository.rimuovi("y")
    assert not indice.contiene("y")
    assert indice.vicini("seme", 5) == []


def test_analizzata_risalvata_come_non_analizzabile_esce_dall_indice():
    repository = RepositoryInMemoria()
    repository.salva(_analisi("a"))
    indice = IndiceVettori(repository)
    repository.iscrivi(indice)
    repository.salva(_analisi("a", stato=StatoAnalisi.NON_ANALIZZABILE))
    assert not indice.contiene("a")


# --- percentile e p_sad ---

def test_percentile_dal_piu_calmo_al_piu_energico():
    indice = _indice(_analisi("medio", arousal=5), _analisi("calmo", arousal=2), _analisi("energico", arousal=8))
    assert indice.percentile("calmo") == 0
    assert indice.percentile("medio") == 0.5
    assert indice.percentile("energico") == 1


def test_percentile_pari_merito_alla_stessa_posizione():
    indice = _indice(_analisi("a", arousal=1), _analisi("b", arousal=2), _analisi("c", arousal=2),
                     _analisi("d", arousal=3))
    assert [indice.percentile(i) for i in "abcd"] == [0, pytest.approx(1 / 3), pytest.approx(1 / 3), 1]


def test_percentile_con_un_solo_brano_vale_un_mezzo():
    assert _indice(_analisi("solo")).percentile("solo") == 0.5


def test_percentile_si_ricalcola_quando_entra_un_brano():
    repository = RepositoryInMemoria()
    repository.salva(_analisi("a", arousal=1))
    repository.salva(_analisi("b", arousal=3))
    indice = IndiceVettori(repository)
    repository.iscrivi(indice)
    assert indice.percentile("b") == 1
    repository.salva(_analisi("c", arousal=9))
    assert indice.percentile("b") == 0.5


def test_percentili_sintetici_coprono_da_zero_a_uno():
    sintetiche = analisi_sintetiche(50)
    indice = _indice(*sintetiche)
    percentili = sorted(indice.percentile(a.id) for a in sintetiche)
    assert percentili == pytest.approx([i / 49 for i in range(50)])


def test_p_sad():
    assert _indice(_analisi("a", p_sad=0.25)).p_sad("a") == 0.25


@pytest.mark.parametrize("chiamata", [
    lambda i: i.percentile("ignoto"), lambda i: i.p_sad("ignoto"), lambda i: i.vicini("ignoto", 3)])
def test_brano_non_nell_indice_solleva_brano_non_analizzato(chiamata):
    indice = _indice(_analisi("a"), _analisi("n", stato=StatoAnalisi.NON_ANALIZZABILE))
    with pytest.raises(BranoNonAnalizzato):
        chiamata(indice)
    with pytest.raises(BranoNonAnalizzato):
        indice.vicini("n", 3)


# --- vicini ---

def test_vicini_per_coseno_decrescente_senza_il_brano_stesso():
    indice = _vicino_al_seme()
    assert indice.vicini("seme", 10) == ["a", "b", "c", "d", "e"]
    assert indice.vicini("seme", 2) == ["a", "b"]
    assert indice.vicini("seme", 0) == []


def test_vicini_dentro_la_fascia_estremi_inclusi():
    indice = _vicino_al_seme()                           # percentili: seme 0, a 0,2, b 0,4, c 0,6, d 0,8, e 1
    assert indice.vicini("seme", 10, fascia=Fascia(0.4, 0.8)) == ["b", "c", "d"]


def test_estremi_della_fascia_inclusi_nonostante_gli_arrotondamenti():
    indice = _indice(*[_analisi(f"x{i:02d}", arousal=i) for i in range(21)])   # percentili i/20
    q, delta = indice.percentile("x12"), 0.10                                  # q = 0,60
    fascia = Fascia(q - 3 / 2 * delta, q - delta / 2)                          # a = 0,5499…
    assert indice.vicini("x12", 10, fascia=fascia) == ["x09", "x10", "x11"]


def test_filtri_applicati_prima_di_scegliere_i_k():
    indice = _vicino_al_seme()
    assert indice.vicini("seme", 1, fascia=Fascia(0.7, 1.0)) == ["d"]
    assert indice.vicini("seme", 1, escludi=frozenset({"a", "b"})) == ["c"]
    assert indice.vicini("seme", 1, p_max=0.3) == ["b"]


def test_vicini_con_esclusi_e_soglia_di_tristezza():
    indice = _vicino_al_seme()
    assert indice.vicini("seme", 10, escludi=frozenset({"b", "d", "ignoto"})) == ["a", "c", "e"]
    assert indice.vicini("seme", 10, p_max=0.4) == ["b", "c", "d"]      # soglia inclusa


def test_vicini_lista_vuota_se_nessun_candidato():
    indice = _vicino_al_seme()
    assert indice.vicini("seme", 5, fascia=Fascia(0.1, 0.15)) == []
    assert _indice(_analisi("solo")).vicini("solo", 5) == []


def test_a_parita_di_coseno_vince_l_id_piu_basso():
    indice = _indice(_analisi("seme", (1, 0)), _analisi("z", (0, 1)), _analisi("m", (0, 2)),
                     _analisi("b", (0, 1)), _analisi("q", (1, 1)))
    assert indice.vicini("seme", 10) == ["q", "b", "m", "z"]


def test_analisi_con_valori_nan_resta_fuori_dall_indice():
    embedding_nan = _analisi("e", (1, 0))
    embedding_nan.embedding[5] = np.nan
    indice = _indice(_analisi("seme", (1, 0), arousal=1), _analisi("ok", (1, 1), arousal=2),
                     _analisi("a", arousal=float("nan")),
                     _analisi("p", p_sad=float("nan")), embedding_nan)
    assert [i for i in ("seme", "ok", "a", "p", "e") if indice.contiene(i)] == ["seme", "ok"]
    assert indice.percentile("ok") == 1


def test_rianalizzata_con_nan_esce_dall_indice():
    repository = RepositoryInMemoria()
    repository.salva(_analisi("a"))
    indice = IndiceVettori(repository)
    repository.iscrivi(indice)
    repository.salva(_analisi("a", arousal=float("nan")))
    assert not indice.contiene("a")


def test_vettore_nullo_non_rompe_l_indice():
    indice = _indice(_analisi("seme", (1, 0)), _analisi("nullo", (0,)), _analisi("x", (1, 1)))
    assert indice.vicini("seme", 10) == ["x", "nullo"]
    assert indice.vicini("nullo", 10) == ["seme", "x"]


def test_vicini_sintetici_coincidono_con_il_calcolo_diretto():
    sintetiche = analisi_sintetiche(40)
    indice = _indice(*sintetiche)
    seme = sintetiche[7]
    coseno = {a.id: float(a.embedding @ seme.embedding / np.linalg.norm(a.embedding) / np.linalg.norm(seme.embedding))
              for a in sintetiche if a.id != seme.id}
    attesi = sorted(coseno, key=lambda i: (-coseno[i], i))[:10]
    assert indice.vicini(seme.id, 10) == attesi


# --- RicercaSimili ---

def test_simili_fino_a_n_nell_ordine_dell_indice():
    ricerca = RicercaSimili(_vicino_al_seme())
    assert ricerca.simili("seme", 3) == ["a", "b", "c"]
    assert ricerca.simili("seme", 20) == ["a", "b", "c", "d", "e"]


def test_simili_senza_gli_esclusi():
    ricerca = RicercaSimili(_vicino_al_seme())
    assert ricerca.simili("seme", 2, frozenset({"a", "c"})) == ["b", "d"]


def test_nessun_candidato_solleva_nessun_simile():
    ricerca = RicercaSimili(_vicino_al_seme())
    with pytest.raises(NessunSimile):
        ricerca.simili("seme", 5, frozenset("abcde"))
    with pytest.raises(NessunSimile):
        RicercaSimili(_indice(_analisi("solo"))).simili("solo", 5)


def test_simili_su_seme_non_analizzato_solleva_brano_non_analizzato():
    with pytest.raises(BranoNonAnalizzato):
        RicercaSimili(_vicino_al_seme()).simili("ignoto", 5)
