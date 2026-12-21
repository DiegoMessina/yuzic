"""AdattatoreSubsonic: realizza CatalogoMusicale e SorgenteAudio con l'API Subsonic di Navidrome.

È l'unico file che conosce Subsonic (pattern Adapter): traduce le risposte nei tipi del dominio.
Autenticazione con token e sale (md5(password + sale)); la password non viene mai scritta in un
indirizzo né in un messaggio di errore.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from pathlib import Path
from typing import Any

import httpx

from flowradio.dominio.errori import BranoNonTrovato, ServerNonRaggiungibile
from flowradio.dominio.tipi import BranoCatalogo

VERSIONE_API = "1.16.1"
NOME_CLIENT = "flowradio"
DIMENSIONE_PAGINA = 500
# Codici d'errore Subsonic
_NON_TROVATO = 70
_CREDENZIALI = {40, 41}


class AdattatoreSubsonic:
    def __init__(self, url: str, utente: str, password: str, *,
                 client: httpx.AsyncClient | None = None, timeout: float = 30.0,
                 dimensione_pagina: int = DIMENSIONE_PAGINA) -> None:
        self._utente = utente
        self._password = password
        self._pagina = dimensione_pagina
        self._client = client or httpx.AsyncClient(base_url=url.rstrip("/"), timeout=timeout)

    async def chiudi(self) -> None:
        await self._client.aclose()

    # ---- CatalogoMusicale -------------------------------------------------------------

    async def elenca_brani(self) -> list[BranoCatalogo]:
        """Tutti i brani, a pagine di `dimensione_pagina` con search3 a ricerca vuota."""
        brani: list[BranoCatalogo] = []
        offset = 0
        while True:
            risposta = await self._chiedi("search3.view", query="", artistCount=0, albumCount=0,
                                          songCount=self._pagina, songOffset=offset)
            canzoni = risposta.get("searchResult3", {}).get("song") or []
            brani.extend(b for b in map(_a_brano, canzoni) if b is not None)
            if len(canzoni) < self._pagina:
                return brani
            offset += len(canzoni)

    async def dettaglio(self, id: str) -> BranoCatalogo | None:
        try:
            risposta = await self._chiedi("getSong.view", id=id)
        except BranoNonTrovato:
            return None
        return _a_brano(risposta.get("song") or {})

    # ---- SorgenteAudio ----------------------------------------------------------------

    async def scarica(self, id: str, cartella: Path) -> Path:
        """File originale (download.view, non stream.view: nessuna transcodifica)."""
        cartella.mkdir(parents=True, exist_ok=True)
        temporaneo = cartella / f"{id}.parziale"
        try:
            async with self._client.stream("GET", "/rest/download.view",
                                           params=self._parametri(id=id)) as r:
                if r.status_code == 404:
                    raise BranoNonTrovato(f"brano {id} non trovato")
                if r.status_code >= 400:
                    raise ServerNonRaggiungibile(f"il server ha risposto {r.status_code}")
                tipo = r.headers.get("content-type", "")
                if "json" in tipo or "xml" in tipo:  # Subsonic segnala gli errori nel corpo
                    await r.aread()
                    _controlla(r.json() if "json" in tipo else {})
                    raise ServerNonRaggiungibile("risposta inattesa al download")
                with temporaneo.open("wb") as f:
                    async for blocco in r.aiter_bytes():
                        f.write(blocco)
                destinazione = cartella / f"{id}{_estensione(r.headers)}"
        except (httpx.HTTPError, httpx.StreamError) as e:
            temporaneo.unlink(missing_ok=True)
            raise ServerNonRaggiungibile(f"server non raggiungibile ({type(e).__name__})") from None
        except BaseException:  # anche CancelledError: un download annullato non lascia parziali
            temporaneo.unlink(missing_ok=True)
            raise
        temporaneo.replace(destinazione)
        return destinazione

    # ---- dettagli ---------------------------------------------------------------------

    def _parametri(self, **extra: Any) -> dict[str, Any]:
        sale = secrets.token_hex(8)
        token = hashlib.md5((self._password + sale).encode()).hexdigest()
        return {"u": self._utente, "t": token, "s": sale, "v": VERSIONE_API,
                "c": NOME_CLIENT, "f": "json", **extra}

    async def _chiedi(self, metodo: str, **extra: Any) -> dict[str, Any]:
        try:
            r = await self._client.get(f"/rest/{metodo}", params=self._parametri(**extra))
        except httpx.HTTPError as e:
            raise ServerNonRaggiungibile(f"server non raggiungibile ({type(e).__name__})") from None
        if r.status_code >= 400:
            raise ServerNonRaggiungibile(f"il server ha risposto {r.status_code}")
        try:
            corpo = r.json()
        except ValueError:
            raise ServerNonRaggiungibile("risposta non valida dal server") from None
        return _controlla(corpo)


def _controlla(corpo: dict[str, Any]) -> dict[str, Any]:
    """Restituisce il contenuto di subsonic-response o traduce l'errore in un'eccezione."""
    r = corpo.get("subsonic-response")
    if not isinstance(r, dict):
        raise ServerNonRaggiungibile("risposta non valida dal server")
    if r.get("status") == "ok":
        return r
    errore = r.get("error") or {}
    codice = errore.get("code")
    if codice == _NON_TROVATO:
        raise BranoNonTrovato(errore.get("message", ""))
    if codice in _CREDENZIALI:
        raise ServerNonRaggiungibile("credenziali di Navidrome rifiutate")
    raise ServerNonRaggiungibile(f"errore Subsonic {codice}: {errore.get('message', '')}")


def _a_brano(s: dict[str, Any]) -> BranoCatalogo | None:
    if not s.get("id"):
        return None
    return BranoCatalogo(
        id=str(s["id"]),
        artista=s.get("artist") or "",
        titolo=s.get("title") or "",
        durata=float(s.get("duration") or 0),
        mbid=s.get("musicBrainzId") or None,
        dimensione=s.get("size"),
    )


def _estensione(intestazioni: httpx.Headers) -> str:
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', intestazioni.get("content-disposition", ""))
    suffisso = Path(m.group(1)).suffix if m else ""
    return suffisso if re.fullmatch(r"\.[A-Za-z0-9]{1,5}", suffisso) else ".audio"
