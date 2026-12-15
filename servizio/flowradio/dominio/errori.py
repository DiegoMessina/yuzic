"""Errori di dominio.

PROVVISORIO: file di Luigi (contratto C6). Qui ci sono solo l'errore di base e i due errori del
contratto C4; quando lo scheletro di Luigi entra in master si tiene la sua versione.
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
