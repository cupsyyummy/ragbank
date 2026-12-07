"""Ricerca su una pratica indicizzata (specifica sez. 8-9).

Per ogni gruppo, per ogni query, per ogni documento: top-k densi e top-k BM25, unione, filtro
tau sul coseno, con k e tau più favorevoli per i documenti del tipo atteso (mai esclusione).
Poi unione su query e gruppi, un chunk una volta sola, ordine per documento e posizione.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from pydantic import ValidationError

from core.bm25 import IndiceBM25
from core.config import (
    CONFIG,
    CONFIG_INDICE,
    CONFIG_RICERCA,
    Canali,
    ConfigIndice,
    ConfigModalita,
    ConfigRicerca,
    Modalita,
)
from core.embedding import Embedder, Matrice, normalizza
from core.famiglie import CatalogoFamiglie, e_tipo_atteso, verifica_query_ufficiali
from core.indice import (
    IndicePratica,
    bm25_per_documento,
    posizioni_per_documento,
    verifica_compatibilita,
    vettori_di,
)
from core.input import DettaglioErrore
from core.schemi import (
    Canale,
    Chunk,
    ChunkTrovato,
    GruppoQuery,
    RichiestaRicerca,
    RispostaRicerca,
)
from core.storage import ArchivioIndici
from core.tokenizzazione import testo_query_denso, tokenizza_query


class ErroreRichiestaRicerca(ValueError):
    """Richiesta di ricerca non valida. Non espone mai i valori ricevuti."""

    def __init__(self, dettagli: tuple[DettaglioErrore, ...]) -> None:
        super().__init__(f"richiesta non valida: {len(dettagli)} errori")
        self.dettagli = dettagli


@dataclass(frozen=True)
class Candidato:
    """Chunk proposto da una query su un documento, prima della deduplica.

    La valutazione lo usa così com'è, per vedere anche i chunk giusti scartati da tau.
    """

    gruppo: str
    indice_query: int
    documentID: str
    posizione: int  # posizione del chunk nell'indice della pratica
    chunk_id: str
    coseno: float
    canali: tuple[Canale, ...]
    tipo_atteso: bool
    tau_applicata: float
    passa: bool


@dataclass(frozen=True)
class DocumentoPreparato:
    """Dati di ricerca di un documento: posizioni nell'indice, vettori, BM25, tipo."""

    posizioni: tuple[int, ...]
    vettori: Matrice = field(repr=False)
    bm25: IndiceBM25 = field(repr=False)
    document_type: str


# ---------------------------------------------------------------- richiesta


def analizza_richiesta(dati: object, cfg: ConfigIndice = CONFIG_INDICE) -> RichiestaRicerca:
    """Converte i dati grezzi in RichiestaRicerca o solleva ErroreRichiestaRicerca.

    Rifiuta anche le query senza token e senza lettere né cifre, come "..." (A5).
    """
    try:
        richiesta = RichiestaRicerca.model_validate(dati)
    except ValidationError as errore:
        dettagli = tuple(
            DettaglioErrore(
                campo=".".join(str(parte) for parte in voce["loc"]) or "richiesta",
                codice=voce["type"],
            )
            for voce in errore.errors(include_url=False, include_input=False, include_context=False)
        )
        raise ErroreRichiestaRicerca(dettagli) from None
    vuote = tuple(
        DettaglioErrore(campo=f"gruppi.{g}.query.{q}", codice="query_vuota")
        for g, gruppo in enumerate(richiesta.gruppi)
        for q, testo in enumerate(gruppo.query)
        if not _ha_contenuto(testo, cfg)
    )
    if vuote:
        raise ErroreRichiestaRicerca(vuote)
    return richiesta


def _ha_contenuto(testo: str, cfg: ConfigIndice) -> bool:
    """Vero se la query ha token per BM25 o almeno una lettera o cifra per l'embedding."""
    return bool(tokenizza_query(testo, cfg.tokenizzazione)) or any(c.isalnum() for c in testo)


# ---------------------------------------------------------------- operazione completa


