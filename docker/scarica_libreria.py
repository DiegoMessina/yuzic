"""Scarica la libreria di prova (30 brani Creative Commons da Internet Archive) in libreria/.

Scarica solo i brani che mancano, quindi si può rilanciare dopo un errore di rete. I tag dei file
originali sono vuoti o sbagliati: artista, titolo, album e traccia si riscrivono dall'elenco.
Da docker/: `docker compose run --rm scarica-libreria`.
"""
from __future__ import annotations

import shutil
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from mutagen.flac import FLAC
from mutagen.mp3 import EasyMP3

LIBRERIA = Path(__file__).parent / "libreria"

# Attribuzioni: ogni album viene da https://archive.org/details/<id>, con la licenza Creative
# Commons scritta sopra la sua voce. Dei file si cambiano solo i tag.
# (id, artista, album, [(traccia, titolo, file)])
ALBUM: list[tuple[str, str, str, list[tuple[int, str, str]]]] = [
    # CC BY-NC 3.0, https://creativecommons.org/licenses/by-nc/3.0/
    ("SCL081", "Kai Engel", "Irsen's Tale", [
        (2, "Leaving", "02_-_Leaving.mp3"),
        (4, "Moonlight Reprise", "04_-_Moonlight_Reprise_(Album_Version).mp3"),
        (5, "Nothing Lasts Forever", "05_-_Nothing_Lasts_Forever_(Album_version).mp3"),
        (8, "Memories", "08_-_Memories_(Album_version).mp3"),
    ]),
    # CC BY-NC 3.0 US, https://creativecommons.org/licenses/by-nc/3.0/us/
    ("diymAR06", "Derek Clegg", "Across Town", [
        (1, "The River", "01-Derek_Clegg-The_River.flac"),
        (3, "Lost Without You", "03-Derek_Clegg-Lost_Without_You.flac"),
        (5, "Burden", "05-Derek_Clegg-Burden.flac"),
        (6, "On My Own", "06-Derek_Clegg-On_My_Own.flac"),
        (9, "Brilliant", "09-Derek_Clegg-Brilliant.flac"),
    ]),
    # CC BY-NC-SA 3.0, https://creativecommons.org/licenses/by-nc-sa/3.0/
    ("badpanda018", "Riding Alone for Thousands of Miles", "Brick City Love Song", [
        (1, "Lullaby", "01RidingAloneForThousandsOfMiles-Lullaby.mp3"),
        (3, "She Was My Lighthouse", "03RidingAloneForThousandsOfMiles-SheWasMyLighthouse.mp3"),
        (5, "Satellite", "05RidingAloneForThousandsOfMiles-Satellite.mp3"),
    ]),
    # CC BY-NC-ND 3.0, https://creativecommons.org/licenses/by-nc-nd/3.0/
    ("DWK217", "Boogie Belgique", "Nightwalker (Vol. 1)", [
        (1, "Forever and Ever", "Boogie_Belgique_-_01_-_Forever_and_Ever.flac"),
        (3, "Week-End", "Boogie_Belgique_-_03_-_Week-End.flac"),
        (5, "Mr. Fisher", "Boogie_Belgique_-_05_-_Mr._Fisher.mp3"),
        (7, "Travelling", "Boogie_Belgique_-_07_-_Travelling.mp3"),
        (13, "The Bartender", "Boogie_Belgique_-_13_-_The_Bartender.mp3"),
    ]),
    # CC BY-NC-ND 3.0, https://creativecommons.org/licenses/by-nc-nd/3.0/
    ("diymAR08", "Sasha Raskin", "Only Music", [
        (1, "Only Music (Radio Edit)", "01-Only_Music_Radio_Edit-Sasha_Raskin.mp3"),
        (3, "Quantum Love", "03-Quantum_Love-Sasha_Raskin.mp3"),
        (4, "Requiem for Beginnings", "04-Requiem_For_Beginnings-Sasha_Raskin.mp3"),
        (6, "Ride On (feat. Adaya)", "06-Ride_On_feat_Adaya-Sasha_Raskin.mp3"),
    ]),
    # raccolta senza numeri di traccia affidabili: qui valgono quelli dell'elenco
    # CC BY-NC-ND 3.0, https://creativecommons.org/licenses/by-nc-nd/3.0/
    ("starfrosch-mostwanted", "starfrosch", "Most Wanted", [
        (1, "Put Your Hands Up (feat. Andres Franco)", "Starfrosch-PutYourHandsUpFeat.AndresFranco.flac"),
        (2, "Enjoy Yourself (feat. Emily Coy)", "Starfrosch-EnjoyYourselfFeat.EmilyCoy.flac"),
        (3, "Future Trap with Sub", "Starfrosch-FutureTrapWithSub.flac"),
        (4, "Chillax", "Starfrosch-Chillax.mp3"),
        (5, "Blue Day", "Starfrosch-BlueDay.mp3"),
    ]),
    # CC BY-NC-ND 3.0 NZ, https://creativecommons.org/licenses/by-nc-nd/3.0/nz/
    ("pmc043", "The Shambolics", "Drunk and Mean at the Cross Bar", [
        (1, "Farmyard", "the-shambolics-drunk-and-mean-at-the-cross-bar-01-farmyard.flac"),
        (2, "Zombie Disco", "the-shambolics-drunk-and-mean-at-the-cross-bar-02-zombie-disco.flac"),
        (4, "Damnation Seeker", "the-shambolics-drunk-and-mean-at-the-cross-bar-04-damnation-seeker.flac"),
        (7, "Psycho", "the-shambolics-drunk-and-mean-at-the-cross-bar-07-psycho.flac"),
    ]),
]


