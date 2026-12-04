"""Interfaccia del modello di embedding e adattatore per sentence-transformers."""

import re
from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

from core.config import ConfigEmbedding

Matrice = NDArray[np.float32]
RE_COMMIT = re.compile(r"[0-9a-f]{40}")


class ErroreEmbedding(ValueError):
    """Il modello ha restituito vettori non utilizzabili."""


class Embedder(Protocol):
    """Modello di embedding sostituibile; i vettori restituiti sono normalizzati."""

    @property
    def nome_modello(self) -> str:
        """Nome del modello, salvato con l'indice."""
        ...

    @property
    def dimensione(self) -> int:
        """Dimensione dei vettori."""
        ...

    def codifica_passaggi(self, testi: Sequence[str]) -> Matrice:
        """Vettori dei chunk, una riga per testo."""
        ...

    def codifica_query(self, testi: Sequence[str]) -> Matrice:
        """Vettori delle query, una riga per testo."""
        ...


def normalizza(vettori: Any, dimensione: int, righe: int) -> Matrice:
    """Controlla forma e valori e porta ogni riga a norma 1; le righe nulle restano nulle."""
    matrice = np.asarray(vettori, dtype=np.float64)  # float64: niente overflow sulla norma
    if matrice.shape != (righe, dimensione):
        raise ErroreEmbedding(f"forma {matrice.shape}, attesa {(righe, dimensione)}")
    if not np.all(np.isfinite(matrice)):
        raise ErroreEmbedding("vettori con valori non finiti")
    scala = np.max(np.abs(matrice), axis=1, keepdims=True)  # evita overflow e underflow
    ridotta = np.divide(matrice, scala, out=np.zeros_like(matrice), where=scala > 0)
    norme = np.linalg.norm(ridotta, axis=1, keepdims=True)
    unitaria = np.divide(ridotta, norme, out=np.zeros_like(ridotta), where=norme > 0)
    return unitaria.astype(np.float32)


class EmbedderSentenceTransformers:
    """Adattatore per sentence-transformers; la libreria viene importata solo qui."""

    def __init__(self, cfg: ConfigEmbedding) -> None:
        from sentence_transformers import SentenceTransformer

        if cfg.revisione is not None and not RE_COMMIT.fullmatch(cfg.revisione):
            # un branch o un tag ("main") non fissa i pesi: serve l'hash completo del commit
            raise ErroreEmbedding("la revisione deve essere l'hash di un commit (40 caratteri)")
        self._cfg = cfg
        self._modello = SentenceTransformer(
            cfg.modello,
            device=cfg.dispositivo,
            revision=cfg.revisione,
            model_kwargs=_opzioni_modello(cfg),
        )
        self._dimensione = _dimensione_del_modello(self._modello)

    @property
    def nome_modello(self) -> str:
        """Nome del modello con l'eventuale revisione, salvato con l'indice."""
        return nome_con_revisione(self._cfg)

    @property
    def dimensione(self) -> int:
        """Dimensione dei vettori."""
        return self._dimensione

    def codifica_passaggi(self, testi: Sequence[str]) -> Matrice:
        """Vettori normalizzati dei chunk."""
        return self._codifica(testi, self._cfg.prompt_passaggi)

    def codifica_query(self, testi: Sequence[str]) -> Matrice:
        """Vettori normalizzati delle query."""
        return self._codifica(testi, self._cfg.prompt_query)

    def _codifica(self, testi: Sequence[str], prompt: str | None) -> Matrice:
        """Chiama il modello e normalizza il risultato."""
        if not testi:
            return np.zeros((0, self._dimensione), dtype=np.float32)
        vettori = self._modello.encode(
            list(testi),
            prompt=prompt,
            batch_size=self._cfg.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return normalizza(vettori, self._dimensione, len(testi))


def _opzioni_modello(cfg: ConfigEmbedding) -> dict[str, Any]:
    """Opzioni di caricamento dei pesi; torch viene importato solo se serve."""
    if cfg.tipo_dati is None:
        return {}
    import torch

    tipo = getattr(torch, cfg.tipo_dati, None)
    if not isinstance(tipo, torch.dtype) or not tipo.is_floating_point:
        raise ErroreEmbedding(f"tipo di dati non valido: {cfg.tipo_dati}")
    return {"dtype": tipo}


def nome_con_revisione(cfg: ConfigEmbedding) -> str:
    """Identità del modello: pesi diversi sotto lo stesso nome danno un'identità diversa."""
    return f"{cfg.modello}@{cfg.revisione}" if cfg.revisione else cfg.modello


def _dimensione_del_modello(modello: Any) -> int:
    """Dimensione dei vettori; il nome nuovo del metodo (6.x) prima di quello deprecato."""
    for nome in ("get_embedding_dimension", "get_sentence_embedding_dimension"):
        metodo = getattr(modello, nome, None)
        if callable(metodo):
            dimensione = metodo()
            if dimensione is not None:
                return int(dimensione)
    raise ErroreEmbedding("dimensione del modello non disponibile")