def cerca(
    richiesta: RichiestaRicerca,
    archivio: ArchivioIndici,
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    config: Mapping[Modalita, ConfigModalita] = CONFIG,
    cfg_indice: ConfigIndice = CONFIG_INDICE,
    cfg_ricerca: ConfigRicerca = CONFIG_RICERCA,
) -> RispostaRicerca:
    """Operazione completa di POST /search."""
    cfg_modalita = config[richiesta.modalita]  # Modalita validata: nessun ramo per modalità
    indice = archivio.carica(richiesta.index_id)
    # Prima la compatibilità: una ricerca rifiutata non sposta la scadenza dell'indice
    verifica_compatibilita(indice, embedder)
    # Subito dopo, prima del lavoro lungo: una ricerca iniziata prima della scadenza non fallisce dopo
    archivio.registra_ricerca(richiesta.index_id)
    candidati = trova_candidati(
        indice, richiesta.gruppi, embedder, catalogo, cfg_modalita, cfg_indice, cfg_ricerca
    )
    ufficiali, avvisi = (
        verifica_query_ufficiali(richiesta.gruppi, catalogo)
        if cfg_modalita.verifica_query_ufficiali
        else (False, [])  # A14: le query di una domanda non si confrontano
    )
    return RispostaRicerca(
        index_id=richiesta.index_id,
        modalita=richiesta.modalita,
        query_ufficiali=ufficiali,
        avvisi=avvisi,
        chunk=componi_risultato(indice, candidati, cfg_ricerca),
    )


# ---------------------------------------------------------------- candidati


def trova_candidati(
    indice: IndicePratica,
    gruppi: Sequence[GruppoQuery],
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    cfg: ConfigModalita,
    cfg_indice: ConfigIndice = CONFIG_INDICE,
    cfg_ricerca: ConfigRicerca = CONFIG_RICERCA,
    documenti: Mapping[str, DocumentoPreparato] | None = None,
) -> list[Candidato]:
    """Tutti i candidati di tutte le query su tutti i documenti, con l'esito del filtro tau.

    documenti: dati già preparati con prepara_documenti (la valutazione li riusa tra più ricerche).
    """
    if documenti is None:
        documenti = prepara_documenti(indice, cfg_indice)
    testi = [q for gruppo in gruppi for q in gruppo.query]
    vettori = normalizza(
        embedder.codifica_query([testo_query_denso(t, cfg_indice.tokenizzazione) for t in testi]),
        embedder.dimensione,
        len(testi),
    )
    candidati: list[Candidato] = []
    riga = 0
    for gruppo in gruppi:
        famiglia = catalogo.famiglia(gruppo.nome)  # A9: preferenza solo per famiglie note
        tipi = famiglia.tipi_attesi if famiglia is not None else ()
        for indice_query, testo in enumerate(gruppo.query):
            token = tokenizza_query(testo, cfg_indice.tokenizzazione)
            for documento_id, documento in documenti.items():
                atteso = bool(tipi) and e_tipo_atteso(
                    documento.document_type, tipi, cfg_ricerca.tipi_documento
                )
                candidati.extend(
                    _candidati_documento(
                        indice, gruppo.nome, indice_query, documento_id, documento,
                        vettori[riga], token, atteso, cfg,
                    )
                )
            riga += 1
    return candidati


def _candidati_documento(
    indice: IndicePratica,
    gruppo: str,
    indice_query: int,
    documento_id: str,
    documento: DocumentoPreparato,
    vettore: Matrice,
    token: Sequence[str],
    atteso: bool,
    cfg: ConfigModalita,
) -> list[Candidato]:
    """Unione dei top-k densi e BM25 di una query su un documento, con il filtro tau."""
    k_extra = cfg.delta_k_tipo_atteso if atteso else 0
    tau = cfg.tau - (cfg.delta_tau_tipo_atteso if atteso else 0.0)
    coseni = documento.vettori @ vettore
    canali: dict[int, list[Canale]] = {}
    if cfg.canali in (Canali.UNIONE, Canali.DENSO):
        for locale in _top_k_densi(coseni, cfg.k_denso + k_extra):
            canali.setdefault(locale, []).append(Canale.DENSO)
    if cfg.canali in (Canali.UNIONE, Canali.BM25) and token:
        for locale, _ in documento.bm25.top_k(token, cfg.k_bm25 + k_extra):
            canali.setdefault(locale, []).append(Canale.BM25)
    risultato: list[Candidato] = []
    for locale in sorted(canali):
        coseno = float(coseni[locale])
        # A1, variante: con tau_su_bm25 falso i chunk trovati da BM25 passano sempre
        esente = Canale.BM25 in canali[locale] and not cfg.tau_su_bm25
        passa = coseno >= tau or esente
        posizione = documento.posizioni[locale]
        risultato.append(
            Candidato(
                gruppo=gruppo,
                indice_query=indice_query,
                documentID=documento_id,
                posizione=posizione,
                chunk_id=indice.chunk[posizione].chunk_id,
                coseno=coseno,
                canali=tuple(canali[locale]),
                tipo_atteso=atteso,
                tau_applicata=tau,
                passa=passa,
            )
        )
    return risultato


