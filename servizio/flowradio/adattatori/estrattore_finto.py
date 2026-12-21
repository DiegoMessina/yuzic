"""EstrattoreFinto e analisi sintetiche: descrittori deterministici senza Essentia né modelli.

Lo stesso file dà sempre gli stessi vettori e le stesse stime, così i test degli altri componenti
non cambiano da un'esecuzione all'altra.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.tipi import Stime

DIMENSIONE_EMBEDDING = 200
CAMPIONI = 16_000          # un secondo a 16 kHz basta a un finto
VERSIONE_FINTA = "finto-1"


def _generatore(dati: bytes) -> np.random.Generator:
    return np.random.default_rng(int.from_bytes(hashlib.sha256(dati).digest()[:8], "big"))


class EstrattoreFinto:
    def decodifica(self, file: str) -> np.ndarray:
        """Un file che non si legge solleva OSError, come farebbe il decodificatore vero."""
        return _generatore(Path(file).read_bytes()).uniform(-1, 1, CAMPIONI).astype(np.float32)

    def estrai(self, audio: np.ndarray) -> np.ndarray:
        return _generatore(audio.tobytes()).standard_normal(DIMENSIONE_EMBEDDING).astype(np.float32)

    def stima(self, embedding: np.ndarray) -> Stime:
        g = _generatore(embedding.tobytes())
        return Stime(arousal=float(g.uniform(1, 9)), valenza=float(g.uniform(1, 9)), p_sad=float(g.uniform(0, 1)))


def analisi_sintetiche(n: int) -> list[AnalisiBrano]:
    """n analisi «analizzato» con arousal (1–9) e p_sad (0–1) distribuiti in modo uniforme,
    senza pari merito e senza legami tra loro o con l'ordine degli ID."""
    g = np.random.default_rng(0)
    gradini = (np.arange(n) + 0.5) / n          # n valori equidistanti in (0, 1)
    arousal = 1 + 8 * g.permutation(gradini)
    p_sad = g.permutation(gradini)
    momento = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [AnalisiBrano(
        id=f"s{i:04d}", artista=f"Artista {i % 7}", titolo=f"Brano {i}", durata=180.0 + i, mbid=None,
        dimensione=1_000_000 + i, embedding=g.standard_normal(DIMENSIONE_EMBEDDING).astype(np.float32),
        arousal=float(arousal[i]), valenza=float(g.uniform(1, 9)), p_sad=float(p_sad[i]),
        versione_modello=VERSIONE_FINTA, stato=StatoAnalisi.ANALIZZATO, filtro_fallito=None, motivo=None,
        analizzata_il=momento, orfana_dal=None) for i in range(n)]
