"""Test del tratto decodificato dall'EstrattoreEssentia (i modelli si provano a mano nel contenitore)."""
from __future__ import annotations

from flowradio.adattatori.essentia import FINE_BRANO, e_opus, tratto_centrale


def test_brano_lungo_prende_i_60_secondi_centrali():
    assert tratto_centrale(240.0) == (90.0, 150.0)


def test_brano_corto_si_prende_tutto():
    assert tratto_centrale(45.0) == (0.0, FINE_BRANO)
    assert tratto_centrale(60.0) == (0.0, FINE_BRANO)


def test_durata_sconosciuta_prende_tutto_il_file():
    assert tratto_centrale(0.0) == (0.0, FINE_BRANO)


def test_opus_riconosciuto_dall_intestazione(tmp_path):
    ogg_opus = tmp_path / "a.opus"
    ogg_opus.write_bytes(b"OggS\x00\x02" + bytes(22) + b"OpusHead\x01\x01")
    ogg_vorbis = tmp_path / "b.ogg"
    ogg_vorbis.write_bytes(b"OggS\x00\x02" + bytes(22) + b"\x01vorbis")
    assert e_opus(str(ogg_opus))
    assert not e_opus(str(ogg_vorbis))