def scarica(url: str, destinazione: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as r, destinazione.open("wb") as f:
        shutil.copyfileobj(r, f)
        attesi = r.headers["Content-Length"]
    # se la connessione cade, copyfileobj finisce senza errori
    if attesi is not None and destinazione.stat().st_size != int(attesi):
        raise OSError(f"scaricati {destinazione.stat().st_size} byte su {attesi}")


def scrivi_tag(file: Path, formato: str, **tag: str) -> None:
    audio = FLAC(file) if formato == ".flac" else EasyMP3(file)
    audio.delete()
    audio.update(tag)
    audio.save()


def aggiungi(id: str, artista: str, album: str, traccia: int, titolo: str, file: str) -> bool:
    """Scarica il brano se manca; False se non ci riesce."""
    formato = Path(file).suffix
    finale = LIBRERIA / artista / album / f"{traccia:02} - {titolo}{formato}"
    if finale.exists():
        return True
    # il nome definitivo arriva solo a file completo e con i tag
    parziale = finale.with_name(finale.name + ".parziale")
    try:
        finale.parent.mkdir(parents=True, exist_ok=True)
        scarica(f"https://archive.org/download/{id}/{quote(file)}", parziale)
        scrivi_tag(parziale, formato, artist=artista, title=titolo, album=album, tracknumber=str(traccia))
        parziale.replace(finale)
    except Exception as e:   # un brano che non va non ferma gli altri
        parziale.unlink(missing_ok=True)
        print(f"NON scaricato: {artista} - {titolo}: {e}", file=sys.stderr, flush=True)
        return False
    print(f"{artista} - {titolo}", flush=True)
    return True


def main() -> int:
    with ThreadPoolExecutor(4) as gruppo:    # Internet Archive è lento su una connessione sola
        esiti = [gruppo.submit(aggiungi, id, artista, album, *brano)
                 for id, artista, album, brani in ALBUM for brano in brani]
    falliti = sum(not e.result() for e in esiti)
    if falliti:
        print(f"{falliti} brani mancanti: rilanciare lo script", file=sys.stderr)
    return 1 if falliti else 0


if __name__ == "__main__":
    sys.exit(main())
