"""IndiceVettori: vettori delle analisi, percentili di energia e ricerca dei vicini.

I vicini si cercano col coseno sugli embedding «sbiancati» (PCA whitening): negli embedding di
MusiCNN 5 direzioni su 200 hanno l'81% della varianza, e il coseno diretto guarda quasi solo quelle.
Sotto MIN_BRANI non ci sono abbastanza brani per stimare le direzioni e si usa il coseno diretto.

Contiene solo le analisi «analizzato». Si riempie da `tutte()` del repository e, una volta
iscritto come osservatore, segue le analisi salvate e rimosse. La matrice e i percentili si
ricostruiscono alla prima domanda dopo una modifica, così un giro che salva cento analisi di fila
non ricalcola tutto cento volte.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from flowradio.dominio.analisi import AnalisiBrano, StatoAnalisi
from flowradio.dominio.errori import BranoNonAnalizzato

if TYPE_CHECKING:
    from flowradio.dominio.tipi import Fascia
    from flowradio.porte.repository import RepositoryAnalisi

# estremi della fascia inclusi anche quando chi la calcola sbaglia all'ultima cifra (0,6 − 0,05 = 0,5499…)
TOLLERANZA = 1e-9
# Misurati su 5926 brani veri, contando i vicini dello stesso artista: con meno di 800 brani circa lo
# sbiancamento peggiora i vicini, da 1500 in su li migliora; oltre le 100 componenti cambia poco.
MIN_BRANI = 1000
COMPONENTI = 100


@dataclass(frozen=True)
class _Voce:
    vettore: np.ndarray   # l'embedding com'è
    arousal: float
    p_sad: float


class IndiceVettori:
    def __init__(self, repository: RepositoryAnalisi) -> None:
        self._voci: dict[str, _Voce] = {}
        # ricostruiti da _ricostruisci alla prima domanda dopo una modifica
        self._da_ricostruire = True
        self._matrice = np.empty((0, 0), dtype=np.float32)
        self._ids: list[str] = []
        self._righe: dict[str, int] = {}
        self._percentili = np.empty(0)
        self._p_sad = np.empty(0)
        for a in repository.tutte():
            self.analisi_salvata(a)

    # --- osservatore del repository ---

    def analisi_salvata(self, a: AnalisiBrano) -> None:
        # un valore mancante o NaN darebbe percentili e coseni senza senso: il brano resta fuori
        if (a.stato is not StatoAnalisi.ANALIZZATO or a.embedding is None or a.arousal is None
                or a.p_sad is None or not np.isfinite([a.arousal, a.p_sad]).all()
                or not np.isfinite(a.embedding).all()):
            self.analisi_rimossa(a.id)
            return
        self._voci[a.id] = _Voce(np.asarray(a.embedding, dtype=np.float32), a.arousal, a.p_sad)
        self._da_ricostruire = True

    def analisi_rimossa(self, id: str) -> None:
        if self._voci.pop(id, None) is not None:
            self._da_ricostruire = True

    # --- domande ---

    def contiene(self, id: str) -> bool:
        return id in self._voci

    def percentile(self, id: str) -> float:
        """Posizione nell'ordinamento dell'arousal / (N − 1): il più calmo 0, il più energico 1;
        i pari merito hanno la stessa posizione; con un solo brano 0,5."""
        riga = self._riga(id)
        return float(self._percentili[riga])

    def p_sad(self, id: str) -> float:
        return self._voce(id).p_sad

    def vicini(self, id: str, k: int, fascia: Fascia | None = None, escludi: frozenset[str] = frozenset(),
               p_max: float | None = None) -> list[str]:
        """Al più k ID per coseno decrescente (a pari coseno l'ID più basso), senza `id`.
        I filtri scelgono i candidati prima del prodotto; lista vuota se non ne resta nessuno."""
        riga = self._riga(id)
        candidati = np.ones(len(self._ids), dtype=bool)
        candidati[riga] = False
        for e in escludi:
            if e in self._righe:
                candidati[self._righe[e]] = False
        if fascia is not None:
            candidati &= (self._percentili >= fascia.da - TOLLERANZA) & (self._percentili <= fascia.a + TOLLERANZA)
        if p_max is not None:
            candidati &= self._p_sad <= p_max
        righe = np.flatnonzero(candidati)
        coseni = self._matrice[righe] @ self._matrice[riga]
        ordine = np.argsort(-coseni, kind="stable")[:max(k, 0)]   # righe in ordine di ID: stabile = ID più basso
        return [self._ids[i] for i in righe[ordine]]

    def somiglianze(self, id: str, altri: list[str]) -> list[float]:
        """Il coseno fra `id` e ognuno di `altri`, nello stesso ordine: da −1 a 1, 1 = stesso suono.
        Con gli embedding sbiancati due brani a caso stanno intorno a 0."""
        riga = self._riga(id)
        coseni = self._matrice[[self._riga(a) for a in altri]] @ self._matrice[riga]
        # float32 può sbordare di un'inezia da [−1, 1]
        return [float(c) for c in np.clip(coseni, -1.0, 1.0)]

    # --- interni ---

    def _voce(self, id: str) -> _Voce:
        voce = self._voci.get(id)
        if voce is None:
            raise BranoNonAnalizzato(f"il brano {id} non è nell'indice")
        return voce

    def _riga(self, id: str) -> int:
        self._voce(id)
        if self._da_ricostruire:
            self._ricostruisci()
        return self._righe[id]

    def _ricostruisci(self) -> None:
        self._ids = sorted(self._voci)
        self._righe = {id: i for i, id in enumerate(self._ids)}
        voci = [self._voci[id] for id in self._ids]
        vettori = np.stack([v.vettore for v in voci])
        self._matrice = _norma_uno(_sbianca(vettori) if len(voci) >= MIN_BRANI else vettori)
        self._p_sad = np.array([v.p_sad for v in voci])
        arousal = np.array([v.arousal for v in voci])
        posizioni = np.searchsorted(np.sort(arousal), arousal, side="left")
        n = len(voci)
        self._percentili = posizioni / (n - 1) if n > 1 else np.full(n, 0.5)
        self._da_ricostruire = False


def _norma_uno(vettori: np.ndarray) -> np.ndarray:
    """Ogni riga con norma 1; una riga tutta zero resta zero."""
    norme = np.linalg.norm(vettori, axis=1, keepdims=True)
    return (vettori / np.where(norme > 0, norme, 1)).astype(np.float32)


def _sbianca(vettori: np.ndarray) -> np.ndarray:
    """I vettori centrati e proiettati sulle direzioni principali, tutte portate alla stessa varianza."""
    centrati = vettori - vettori.mean(axis=0, dtype=np.float64)
    autovalori, direzioni = np.linalg.eigh(centrati.T @ centrati)   # dal più piccolo al più grande
    # le direzioni in cui i brani non differiscono sono solo rumore numerico: amplificarlo no
    buone = np.flatnonzero(autovalori > autovalori[-1] * 1e-9)[-COMPONENTI:]
    return centrati @ (direzioni[:, buone] / np.sqrt(autovalori[buone]))
