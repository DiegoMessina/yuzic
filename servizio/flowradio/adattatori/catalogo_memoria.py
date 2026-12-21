"""CatalogoInMemoria: catalogo e sorgente audio finti, per provare la pipeline senza Navidrome.

Realizza le stesse porte di AdattatoreSubsonic (CatalogoMusicale e SorgenteAudio): chi lo usa
non vede la differenza. I file d'esempio sono in tests/dati/.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from flowradio.dominio.errori import BranoNonTrovato, ServerNonRaggiungibile
from flowradio.dominio.tipi import BranoCatalogo

DATI_DI_PROVA = Path(__file__).resolve().parents[2] / "tests" / "dati"


class CatalogoInMemoria:
    def __init__(self, brani: list[BranoCatalogo] | None = None,
                 file_audio: dict[str, Path] | None = None) -> None:
        self._brani: dict[str, BranoCatalogo] = {b.id: b for b in (brani or [])}
        self._file: dict[str, Path] = dict(file_audio or {})
        self.raggiungibile = True   # False simula un Navidrome spento

    def aggiungi(self, brano: BranoCatalogo, file_audio: Path | None = None) -> None:
        self._brani[brano.id] = brano
        if file_audio is not None:
            self._file[brano.id] = file_audio

    def rimuovi(self, id: str) -> None:
        """Il brano sparisce dal catalogo (per provare gli orfani)."""
        self._brani.pop(id, None)
        self._file.pop(id, None)

    async def elenca_brani(self) -> list[BranoCatalogo]:
        self._controlla()
        return list(self._brani.values())

    async def dettaglio(self, id: str) -> BranoCatalogo | None:
        self._controlla()
        return self._brani.get(id)

    async def scarica(self, id: str, cartella: Path) -> Path:
        self._controlla()
        origine = self._file.get(id)
        if id not in self._brani or origine is None:
            raise BranoNonTrovato(f"brano {id} non trovato")
        cartella.mkdir(parents=True, exist_ok=True)
        destinazione = cartella / f"{id}{origine.suffix}"
        shutil.copyfile(origine, destinazione)
        return destinazione

    def _controlla(self) -> None:
        if not self.raggiungibile:
            raise ServerNonRaggiungibile("catalogo finto spento")


def catalogo_di_prova(dati: Path = DATI_DI_PROVA) -> CatalogoInMemoria:
    """Tre brani brevi (un secondo di sinusoide ciascuno), con ID e metadati fissi."""
    brani = [
        BranoCatalogo("b1", "Artista Uno", "La 220", 1.0, "00000000-0000-0000-0000-000000000001",
                      (dati / "esempio_1.wav").stat().st_size),
        BranoCatalogo("b2", "Artista Uno", "Mi 330", 1.0, None, (dati / "esempio_2.wav").stat().st_size),
        BranoCatalogo("b3", "Artista Due", "La 440", 1.0, None, (dati / "esempio_3.wav").stat().st_size),
    ]
    return CatalogoInMemoria(brani, {b.id: dati / f"esempio_{i}.wav" for i, b in enumerate(brani, 1)})
