"""Test dell'EstrattoreEssentia con un Essentia finto (i modelli si provano a mano nel contenitore)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from flowradio.adattatori.essentia import (
    EMOZIONI, FINE_BRANO, FREQUENZA, EstrattoreEssentia, e_opus, tratto_centrale)
from flowradio.dominio.errori import NonAnalizzabile


class EssentiaFinto(ModuleType):
    """Registra quale caricatore si usa; ogni campione di MonoLoader vale il secondo in cui cade."""

    def __init__(self, durata: float, durata_nei_metadati: float | None = None) -> None:
        super().__init__("essentia.standard")
        self.durata = durata
        self.durata_nei_metadati = durata if durata_nei_metadati is None else durata_nei_metadati
        self.chiamate: list[tuple[str, dict[str, Any]]] = []

    def MetadataReader(self, filename: str):
        return lambda: (None,) * 8 + (self.durata_nei_metadati,)

    def MonoLoader(self, **parametri: Any):
        self.chiamate.append(("MonoLoader", parametri))
        return lambda: np.repeat(np.arange(self.durata, dtype=np.float32), FREQUENZA)

    def EasyLoader(self, **parametri: Any):
        self.chiamate.append(("EasyLoader", parametri))
        return lambda: np.zeros(60 * FREQUENZA, dtype=np.float32)

    def TensorflowPredictMusiCNN(self, **parametri: Any):
        return lambda audio: np.zeros((1, 200), dtype=np.float32)

    def TensorflowPredict2D(self, graphFilename: str, output: str):
        uscite = [7.0, 3.0] if EMOZIONI in graphFilename else [0.8, 0.2]
        return lambda finestre: np.array([uscite] * len(finestre), dtype=np.float32)


def estrattore(monkeypatch: pytest.MonkeyPatch, finto: EssentiaFinto) -> EstrattoreEssentia:
    essentia = ModuleType("essentia")
    essentia.standard = finto   # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "essentia", essentia)
    monkeypatch.setitem(sys.modules, "essentia.standard", finto)
    return EstrattoreEssentia(Path("modelli"))


@pytest.fixture
def brano(tmp_path: Path) -> str:
    file = tmp_path / "a.flac"
    file.write_bytes(b"fLaC")
    return str(file)


def test_decodifica_taglia_i_60_secondi_centrali(monkeypatch, brano):
    finto = EssentiaFinto(durata=240)
    audio = estrattore(monkeypatch, finto).decodifica(brano)
    assert finto.chiamate == [
        ("MonoLoader", {"filename": brano, "sampleRate": 16_000, "resampleQuality": 2})]
    assert audio.size == 60 * FREQUENZA
    assert (audio[0], audio[-1]) == (90.0, 149.0)


@pytest.mark.parametrize("durata, nei_metadati", [(45, 45), (90, 0)])
def test_decodifica_prende_tutto_se_corto_o_senza_durata(monkeypatch, brano, durata, nei_metadati):
    finto = EssentiaFinto(durata, nei_metadati)
    assert estrattore(monkeypatch, finto).decodifica(brano).size == durata * FREQUENZA


def test_decodifica_oltre_i_20_minuti_non_tiene_in_memoria_il_brano(monkeypatch, brano):
    finto = EssentiaFinto(durata=1201)
    estrattore(monkeypatch, finto).decodifica(brano)
    assert finto.chiamate == [("EasyLoader", {
        "filename": brano, "sampleRate": 16_000, "startTime": 570.5, "endTime": 630.5})]


def test_decodifica_a_20_minuti_esatti_usa_monoloader(monkeypatch, brano):
    finto = EssentiaFinto(durata=1200)
    estrattore(monkeypatch, finto).decodifica(brano)
    assert [nome for nome, _ in finto.chiamate] == ["MonoLoader"]


def test_decodifica_senza_campioni_non_analizzabile(monkeypatch, brano):
    with pytest.raises(NonAnalizzabile):
        estrattore(monkeypatch, EssentiaFinto(durata=0)).decodifica(brano)


def test_decodifica_opus_non_passa_a_essentia(monkeypatch, tmp_path):
    opus = tmp_path / "a.opus"
    opus.write_bytes(b"OggS" + bytes(24) + b"OpusHead")
    finto = EssentiaFinto(durata=240)
    with pytest.raises(NonAnalizzabile):
        estrattore(monkeypatch, finto).decodifica(str(opus))
    assert finto.chiamate == []


def test_decodifica_file_non_letto_da_essentia_non_analizzabile(monkeypatch, brano):
    def errore(**parametri: Any):
        raise RuntimeError("Unsupported codec!")

    finto = EssentiaFinto(durata=240)
    monkeypatch.setattr(finto, "MonoLoader", errore)
    with pytest.raises(NonAnalizzabile):
        estrattore(monkeypatch, finto).decodifica(brano)


def test_stima_prima_colonna_arousal_seconda_valenza(monkeypatch):
    stime = estrattore(monkeypatch, EssentiaFinto(durata=0)).stima(np.zeros(200, dtype=np.float32))
    assert (stime.arousal, stime.valenza) == (7.0, 3.0)
    assert stime.p_sad == pytest.approx(0.2)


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
