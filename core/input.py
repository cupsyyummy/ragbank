"""Lettura, validazione e normalizzazione della pratica prodotta dall'OCR."""

import math
from dataclasses import dataclass

from pydantic import ValidationError

from core.config import CONFIG_INPUT, ConfigInput
from core.schemi import (
    RE_SURROGATI,
    Avviso,
    CodiceAvviso,
    DocumentoInput,
    DocumentoNormalizzato,
    LineaOCR,
    PaginaInput,
    PaginaNormalizzata,
    PraticaInput,
    PraticaNormalizzata,
    RigaNormalizzata,
)


@dataclass(frozen=True)
class DettaglioErrore:
    """Campo non valido e tipo di errore, senza il valore ricevuto."""

    campo: str
    codice: str


class ErroreInputPratica(ValueError):
    """Input strutturalmente non valido. Non espone mai i valori ricevuti."""

    def __init__(self, dettagli: tuple[DettaglioErrore, ...]) -> None:
        super().__init__(f"input non valido: {len(dettagli)} errori")
        self.dettagli = dettagli


def analizza_pratica(dati: object) -> PraticaInput:
    """Converte i dati grezzi in PraticaInput o solleva ErroreInputPratica."""
    try:
        return PraticaInput.model_validate(dati)
    except ValidationError as errore:
        dettagli = tuple(
            DettaglioErrore(
                campo=".".join(str(parte) for parte in voce["loc"]) or "pratica",
                codice=voce["type"],
            )
            for voce in errore.errors(
                include_url=False, include_input=False, include_context=False
            )
        )
    # Fuori dall'except: la causa originale non resta collegata all'eccezione.
    raise ErroreInputPratica(dettagli)


def valida_pratica(
    pratica: PraticaInput, cfg: ConfigInput = CONFIG_INPUT
) -> tuple[PraticaNormalizzata, list[Avviso]]:
    """Normalizza la pratica e raccoglie le incoerenze come avvisi."""
    documenti: list[DocumentoNormalizzato] = []
    avvisi: list[Avviso] = []
    for documento in pratica.documents:
        normalizzato, avvisi_documento = _normalizza_documento(documento, cfg)
        documenti.append(normalizzato)
        avvisi.extend(avvisi_documento)
    return PraticaNormalizzata(pratica.caseID, tuple(documenti)), avvisi


def _normalizza_documento(
    documento: DocumentoInput, cfg: ConfigInput
) -> tuple[DocumentoNormalizzato, list[Avviso]]:
    """Ordina le pagine, controlla pageCount e normalizza ogni pagina."""
    pagine, avvisi = _seleziona_pagine(documento)
    avvisi.extend(_controlla_page_count(documento, pagine, cfg))
    nome = _ripara_testo(documento.documentName)
    tipo = _ripara_testo(documento.documentType)
    if nome != documento.documentName or tipo != documento.documentType:
        avvisi.append(
            Avviso(
                codice=CodiceAvviso.TESTO_NON_VALIDO,
                messaggio="Caratteri non validi sostituiti nei metadati del documento",
                documentID=documento.documentID,
            )
        )
    normalizzate: list[PaginaNormalizzata] = []
    for pagina in pagine:
        normalizzata, avvisi_pagina = _normalizza_pagina(documento.documentID, pagina, cfg)
        normalizzate.append(normalizzata)
        avvisi.extend(avvisi_pagina)
    risultato = DocumentoNormalizzato(
        documentID=documento.documentID,
        documentName=nome,
        documentType=tipo,
        pagine=tuple(normalizzate),
    )
    return risultato, avvisi


