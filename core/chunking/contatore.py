"""Conteggio dei token, sostituibile con il tokenizer del modello."""

import math
from typing import Protocol


class ContatoreToken(Protocol):
    """Interfaccia per contare i token di un testo."""

    def conta(self, testo: str) -> int:
        """Restituisce il numero di token del testo."""
        ...


class ContatoreStimato:
    """Stima deterministica: numero di parole per un fattore configurato."""

    def __init__(self, fattore: float) -> None:
        self._fattore = fattore

    def conta(self, testo: str) -> int:
        """Restituisce la stima dei token, arrotondata per eccesso."""
        return math.ceil(len(testo.split()) * self._fattore)
