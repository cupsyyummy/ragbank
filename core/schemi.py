"""Schemi dati dell'input OCR, degli avvisi e della pratica normalizzata."""

import math
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from core.config import CONFIG_INPUT, Modalita

# Surrogati Unicode isolati: ammessi da json.loads, ma non codificabili in UTF-8.
RE_SURROGATI = re.compile("[\ud800-\udfff]")


def _verifica_identificativo(valore: str) -> str:
    """Rifiuta un identificativo vuoto o non codificabile in UTF-8."""
    if not valore.strip():
        raise PydanticCustomError("identificativo_vuoto", "identificativo vuoto")
    if RE_SURROGATI.search(valore):
        raise PydanticCustomError("identificativo_non_valido", "identificativo non valido")
    return valore


Identificativo = Annotated[StrictStr, AfterValidator(_verifica_identificativo)]


class _ModelloInput(BaseModel):
    """Base degli schemi di input: immutabili e senza valori negli errori."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)


class LineaOCR(_ModelloInput):
    """Riga visiva del PDF. Le coordinate anomale generano un avviso, non un errore."""

    text: StrictStr = Field(repr=False)
    top: StrictFloat
    left: StrictFloat
    width: StrictFloat
    height: StrictFloat

    @field_validator("top", "left", "width", "height", mode="before")
    @classmethod
    def _intero_enorme_come_infinito(cls, valore: Any) -> Any:
        """Porta gli interi non rappresentabili a infinito, così generano un avviso."""
        if isinstance(valore, int) and not isinstance(valore, bool):
            try:
                float(valore)
            except OverflowError:
                return math.inf if valore > 0 else -math.inf
        return valore


class PaginaInput(_ModelloInput):
    """Pagina di un documento come prodotta dall'OCR."""

    pageNumber: Annotated[StrictInt, Field(ge=1, le=CONFIG_INPUT.numero_pagina_max)]
    pageText: StrictStr = Field(repr=False)
    lines: list[LineaOCR] = Field(repr=False)


class DocumentoInput(_ModelloInput):
    """Documento di una pratica."""

    documentId: Identificativo
    documentName: StrictStr = Field(repr=False)
    documentType: StrictStr = ""
    pageCount: Annotated[StrictInt, Field(ge=0)]
    pages: list[PaginaInput] = Field(repr=False)

    @field_validator("documentType", mode="before")
    @classmethod
    def _tipo_nullo_come_vuoto(cls, valore: Any) -> Any:
        """Tratta un tipo documento nullo come stringa vuota."""
        return "" if valore is None else valore


class PraticaInput(_ModelloInput):
    """Corpo della richiesta POST /index."""

    caseId: Identificativo
    documents: Annotated[list[DocumentoInput], Field(min_length=1, repr=False)]

    @model_validator(mode="after")
    def _verifica_documenti_unici(self) -> "PraticaInput":
        """Rifiuta i documentId duplicati, che renderebbero ambigui i chunk_id."""
        identificativi = [documento.documentId for documento in self.documents]
        if len(identificativi) != len(set(identificativi)):
            raise PydanticCustomError(
                "documento_duplicato", "documentId duplicato nella pratica"
            )
        return self


class CodiceAvviso(StrEnum):
    """Codici stabili delle incoerenze segnalate senza far fallire la richiesta."""

    DOCUMENTO_SENZA_PAGINE = "documento_senza_pagine"
    PAGINA_DUPLICATA = "pagina_duplicata"
    PAGE_COUNT_INCOERENTE = "page_count_incoerente"
    PAGINE_MANCANTI = "pagine_mancanti"
    PAGINA_OLTRE_PAGE_COUNT = "pagina_oltre_page_count"
    PAGE_TEXT_INCOERENTE = "page_text_incoerente"
    RIGHE_ASSENTI = "righe_assenti"
    PAGINA_VUOTA = "pagina_vuota"
    COORDINATE_ANOMALE = "coordinate_anomale"
    TESTO_NON_VALIDO = "testo_non_valido"
    DOCUMENTO_SENZA_CHUNK = "documento_senza_chunk"
    INDICE_SOSTITUITO = "indice_sostituito"
    PARAGRAFO_DIVISO_PER_FRASI = "paragrafo_diviso_per_frasi"
    BLOCCO_OLTRE_MASSIMO = "blocco_oltre_massimo"
    # Ricerca (Fase 5, B20): perché le query di "form" non risultano ufficiali
    QUERY_NON_UFFICIALI = "query_non_ufficiali"
    GRUPPO_SCONOSCIUTO = "gruppo_sconosciuto"
    GRUPPO_DUPLICATO = "gruppo_duplicato"
    FAMIGLIE_MANCANTI = "famiglie_mancanti"
    QUERY_DIVERSE = "query_diverse"


