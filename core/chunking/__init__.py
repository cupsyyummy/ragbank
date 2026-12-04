"""Trasformazione di un documento normalizzato in chunk."""

from core.chunking.contatore import ContatoreStimato, ContatoreToken
from core.chunking.pipeline import crea_chunk

__all__ = ["ContatoreStimato", "ContatoreToken", "crea_chunk"]
