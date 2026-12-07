"""Indice di una pratica: chunk, vettori, token BM25; costruzione e indicizzazione completa."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import numpy as np

from core.bm25 import IndiceBM25
from core.chunking import ContatoreToken, crea_chunk
from core.config import CONFIG_INDICE, ConfigBM25, ConfigIndice
from core.embedding import Embedder, Matrice, normalizza
from core.input import analizza_pratica, valida_pratica
from core.schemi import (
    Avviso,
    Chunk,
    CodiceAvviso,
    PraticaInput,
    PraticaNormalizzata,
    RispostaIndice,
)
from core.tokenizzazione import tokenizza


class IndiceNonDisponibile(LookupError):
    """La pratica non è indicizzata, è scaduta o il suo indice non è leggibile."""


class ModelloIncompatibile(ValueError):
    """L'indice è stato costruito con un modello diverso: serve reindicizzare."""


@dataclass(frozen=True)
class IndicePratica:
    """Tutto ciò che serve alla ricerca su una pratica; le posizioni coincidono tra i campi."""

    caseID: str
    modello: str
    dimensione: int
    chunk: tuple[Chunk, ...] = field(repr=False)
    embeddings: Matrice = field(repr=False, compare=False)
    token_per_chunk: tuple[tuple[str, ...], ...] = field(repr=False)
    creato_il: datetime | None = None
    ultima_ricerca: datetime | None = None


@dataclass(frozen=True)
class RisultatoIndicizzazione:
    """Indice costruito e avvisi di validazione e chunking."""

    indice: IndicePratica
    avvisi: tuple[Avviso, ...]


class Archivio(Protocol):
    """Parte dell'archivio usata dall'indicizzazione."""

    def salva(self, indice: IndicePratica) -> bool:
        """Salva l'indice sostituendo quello precedente; False se un salvataggio più recente lo supera."""
        ...


def costruisci_indice(
    pratica: PraticaNormalizzata,
    embedder: Embedder,
    cfg: ConfigIndice = CONFIG_INDICE,
    contatore: ContatoreToken | None = None,
) -> RisultatoIndicizzazione:
    """Chunking di tutti i documenti, token BM25 e vettori del testo indicizzato."""
    chunk: list[Chunk] = []
    avvisi: list[Avviso] = []
    for documento in pratica.documenti:
        chunk_documento, avvisi_documento = crea_chunk(
            documento, pratica.caseID, cfg.chunking, contatore
        )
        chunk.extend(chunk_documento)
        avvisi.extend(avvisi_documento)
    testi = [voce.testo_indicizzato for voce in chunk]
    token = tuple(tuple(tokenizza(testo, cfg.tokenizzazione)) for testo in testi)
    vettori = normalizza(embedder.codifica_passaggi(testi), embedder.dimensione, len(testi))
    indice = IndicePratica(
        caseID=pratica.caseID,
        modello=embedder.nome_modello,
        dimensione=embedder.dimensione,
        chunk=tuple(chunk),
        embeddings=vettori,
        token_per_chunk=token,
    )
    return RisultatoIndicizzazione(indice, tuple(avvisi))


def indicizza_pratica(
    dati: object,
    embedder: Embedder,
    archivio: Archivio,
    cfg: ConfigIndice = CONFIG_INDICE,
    contatore: ContatoreToken | None = None,
) -> RispostaIndice:
    """Operazione completa di POST /index: lettura, validazione, indice, salvataggio."""
    pratica = dati if isinstance(dati, PraticaInput) else analizza_pratica(dati)
    normalizzata, avvisi_input = valida_pratica(pratica, cfg.input)
    risultato = costruisci_indice(normalizzata, embedder, cfg, contatore)
    attivata = archivio.salva(risultato.indice)
    avvisi = [*avvisi_input, *risultato.avvisi]
    if not attivata:
        avvisi.append(
            Avviso(
                codice=CodiceAvviso.INDICE_SOSTITUITO,
                messaggio="Indice non attivato: un'altra indicizzazione della pratica lo ha superato; la ricerca usa quella attiva",
                documentID=None,
            )
        )
    return RispostaIndice(
        index_id=normalizzata.caseID,
        documenti=len(normalizzata.documenti),
        chunk=len(risultato.indice.chunk),
        modello_embedding=risultato.indice.modello,
        avvisi=avvisi,
    )


def verifica_compatibilita(indice: IndicePratica, embedder: Embedder) -> None:
    """Solleva ModelloIncompatibile se modello o dimensione non coincidono."""
    if indice.modello != embedder.nome_modello or indice.dimensione != embedder.dimensione:
        raise ModelloIncompatibile(
            "indice costruito con un altro modello di embedding: reindicizzare la pratica"
        )


def posizioni_per_documento(indice: IndicePratica) -> dict[str, list[int]]:
    """Posizioni dei chunk di ogni documento, nell'ordine dell'indice."""
    posizioni: dict[str, list[int]] = {}
    for i, voce in enumerate(indice.chunk):
        posizioni.setdefault(voce.documentID, []).append(i)
    return posizioni


def bm25_per_documento(
    indice: IndicePratica, cfg: ConfigBM25 = CONFIG_INDICE.bm25
) -> dict[str, IndiceBM25]:
    """Un indice BM25Plus per documento, sui token già calcolati."""
    return {
        documento: IndiceBM25([indice.token_per_chunk[i] for i in posizioni], cfg)
        for documento, posizioni in posizioni_per_documento(indice).items()
    }


def vettori_di(indice: IndicePratica, posizioni: Sequence[int]) -> Matrice:
    """Vettori dei chunk alle posizioni indicate."""
    return np.asarray(indice.embeddings[list(posizioni)], dtype=np.float32)