class Avviso(BaseModel):
    """Segnalazione per l'output: contiene identificativi e conteggi, mai testo dei documenti."""

    model_config = ConfigDict(frozen=True)

    codice: CodiceAvviso
    messaggio: str
    documentId: str | None = None
    pageNumber: int | None = None


@dataclass(frozen=True)
class RigaNormalizzata:
    """Riga pronta per il chunking. Senza coordinate affidabili i quattro valori sono None."""

    testo: str = field(repr=False)
    pagina: int
    top: float | None = None
    left: float | None = None
    width: float | None = None
    height: float | None = None

    @property
    def ha_coordinate(self) -> bool:
        """Indica se la riga ha coordinate utilizzabili."""
        return self.top is not None


@dataclass(frozen=True)
class PaginaNormalizzata:
    """Pagina validata; ha_coordinate è vero solo se tutte le righe le hanno."""

    pageNumber: int
    pageId: str
    righe: tuple[RigaNormalizzata, ...] = field(repr=False)
    ha_coordinate: bool


@dataclass(frozen=True)
class DocumentoNormalizzato:
    """Documento validato, con pagine uniche in ordine crescente."""

    documentId: str
    documentName: str = field(repr=False)
    documentType: str
    pagine: tuple[PaginaNormalizzata, ...] = field(repr=False)


@dataclass(frozen=True)
class PraticaNormalizzata:
    """Pratica validata, con i documenti nell'ordine di input."""

    caseId: str
    documenti: tuple[DocumentoNormalizzato, ...] = field(repr=False)


class RispostaIndice(BaseModel):
    """Risposta di POST /index: identificativo, conteggi e avvisi, mai testo dei documenti."""

    model_config = ConfigDict(frozen=True)

    index_id: str
    documenti: int
    chunk: int
    modello_embedding: str
    avvisi: list[Avviso]


class Layout(StrEnum):
    """Struttura del contenuto di un chunk."""

    CLAUSOLE = "clausole"
    MODULO = "modulo"


@dataclass(frozen=True)
class Chunk:
    """Unità di ricerca con i metadati della specifica, sez. 5."""

    caseId: str
    documentId: str
    documentName: str = field(repr=False)
    documentType: str
    chunk_id: str
    posizione: int
    pageIds: tuple[str, ...]
    pagine: tuple[int, int]
    sezione: str = field(repr=False)
    percorso: str = field(repr=False)
    parte: str | None
    testo: str = field(repr=False)
    testo_indicizzato: str = field(repr=False)
    layout: Layout


# ---------------------------------------------------------------- ricerca (specifica sez. 8-9)


def _verifica_testo_query(valore: str) -> str:
    """Rifiuta una query vuota o non codificabile in UTF-8."""
    if not valore.strip():
        raise PydanticCustomError("query_vuota", "query vuota")
    if RE_SURROGATI.search(valore):
        raise PydanticCustomError("query_non_valida", "query non valida")
    return valore


TestoQuery = Annotated[StrictStr, AfterValidator(_verifica_testo_query)]


class GruppoQuery(_ModelloInput):
    """Gruppo di query: una famiglia del form o le query di una domanda."""

    nome: Identificativo
    query: Annotated[list[TestoQuery], Field(min_length=1)]


class RichiestaRicerca(_ModelloInput):
    """Corpo della richiesta POST /search. Una modalità non valida è un errore esplicito."""

    index_id: Identificativo
    modalita: Modalita
    gruppi: Annotated[list[GruppoQuery], Field(min_length=1)]


class Canale(StrEnum):
    """Canale che ha trovato un chunk."""

    DENSO = "denso"
    BM25 = "bm25"


class ChunkTrovato(BaseModel):
    """Chunk restituito, una sola volta anche se selezionato da più gruppi (specifica sez. 9)."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    documentName: str = Field(repr=False)
    pageIds: list[str]
    pagine: list[int]
    sezione: str = Field(repr=False)
    percorso: str = Field(repr=False)
    gruppi: list[str]
    trovato_da: list[Canale]
    coseno: float
    testo: str = Field(repr=False)


class RispostaRicerca(BaseModel):
    """Risposta di POST /search."""

    model_config = ConfigDict(frozen=True)

    index_id: str
    modalita: Modalita
    query_ufficiali: bool
    avvisi: list[Avviso]
    chunk: list[ChunkTrovato] = Field(repr=False)
