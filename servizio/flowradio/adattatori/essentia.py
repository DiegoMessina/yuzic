"""EstrattoreEssentia: embedding, arousal, valenza e p_sad con tre modelli di Essentia.

Essentia si importa solo nel costruttore: il modulo resta importabile dove Essentia non c'è
(Windows, test con i finti).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from flowradio.dominio.errori import NonAnalizzabile
from flowradio.dominio.tipi import Stime

FREQUENZA = 16_000
TRATTO = 60.0              # secondi centrali analizzati
FINE_BRANO = 1e6           # endTime predefinito di EasyLoader: fino alla fine del file
DURATA_IN_MEMORIA = 1200.0   # oltre i 20 minuti il brano non si tiene in memoria per intero
QUALITA_RICAMPIONAMENTO = 2   # da 0 (migliore) a 4 (più veloce); 4 altera troppo gli embedding
EMBEDDING = "msd-musicnn-1"
EMOZIONI = "deam-msd-musicnn-2"
TRISTEZZA = "mood_sad-msd-musicnn-1"
VERSIONE_MODELLO = f"{EMBEDDING}+{EMOZIONI}+{TRISTEZZA}"


def tratto_centrale(durata: float) -> tuple[float, float]:
    """Inizio e fine dei 60 s centrali; un brano più corto (o senza durata nei metadati) si
    prende tutto."""
    if durata <= TRATTO:
        return 0.0, FINE_BRANO
    inizio = (durata - TRATTO) / 2
    return inizio, inizio + TRATTO


def e_opus(file: str) -> bool:
    """Riconosce l'opus (Ogg o Matroska) dall'intestazione, senza passarlo a Essentia.

    Essentia non legge l'opus, e dopo il tentativo fallito la lettura di un altro file può far
    crollare il processo (segmentation fault).
    """
    # Limite: solo l'opus è riconosciuto; un altro codec che fa crollare Essentia lo gestisce il
    # riavvio del processo di lavoro.
    with open(file, "rb") as f:
        intestazione = f.read(4096)
    return b"OpusHead" in intestazione or b"A_OPUS" in intestazione


class EstrattoreEssentia:
    def __init__(self, cartella: Path) -> None:
        """`cartella` contiene i tre file .pb (FLOWRADIO_MODELLI)."""
        import essentia.standard as es  # type: ignore[import-not-found]

        self._es = es
        self._musicnn = es.TensorflowPredictMusiCNN(
            graphFilename=str(cartella / f"{EMBEDDING}.pb"), output="model/dense/BiasAdd")
        self._emozioni = es.TensorflowPredict2D(
            graphFilename=str(cartella / f"{EMOZIONI}.pb"), output="model/Identity")
        self._tristezza = es.TensorflowPredict2D(
            graphFilename=str(cartella / f"{TRISTEZZA}.pb"), output="model/Softmax")
        # Le teste lavorano sulle singole finestre, ma la porta passa a `stima` solo la media:
        # `estrai` tiene da parte le finestre dell'ultimo brano per mediarne le uscite. Un
        # embedding che non viene dall'ultimo `estrai` passa alle teste come finestra unica.
        self._embedding: np.ndarray | None = None
        self._finestre: np.ndarray | None = None

    def decodifica(self, file: str) -> np.ndarray:
        """I 60 s centrali a 16 kHz; il file si decodifica comunque tutto.

        MonoLoader è più veloce ma tiene in memoria il brano intero (circa 4 MB al minuto);
        EasyLoader tiene solo il tratto richiesto, e serve per i brani lunghi. Senza durata nei
        metadati il tratto è tutto il brano, quindi EasyLoader non risparmierebbe memoria.
        """
        try:
            if e_opus(file):
                raise NonAnalizzabile("decodifica: codec opus non supportato")
            durata = float(self._es.MetadataReader(filename=file)()[8])   # uscita 8: duration
            inizio, fine = tratto_centrale(durata)
            if durata > DURATA_IN_MEMORIA:
                audio = self._es.EasyLoader(
                    filename=file, sampleRate=FREQUENZA, startTime=inizio, endTime=fine)()
            else:
                brano = self._es.MonoLoader(
                    filename=file, sampleRate=FREQUENZA, resampleQuality=QUALITA_RICAMPIONAMENTO)()
                audio = brano[int(inizio * FREQUENZA):int(fine * FREQUENZA)]
        except (OSError, RuntimeError) as e:   # file mancante, o non letto da Essentia
            raise NonAnalizzabile(f"decodifica: {e}") from e
        if audio.size == 0:
            raise NonAnalizzabile("decodifica: nessun campione audio")
        return audio

    def estrai(self, audio: np.ndarray) -> np.ndarray:
        finestre = self._musicnn(audio)
        if len(finestre) == 0:         # MusiCNN restituisce una lista vuota sotto i 3 s circa
            raise NonAnalizzabile("estrai: audio troppo corto per una finestra")
        self._finestre = finestre
        self._embedding = self._finestre.mean(axis=0).astype(np.float32)
        return self._embedding

    def stima(self, embedding: np.ndarray) -> Stime:
        embedding = np.asarray(embedding, dtype=np.float32)
        if self._embedding is not None and np.array_equal(embedding, self._embedding):
            finestre = self._finestre
        else:
            finestre = embedding.reshape(1, -1)
        # Il .json del modello dichiara [valence, arousal], ma i valori sono nell'ordine inverso:
        # la colonna 0 segue l'arousal di altri modelli, la colonna 1 la valenza.
        arousal, valenza = self._emozioni(finestre).mean(axis=0)
        p_sad = self._tristezza(finestre).mean(axis=0)[1]          # colonne [non_sad, sad]
        return Stime(arousal=float(arousal), valenza=float(valenza), p_sad=float(p_sad))
