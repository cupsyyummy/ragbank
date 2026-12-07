"""Composizione dei passi di chunking di un documento."""

from collections.abc import Sequence

from core.chunking.contatore import ContatoreStimato, ContatoreToken
from core.chunking.dimensioni import componi_parti, percorso_di, renderizza, testo_indicizzato
from core.chunking.indice_doc import rimuovi_blocchi_indice
from core.chunking.paragrafi import calcola_norma
from core.chunking.pulizia import rimuovi_intestazioni
from core.chunking.righe import classifica_righe
from core.chunking.tipi import ParteChunk
from core.chunking.titoli import costruisci_sezioni
from core.config import CONFIG_CHUNKING, ConfigChunking
from core.schemi import Avviso, Chunk, CodiceAvviso, DocumentoNormalizzato

MESSAGGI: dict[CodiceAvviso, str] = {
    CodiceAvviso.DOCUMENTO_SENZA_CHUNK: "Il documento non ha testo indicizzabile",
    CodiceAvviso.PARAGRAFO_DIVISO_PER_FRASI: "Paragrafo oltre il massimo diviso per frasi",
    CodiceAvviso.BLOCCO_OLTRE_MASSIMO: "Blocco indivisibile oltre il massimo di token",
}


def crea_chunk(
    documento: DocumentoNormalizzato,
    case_id: str,
    cfg: ConfigChunking = CONFIG_CHUNKING,
    contatore: ContatoreToken | None = None,
) -> tuple[list[Chunk], list[Avviso]]:
    """Trasforma un documento normalizzato in chunk con i relativi metadati."""
    conteggio = contatore if contatore is not None else ContatoreStimato(cfg.fattore_token)
    numero_pagine = max((pagina.pageNumber for pagina in documento.pagine), default=0)
    pulite = rimuovi_intestazioni(documento.pagine, cfg)
    righe = rimuovi_blocchi_indice(pulite, cfg, numero_pagine)
    classificate = classifica_righe(righe, cfg)
    sezioni = costruisci_sezioni(classificate, calcola_norma(righe), cfg)
    radice = documento.documentType or documento.documentName
    parti, codici = componi_parti(sezioni, radice, conteggio, cfg)
    if not parti:
        codici = [CodiceAvviso.DOCUMENTO_SENZA_CHUNK]
    chunk = [
        _crea_chunk_singolo(documento, case_id, posizione, parte, radice, cfg)
        for posizione, parte in enumerate(parti)
    ]
    return chunk, _avvisi(documento.documentID, codici)


def _crea_chunk_singolo(
    documento: DocumentoNormalizzato,
    case_id: str,
    posizione: int,
    parte: ParteChunk,
    radice: str,
    cfg: ConfigChunking,
) -> Chunk:
    """Compone testo e metadati di un chunk."""
    pagine = _pagine_della_parte(parte)
    percorso = percorso_di(radice, parte.sezione)
    testo = renderizza(parte.blocchi)
    return Chunk(
        caseID=case_id,
        documentID=documento.documentID,
        documentName=documento.documentName,
        documentType=documento.documentType,
        chunk_id=f"{documento.documentID}#{posizione:04d}",
        posizione=posizione,
        pageIds=tuple(f"{documento.documentID}_P{numero}" for numero in pagine),
        pagine=(pagine[0], pagine[-1]),
        sezione=parte.sezione.titolo,
        percorso=percorso,
        parte=parte.parte,
        testo=testo,
        testo_indicizzato=testo_indicizzato(percorso, testo, cfg),
        layout=parte.layout,
    )


def _pagine_della_parte(parte: ParteChunk) -> list[int]:
    """Pagine del contenuto; la prima parte comprende anche la pagina del titolo."""
    numeri = {numero for blocco in parte.blocchi for numero in blocco.pagine}
    titolo = parte.sezione.blocco_titolo
    if titolo is not None and (parte.parte is None or parte.parte.startswith("1/")):
        numeri |= titolo.pagine
    return sorted(numeri)


def _avvisi(document_id: str, codici: Sequence[CodiceAvviso]) -> list[Avviso]:
    """Crea gli avvisi del documento, senza testo."""
    return [
        Avviso(codice=codice, messaggio=MESSAGGI[codice], documentID=document_id)
        for codice in codici
    ]