def _top_k_densi(coseni: Matrice, k: int) -> list[int]:
    """Indici dei k coseni più alti; a parità vince la posizione più bassa."""
    if k <= 0 or coseni.size == 0:
        return []
    ordine = np.lexsort((np.arange(coseni.size), -coseni))  # ordinamento stabile
    return [int(i) for i in ordine[:k]]


def prepara_documenti(
    indice: IndicePratica, cfg: ConfigIndice = CONFIG_INDICE
) -> dict[str, DocumentoPreparato]:
    """Dati di ricerca per documento, nell'ordine dell'indice."""
    bm25 = bm25_per_documento(indice, cfg.bm25)
    return {
        documento_id: DocumentoPreparato(
            posizioni=tuple(posizioni),
            vettori=vettori_di(indice, posizioni),
            bm25=bm25[documento_id],
            document_type=indice.chunk[posizioni[0]].documentType,
        )
        for documento_id, posizioni in posizioni_per_documento(indice).items()
    }


# ---------------------------------------------------------------- risultato


def componi_risultato(
    indice: IndicePratica,
    candidati: Sequence[Candidato],
    cfg: ConfigRicerca = CONFIG_RICERCA,
) -> list[ChunkTrovato]:
    """Chunk che passano tau, uno per chunk_id, in ordine di documento e posizione (B17-B19).

    gruppi: nell'ordine della richiesta; trovato_da: unione dei canali, denso prima di bm25;
    coseno: il massimo tra le query che hanno selezionato il chunk.
    """
    gruppi: dict[int, list[str]] = {}
    canali: dict[int, set[Canale]] = {}
    coseni: dict[int, float] = {}
    for candidato in candidati:
        if not candidato.passa:
            continue
        posizione = candidato.posizione
        if candidato.gruppo not in gruppi.setdefault(posizione, []):
            gruppi[posizione].append(candidato.gruppo)
        canali.setdefault(posizione, set()).update(candidato.canali)
        coseni[posizione] = max(coseni.get(posizione, candidato.coseno), candidato.coseno)
    ordine = sorted(gruppi, key=lambda p: _chiave_ordine(indice.chunk[p]))
    return [
        _chunk_trovato(
            indice.chunk[p],
            gruppi[p],
            [canale for canale in Canale if canale in canali[p]],
            round(coseni[p], cfg.decimali_coseno),
        )
        for p in ordine
    ]


def _chiave_ordine(chunk: Chunk) -> tuple[str, str, int]:
    """Ordine dell'output: documentName, documentID, posizione (B19)."""
    return chunk.documentName, chunk.documentID, chunk.posizione


def _chunk_trovato(
    chunk: Chunk, gruppi: list[str], canali: list[Canale], coseno: float
) -> ChunkTrovato:
    """Chunk nel formato di output della specifica."""
    return ChunkTrovato(
        chunk_id=chunk.chunk_id,
        documentName=chunk.documentName,
        pageIds=list(chunk.pageIds),
        pagine=list(chunk.pagine),
        sezione=chunk.sezione,
        percorso=chunk.percorso,
        gruppi=gruppi,
        trovato_da=canali,
        coseno=coseno,
        testo=chunk.testo,
    )
