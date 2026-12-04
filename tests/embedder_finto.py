"""Embedder finto e deterministico: nessun modello scaricato."""

import hashlib
from collections.abc import Sequence

import numpy as np

from core.embedding import Matrice, normalizza


class EmbedderFinto:
    """Somma un vettore per parola, scelto con un hash stabile; testi simili hanno coseni alti."""

    def __init__(self, dimensione: int = 32, nome: str = "finto-32") -> None:
        self._dimensione = dimensione
        self._nome = nome
        self.chiamate: list[tuple[str, int]] = []

    @property
    def nome_modello(self) -> str:
        """Nome del modello finto."""
        return self._nome

    @property
    def dimensione(self) -> int:
        """Dimensione dei vettori."""
        return self._dimensione

    def codifica_passaggi(self, testi: Sequence[str]) -> Matrice:
        """Vettori dei chunk."""
        self.chiamate.append(("passaggi", len(testi)))
        return self._codifica(testi)

    def codifica_query(self, testi: Sequence[str]) -> Matrice:
        """Vettori delle query."""
        self.chiamate.append(("query", len(testi)))
        return self._codifica(testi)

    def _codifica(self, testi: Sequence[str]) -> Matrice:
        """Vettori normalizzati."""
        vettori = np.zeros((len(testi), self._dimensione), dtype=np.float32)
        for riga, testo in enumerate(testi):
            for parola in testo.casefold().split():
                cella = int(hashlib.sha256(parola.encode("utf-8")).hexdigest(), 16) % self._dimensione
                vettori[riga, cella] += 1.0
        return normalizza(vettori, self._dimensione, len(testi))