def _seleziona_pagine(documento: DocumentoInput) -> tuple[list[PaginaInput], list[Avviso]]:
    """Ordina le pagine in modo stabile e, tra i duplicati, tiene la prima ricevuta."""
    if not documento.pages:
        avviso = Avviso(
            codice=CodiceAvviso.DOCUMENTO_SENZA_PAGINE,
            messaggio="Il documento non contiene pagine",
            documentID=documento.documentID,
        )
        return [], [avviso]

    pagine: list[PaginaInput] = []
    avvisi: list[Avviso] = []
    for pagina in sorted(documento.pages, key=lambda voce: voce.pageNumber):
        if pagine and pagine[-1].pageNumber == pagina.pageNumber:
            avvisi.append(
                Avviso(
                    codice=CodiceAvviso.PAGINA_DUPLICATA,
                    messaggio="Pagina duplicata: viene tenuta la prima ricevuta",
                    documentID=documento.documentID,
                    pageNumber=pagina.pageNumber,
                )
            )
            continue
        pagine.append(pagina)
    return pagine, avvisi


def _controlla_page_count(
    documento: DocumentoInput, pagine: list[PaginaInput], cfg: ConfigInput
) -> list[Avviso]:
    """Confronta pageCount con le pagine uniche presenti."""
    avvisi: list[Avviso] = []
    if documento.pageCount != len(pagine):
        dichiarate = _numero_leggibile(documento.pageCount, cfg)
        avvisi.append(
            Avviso(
                codice=CodiceAvviso.PAGE_COUNT_INCOERENTE,
                messaggio=f"pageCount {dichiarate}, pagine presenti {len(pagine)}",
                documentID=documento.documentID,
            )
        )

    # Calcolo senza scorrere 1..pageCount: il valore arriva dall'esterno e può essere enorme.
    entro_limite = sum(1 for pagina in pagine if pagina.pageNumber <= documento.pageCount)
    mancanti = documento.pageCount - entro_limite
    if mancanti > 0:
        avvisi.append(
            Avviso(
                codice=CodiceAvviso.PAGINE_MANCANTI,
                messaggio=f"Pagine mancanti rispetto a pageCount: {_numero_leggibile(mancanti, cfg)}",
                documentID=documento.documentID,
            )
        )
    avvisi.extend(
        Avviso(
            codice=CodiceAvviso.PAGINA_OLTRE_PAGE_COUNT,
            messaggio="Numero di pagina maggiore di pageCount",
            documentID=documento.documentID,
            pageNumber=pagina.pageNumber,
        )
        for pagina in pagine
        if pagina.pageNumber > documento.pageCount
    )
    return avvisi


def _normalizza_pagina(
    document_id: str, pagina: PaginaInput, cfg: ConfigInput
) -> tuple[PaginaNormalizzata, list[Avviso]]:
    """Costruisce le righe da lines, oppure da pageText se lines non ha testo."""
    pagina, riparata = _ripara_pagina(pagina)
    linee = [linea for linea in pagina.lines if linea.text.strip()]
    if linee:
        righe, avvisi = _righe_da_linee(document_id, pagina, linee, cfg)
    elif pagina.pageText.strip():
        righe, avvisi = _righe_da_page_text(document_id, pagina)
    else:
        righe = ()
        avvisi = [
            _avviso_pagina(
                CodiceAvviso.PAGINA_VUOTA, "La pagina non contiene testo", document_id, pagina
            )
        ]
    if riparata:
        avvisi.append(
            _avviso_pagina(
                CodiceAvviso.TESTO_NON_VALIDO,
                "Caratteri non validi sostituiti nel testo della pagina",
                document_id,
                pagina,
            )
        )
    normalizzata = PaginaNormalizzata(
        pageNumber=pagina.pageNumber,
        pageId=f"{document_id}_P{pagina.pageNumber}",
        righe=righe,
        ha_coordinate=bool(righe) and all(riga.ha_coordinate for riga in righe),
    )
    return normalizzata, avvisi


