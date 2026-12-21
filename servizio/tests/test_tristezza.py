"""Test della soglia di tristezza nelle due direzioni."""
from __future__ import annotations

import pytest

from flowradio.dominio.tipi import Direzione
from flowradio.nucleo.tristezza import soglia_tristezza


def test_tranquillo_limita_a_p_sad_piu_tau():
    assert soglia_tristezza(0.30, Direzione.TRANQUILLO, 0.10) == pytest.approx(0.40)


def test_energico_non_ha_limite():
    assert soglia_tristezza(0.30, Direzione.ENERGICO, 0.10) is None
