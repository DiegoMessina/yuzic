"""Configurazione del servizio, letta dalle variabili d'ambiente FLOWRADIO_*.

Nel contenitore le variabili arrivano dal file .env tramite docker-compose.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypeVar, cast

from flowradio.dominio.errori import ErroreFlowRadio

T = TypeVar("T")
Estrattore = Literal["essentia", "finto"]


class ConfigurazioneNonValida(ErroreFlowRadio):
    """Una variabile FLOWRADIO_* manca o non si legge: il servizio non parte."""
    codice = "configurazione_non_valida"


@dataclass(frozen=True)
class Configurazione:
    subsonic_url: str
    subsonic_utente: str
    subsonic_password: str = field(repr=False)
    db: Path
    temp: Path              # cartella dei file scaricati, svuotata all'avvio
    modelli: Path           # modelli di Essentia
    estrattore: Estrattore  # "finto" solo per le prove senza modelli
    giro_minuti: int
    attesa_analisi: float   # secondi, tempo massimo di anticipa
    delta: float
    tau: float
    porta: int

    @classmethod
    def da_ambiente(cls, ambiente: Mapping[str, str] = os.environ) -> Configurazione:
        """Solleva ConfigurazioneNonValida se mancano le credenziali o un valore non si legge."""

        def leggi(nome: str, default: str, tipo: Callable[[str], T]) -> T:
            chiave = f"FLOWRADIO_{nome}"
            valore = ambiente.get(chiave, default)
            try:
                return tipo(valore)
            except ValueError:
                raise ConfigurazioneNonValida(f"{chiave}={valore!r} non è un valore valido") from None

        def obbligatoria(nome: str) -> str:
            chiave = f"FLOWRADIO_{nome}"
            if not ambiente.get(chiave):
                raise ConfigurazioneNonValida(f"manca {chiave}: va scritta nel file .env")
            return ambiente[chiave]

        def leggi_estrattore(valore: str) -> Estrattore:
            if valore not in ("essentia", "finto"):
                raise ValueError(valore)
            return cast(Estrattore, valore)

        return cls(
            subsonic_url=leggi("SUBSONIC_URL", "http://navidrome:4533", str),
            subsonic_utente=obbligatoria("SUBSONIC_UTENTE"),
            subsonic_password=obbligatoria("SUBSONIC_PASSWORD"),
            db=leggi("DB", "/dati/flowradio.sqlite", Path),
            temp=leggi("TEMP", "/tmp/flowradio", Path),
            modelli=leggi("MODELLI", "/modelli", Path),
            estrattore=leggi("ESTRATTORE", "essentia", leggi_estrattore),
            giro_minuti=leggi("GIRO_MINUTI", "60", int),
            attesa_analisi=leggi("ATTESA_ANALISI", "10", float),
            delta=leggi("DELTA", "0.10", float),
            tau=leggi("TAU", "0.10", float),
            porta=leggi("PORTA", "8000", int),
        )