def _righe_da_linee(
    document_id: str, pagina: PaginaInput, linee: list[LineaOCR], cfg: ConfigInput
) -> tuple[tuple[RigaNormalizzata, ...], list[Avviso]]:
    """Usa lines come fonte, nell'ordine dell'OCR, e controlla la coerenza con pageText."""
    righe = tuple(_riga_da_linea(linea, pagina.pageNumber, cfg) for linea in linee)
    avvisi: list[Avviso] = []
    if _compatta("\n".join(linea.text for linea in linee)) != _compatta(pagina.pageText):
        avvisi.append(
            _avviso_pagina(
                CodiceAvviso.PAGE_TEXT_INCOERENTE,
                "pageText non coincide con lines: viene usato lines",
                document_id,
                pagina,
            )
        )
    anomale = sum(1 for riga in righe if not riga.ha_coordinate)
    if anomale:
        avvisi.append(
            _avviso_pagina(
                CodiceAvviso.COORDINATE_ANOMALE,
                f"Righe con coordinate fuori intervallo: {anomale}",
                document_id,
                pagina,
            )
        )
    return righe, avvisi


def _righe_da_page_text(
    document_id: str, pagina: PaginaInput
) -> tuple[tuple[RigaNormalizzata, ...], list[Avviso]]:
    """Ricava le righe da pageText, senza coordinate."""
    righe = tuple(
        RigaNormalizzata(testo=_compatta(testo), pagina=pagina.pageNumber)
        for testo in pagina.pageText.split("\n")
        if testo.strip()
    )
    avviso = _avviso_pagina(
        CodiceAvviso.RIGHE_ASSENTI,
        "lines non contiene testo: righe ricavate da pageText, senza coordinate",
        document_id,
        pagina,
    )
    return righe, [avviso]


def _riga_da_linea(linea: LineaOCR, numero_pagina: int, cfg: ConfigInput) -> RigaNormalizzata:
    """Crea la riga, scartando le coordinate se almeno una è anomala."""
    testo = _compatta(linea.text)  # una riga visiva non contiene a capo
    if not _coordinate_valide(linea, cfg):
        return RigaNormalizzata(testo=testo, pagina=numero_pagina)
    return RigaNormalizzata(
        testo=testo,
        pagina=numero_pagina,
        top=linea.top,
        left=linea.left,
        width=linea.width,
        height=linea.height,
    )


def _coordinate_valide(linea: LineaOCR, cfg: ConfigInput) -> bool:
    """Vero se le coordinate sono nell'intervallo e il riquadro resta nella pagina."""
    singole_valide = all(
        math.isfinite(valore) and cfg.coordinata_min <= valore <= cfg.coordinata_max
        for valore in (linea.top, linea.left, linea.width, linea.height)
    )
    limite = cfg.coordinata_max + cfg.tolleranza_riquadro
    return (
        singole_valide
        and linea.top + linea.height <= limite
        and linea.left + linea.width <= limite
    )


def _compatta(testo: str) -> str:
    """Normalizza spazi e a capo."""
    return " ".join(testo.split())


def _ripara_testo(testo: str) -> str:
    """Sostituisce i surrogati isolati con il carattere di rimpiazzo."""
    return RE_SURROGATI.sub("�", testo)


def _ripara_pagina(pagina: PaginaInput) -> tuple[PaginaInput, bool]:
    """Restituisce la pagina senza surrogati e indica se è stata modificata."""
    testi = [pagina.pageText, *(linea.text for linea in pagina.lines)]
    if not any(RE_SURROGATI.search(testo) for testo in testi):
        return pagina, False
    linee = [
        linea.model_copy(update={"text": _ripara_testo(linea.text)}) for linea in pagina.lines
    ]
    aggiornamento = {"pageText": _ripara_testo(pagina.pageText), "lines": linee}
    return pagina.model_copy(update=aggiornamento), True


def _numero_leggibile(valore: int, cfg: ConfigInput) -> str:
    """Formatta un numero esterno senza copiare nei messaggi valori smisurati."""
    if valore > cfg.numero_pagina_max:
        return f"oltre {cfg.numero_pagina_max}"
    return str(valore)


def _avviso_pagina(
    codice: CodiceAvviso, messaggio: str, document_id: str, pagina: PaginaInput
) -> Avviso:
    """Crea un avviso riferito a una pagina."""
    return Avviso(
        codice=codice,
        messaggio=messaggio,
        documentID=document_id,
        pageNumber=pagina.pageNumber,
    )
