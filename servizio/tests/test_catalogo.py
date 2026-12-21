"""Test delle porte CatalogoMusicale e SorgenteAudio (contratto C4).

Gli stessi controlli girano sul finto (CatalogoInMemoria) e sull'adattatore vero
(AdattatoreSubsonic, contro un Navidrome simulato con httpx.MockTransport): chi usa le porte
non deve vedere la differenza.
"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import httpx
import pytest

from flowradio.adattatori.catalogo_memoria import DATI_DI_PROVA, catalogo_di_prova
from flowradio.adattatori.subsonic import AdattatoreSubsonic
from flowradio.dominio.errori import BranoNonTrovato, ServerNonRaggiungibile

PASSWORD = "segretissima"
AUDIO = {i: (DATI_DI_PROVA / f"esempio_{i}.wav").read_bytes() for i in (1, 2, 3)}


def _canzone(n: int) -> dict:
    return {"id": f"b{n}", "artist": "Artista Uno" if n < 3 else "Artista Due",
            "title": ["La 220", "Mi 330", "La 440"][n - 1], "duration": 1,
            "size": len(AUDIO[n]), **({"musicBrainzId": "00000000-0000-0000-0000-000000000001"} if n == 1 else {})}


def _ok(**contenuto) -> httpx.Response:
    return httpx.Response(200, json={"subsonic-response": {"status": "ok", "version": "1.16.1", **contenuto}})


def _errore(codice: int, messaggio: str) -> httpx.Response:
    return httpx.Response(200, json={"subsonic-response": {
        "status": "failed", "error": {"code": codice, "message": messaggio}}})


class NavidromeSimulato:
    """Quel che serve di Navidrome: search3, getSong, download; controlla token e sale."""

    def __init__(self, *, spento: bool = False, catalogo: int = 3) -> None:
        self.spento = spento
        self.catalogo = [_canzone(n) for n in (1, 2, 3)][:catalogo]
        self.richieste: list[httpx.Request] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.richieste.append(req)
        if self.spento:
            raise httpx.ConnectError("spento")
        p = req.url.params
        if p.get("t") != hashlib.md5((PASSWORD + p.get("s", "")).encode()).hexdigest():
            return _errore(40, "Wrong username or password")
        metodo = req.url.path.rsplit("/", 1)[-1]
        if metodo == "search3.view":
            da, n = int(p["songOffset"]), int(p["songCount"])
            return _ok(searchResult3={"song": self.catalogo[da:da + n]})
        trovate = [c for c in self.catalogo if c["id"] == p.get("id")]
        if metodo == "getSong.view":
            return _ok(song=trovate[0]) if trovate else _errore(70, "Song not found")
        if metodo == "download.view":
            if not trovate:
                return _errore(70, "Song not found")
            return httpx.Response(200, content=AUDIO[int(p["id"][1:])], headers={
                "content-type": "audio/x-wav",
                "content-disposition": f'attachment; filename="{p["id"]}.wav"'})
        return httpx.Response(404)


def _adattatore(server: NavidromeSimulato, **kw) -> AdattatoreSubsonic:
    client = httpx.AsyncClient(base_url="http://navidrome:4533", transport=httpx.MockTransport(server))
    return AdattatoreSubsonic("http://navidrome:4533", "flowradio", PASSWORD, client=client, **kw)


@pytest.fixture(params=["memoria", "subsonic"])
def catalogo(request):
    if request.param == "memoria":
        return catalogo_di_prova()
    return _adattatore(NavidromeSimulato())


def test_elenca_tutti_i_brani(catalogo):
    brani = asyncio.run(catalogo.elenca_brani())
    assert [b.id for b in brani] == ["b1", "b2", "b3"]
    assert brani[0].artista == "Artista Uno" and brani[0].titolo == "La 220"
    assert brani[0].durata == 1.0 and brani[0].mbid and brani[1].mbid is None
    assert brani[0].dimensione == len(AUDIO[1])


def test_dettaglio_di_un_brano_noto_e_di_uno_sconosciuto(catalogo):
    assert asyncio.run(catalogo.dettaglio("b2")).titolo == "Mi 330"
    assert asyncio.run(catalogo.dettaglio("non-esiste")) is None


def test_scarica_il_file_originale(catalogo, tmp_path: Path):
    percorso = asyncio.run(catalogo.scarica("b3", tmp_path / "scaricati"))
    assert percorso.parent == tmp_path / "scaricati" and percorso.suffix == ".wav"
    assert percorso.read_bytes() == AUDIO[3]
    assert [p.name for p in percorso.parent.iterdir()] == [percorso.name]   # niente file parziali


def test_scarica_un_brano_sconosciuto_solleva_brano_non_trovato(catalogo, tmp_path: Path):
    with pytest.raises(BranoNonTrovato):
        asyncio.run(catalogo.scarica("non-esiste", tmp_path))


# ---- solo AdattatoreSubsonic ---------------------------------------------------------------

def test_la_paginazione_raccoglie_tutto_il_catalogo():
    server = NavidromeSimulato()
    brani = asyncio.run(_adattatore(server, dimensione_pagina=2).elenca_brani())
    assert [b.id for b in brani] == ["b1", "b2", "b3"]
    assert [r.url.params["songOffset"] for r in server.richieste] == ["0", "2"]


def test_catalogo_vuoto():
    assert asyncio.run(_adattatore(NavidromeSimulato(catalogo=0)).elenca_brani()) == []


def test_la_password_non_viaggia_in_chiaro():
    server = NavidromeSimulato()
    asyncio.run(_adattatore(server).elenca_brani())
    r = server.richieste[0]
    assert PASSWORD not in str(r.url) and r.url.params["u"] == "flowradio" and r.url.params["f"] == "json"


def test_server_spento_solleva_server_non_raggiungibile(tmp_path: Path):
    a = _adattatore(NavidromeSimulato(spento=True))
    for chiamata in (a.elenca_brani(), a.dettaglio("b1"), a.scarica("b1", tmp_path)):
        with pytest.raises(ServerNonRaggiungibile):
            asyncio.run(chiamata)


def test_credenziali_sbagliate_non_rivelano_la_password():
    client = httpx.AsyncClient(base_url="http://navidrome:4533",
                               transport=httpx.MockTransport(NavidromeSimulato()))
    a = AdattatoreSubsonic("http://navidrome:4533", "flowradio", "sbagliata", client=client)
    with pytest.raises(ServerNonRaggiungibile) as e:
        asyncio.run(a.elenca_brani())
    assert "sbagliata" not in str(e.value) and "credenziali" in e.value.motivo


# ---- solo il finto ------------------------------------------------------------------------

def test_il_finto_puo_simulare_server_spento_e_brano_sparito(tmp_path: Path):
    c = catalogo_di_prova()
    c.rimuovi("b1")
    assert [b.id for b in asyncio.run(c.elenca_brani())] == ["b2", "b3"]
    c.raggiungibile = False
    with pytest.raises(ServerNonRaggiungibile):
        asyncio.run(c.elenca_brani())


def test_un_download_annullato_non_lascia_file_parziali(tmp_path: Path):
    class Interrotto(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"inizio"
            raise asyncio.CancelledError

    def server(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=Interrotto(), headers={"content-type": "audio/x-wav"})

    client = httpx.AsyncClient(base_url="http://navidrome:4533", transport=httpx.MockTransport(server))
    a = AdattatoreSubsonic("http://navidrome:4533", "flowradio", PASSWORD, client=client)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(a.scarica("b1", tmp_path))
    assert list(tmp_path.iterdir()) == []
