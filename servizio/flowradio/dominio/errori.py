"""Errori di dominio.

Ogni errore ha un `codice` di classe e un `motivo` leggibile; la traduzione in risposte HTTP sta
nell'API, non qui.
"""
from __future__ import annotations


class ErroreFlowRadio(Exception):
    codice: str = "errore"

    def __init__(self, motivo: str = "") -> None:
        super().__init__(motivo)
        self.motivo = motivo


class ServerNonRaggiungibile(ErroreFlowRadio):
    """Il server musicale non risponde (il giro salta e riprova all'ora dopo)."""
    codice = "server_non_raggiungibile"


class BranoNonTrovato(ErroreFlowRadio):
    """Il catalogo non conosce più l'ID (il brano diventa orfano)."""
    codice = "brano_non_trovato"


class BranoNonAnalizzato(ErroreFlowRadio):
    """L'indice non contiene il brano chiesto."""
    codice = "brano_non_analizzato"


class BranoSconosciuto(ErroreFlowRadio):
    """Il brano chiesto non esiste nel catalogo."""
    codice = "brano_sconosciuto"


class NonAnalizzabile(ErroreFlowRadio):
    """L'analisi del brano è fallita (il motivo dice in quale filtro)."""
    codice = "non_analizzabile"


class FasciaVuota(ErroreFlowRadio):
    """Nessun brano nella fascia di energia chiesta, neanche allargandola."""
    codice = "fascia_vuota"


class NessunSimile(ErroreFlowRadio):
    """Nessun brano simile dopo aver tolto gli esclusi."""
    codice = "nessun_simile"


class AnalisiInCorso(ErroreFlowRadio):
    """L'analisi immediata non è finita in tempo; continua in sottofondo."""
    codice = "analisi_in_corso"


class ArchivioNonDisponibile(ErroreFlowRadio):
    """Il database delle analisi non si può leggere o scrivere."""
    codice = "archivio_non_disponibile"
