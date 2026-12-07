"""Test di schema, validazione e normalizzazione dell'input OCR."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from core.config import ConfigInput
from core.input import ErroreInputPratica, analizza_pratica, valida_pratica
from core.schemi import Avviso, CodiceAvviso, PraticaNormalizzata

FIXTURE = Path(__file__).parent / "fixtures" / "pratica_minima.json"
FIXTURE_OCR = Path(__file__).parent / "fixtures" / "ocr_sintetico_contratto.json"
TESTO_RISERVATO = "TESTO_RISERVATO_FINTO"


@pytest.fixture
def dati() -> dict[str, Any]:
    """Copia modificabile della pratica sintetica."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def normalizza(dati: dict[str, Any]) -> tuple[PraticaNormalizzata, list[Avviso]]:
    """Esegue l'intero percorso di lettura e validazione."""
    return valida_pratica(analizza_pratica(dati))


def codici(avvisi: list[Avviso]) -> list[CodiceAvviso]:
    """Elenco dei codici degli avvisi."""
    return [avviso.codice for avviso in avvisi]


def campi_errore(dati: object) -> dict[str, str]:
    """Campi e codici dell'errore di input atteso."""
    with pytest.raises(ErroreInputPratica) as info:
        analizza_pratica(dati)
    return {dettaglio.campo: dettaglio.codice for dettaglio in info.value.dettagli}


def test_fixture_ocr_con_case_id_si_normalizza() -> None:
    """Il JSON sintetico con la forma dell'output OCR (caseID, documentType) passa la validazione senza avvisi."""
    dati = json.loads(FIXTURE_OCR.read_text(encoding="utf-8"))
    pratica, avvisi = normalizza(dati)
    assert avvisi == []
    assert pratica.caseID == dati["caseID"]
    assert len(pratica.documenti) == len(dati["documents"])


def test_pratica_valida_senza_avvisi(dati: dict[str, Any]) -> None:
    pratica, avvisi = normalizza(dati)
    assert avvisi == []
    assert pratica.caseID == "CASO_SINTETICO_001"
    assert [documento.documentId for documento in pratica.documenti] == ["DOC1", "DOC2"]
    pagina = pratica.documenti[0].pagine[1]
    assert pagina.pageId == "DOC1_P2"
    assert pagina.ha_coordinate is True
    assert pagina.righe[1].testo == "DURATA"
    assert pagina.righe[1].pagina == 2
    assert pagina.righe[1].top == pytest.approx(0.13)


def test_caselle_conservate(dati: dict[str, Any]) -> None:
    pratica, _ = normalizza(dati)
    testi = [riga.testo for riga in pratica.documenti[1].pagine[0].righe]
    assert "[X] Dichiaro" in testi
    assert "[ ] Non dichiaro" in testi


def test_campi_extra_ignorati(dati: dict[str, Any]) -> None:
    dati["campo_futuro"] = 1
    dati["documents"][0]["altro"] = "x"
    _, avvisi = normalizza(dati)
    assert avvisi == []


def test_document_type_nullo_diventa_vuoto(dati: dict[str, Any]) -> None:
    dati["documents"][0]["documentType"] = None
    pratica, _ = normalizza(dati)
    assert pratica.documenti[0].documentType == ""


def test_document_type_assente_diventa_vuoto(dati: dict[str, Any]) -> None:
    del dati["documents"][0]["documentType"]
    pratica, _ = normalizza(dati)
    assert pratica.documenti[0].documentType == ""


def test_pagine_ordinate(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"].reverse()
    pratica, avvisi = normalizza(dati)
    assert avvisi == []
    assert [pagina.pageNumber for pagina in pratica.documenti[0].pagine] == [1, 2]


def test_ordine_delle_righe_conservato(dati: dict[str, Any]) -> None:
    pagina = dati["documents"][0]["pages"][0]
    pagina["lines"][0]["top"], pagina["lines"][2]["top"] = 0.16, 0.10
    pratica, _ = normalizza(dati)
    assert pratica.documenti[0].pagine[0].righe[0].testo == "1."


def test_pagina_duplicata_tiene_la_prima(dati: dict[str, Any]) -> None:
    pagine = dati["documents"][0]["pages"]
    duplicata = copy.deepcopy(pagine[1])
    duplicata["pageText"] = "Seconda versione"
    duplicata["lines"] = [
        {"text": "Seconda versione", "top": 0.1, "left": 0.1, "width": 0.2, "height": 0.02}
    ]
    pagine.append(duplicata)
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGINA_DUPLICATA]
    assert avvisi[0].pageNumber == 2
    assert len(pratica.documenti[0].pagine) == 2
    assert pratica.documenti[0].pagine[1].righe[1].testo == "DURATA"


def test_page_count_maggiore_delle_pagine(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pageCount"] = 5
    _, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGE_COUNT_INCOERENTE, CodiceAvviso.PAGINE_MANCANTI]
    assert "3" in avvisi[1].messaggio


def test_page_count_minore_delle_pagine(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pageCount"] = 1
    _, avvisi = normalizza(dati)
    assert codici(avvisi) == [
        CodiceAvviso.PAGE_COUNT_INCOERENTE,
        CodiceAvviso.PAGINA_OLTRE_PAGE_COUNT,
    ]
    assert avvisi[1].pageNumber == 2


def test_buco_con_conteggio_uguale(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][1]["pageNumber"] = 3
    _, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGINE_MANCANTI, CodiceAvviso.PAGINA_OLTRE_PAGE_COUNT]


def test_page_count_enorme_non_blocca(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pageCount"] = 10**15
    _, avvisi = normalizza(dati)
    assert CodiceAvviso.PAGINE_MANCANTI in codici(avvisi)
    assert len(avvisi) == 2


def test_documento_senza_pagine(dati: dict[str, Any]) -> None:
    documento = dati["documents"][0]
    documento["pages"] = []
    documento["pageCount"] = 0
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.DOCUMENTO_SENZA_PAGINE]
    assert pratica.documenti[0].pagine == ()


def test_page_text_incoerente_usa_lines(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["pageText"] = "Testo diverso"
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGE_TEXT_INCOERENTE]
    assert pratica.documenti[0].pagine[0].righe[0].testo == "1."


def test_page_text_vuoto_con_lines_e_incoerente(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["pageText"] = ""
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGE_TEXT_INCOERENTE]
    assert len(pratica.documenti[0].pagine[0].righe) == 3


def test_differenze_di_spazi_sono_coerenti(dati: dict[str, Any]) -> None:
    pagina = dati["documents"][0]["pages"][0]
    pagina["pageText"] = "  " + pagina["pageText"].replace("\n", " \r\n  ") + "\n"
    _, avvisi = normalizza(dati)
    assert avvisi == []


def test_lines_vuote_usa_page_text(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["lines"] = []
    pratica, avvisi = normalizza(dati)
    pagina = pratica.documenti[0].pagine[0]
    assert codici(avvisi) == [CodiceAvviso.RIGHE_ASSENTI]
    assert [riga.testo for riga in pagina.righe] == [
        "1.",
        "OGGETTO DEL CONTRATTO",
        "Il presente testo è inventato.",
    ]
    assert pagina.ha_coordinate is False
    assert all(riga.top is None for riga in pagina.righe)


def test_righe_vuote_scartate(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["lines"].insert(
        1, {"text": "   ", "top": 0.11, "left": 0.1, "width": 0.1, "height": 0.02}
    )
    pratica, avvisi = normalizza(dati)
    assert avvisi == []
    assert len(pratica.documenti[0].pagine[0].righe) == 3


@pytest.mark.parametrize("testo", ["", "  \n "])
def test_pagina_vuota(dati: dict[str, Any], testo: str) -> None:
    pagina = dati["documents"][0]["pages"][0]
    pagina["pageText"] = testo
    pagina["lines"] = []
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGINA_VUOTA]
    assert pratica.documenti[0].pagine[0].righe == ()
    assert pratica.documenti[0].pagine[0].ha_coordinate is False


@pytest.mark.parametrize("campo", ["top", "left", "width", "height"])
@pytest.mark.parametrize("valore", [-0.01, 1.01, float("nan"), float("inf")])
def test_coordinate_anomale(dati: dict[str, Any], campo: str, valore: float) -> None:
    dati["documents"][0]["pages"][0]["lines"][1][campo] = valore
    pratica, avvisi = normalizza(dati)
    pagina = pratica.documenti[0].pagine[0]
    assert codici(avvisi) == [CodiceAvviso.COORDINATE_ANOMALE]
    assert pagina.righe[1].testo == "OGGETTO DEL CONTRATTO"
    assert pagina.righe[1].ha_coordinate is False
    assert pagina.righe[0].ha_coordinate is True
    assert pagina.ha_coordinate is False


def test_coordinate_ai_limiti_e_intere(dati: dict[str, Any]) -> None:
    linea = dati["documents"][0]["pages"][0]["lines"][0]
    linea.update(top=0, left=1, width=0.0, height=1.0)
    pratica, avvisi = normalizza(dati)
    assert avvisi == []
    assert pratica.documenti[0].pagine[0].righe[0].left == 1.0


def test_intervallo_coordinate_configurabile(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["lines"][0]["top"] = 1.5
    cfg = ConfigInput(coordinata_max=2.0)
    _, avvisi = valida_pratica(analizza_pratica(dati), cfg)
    assert avvisi == []


@pytest.mark.parametrize(
    ("modifica", "campo"),
    [
        (lambda d: d.pop("caseID"), "caseID"),
        (lambda d: d.update(caseID="  "), "caseID"),
        (lambda d: d.update(caseID=7), "caseID"),
        (lambda d: d.update(documents=[]), "documents"),
        (lambda d: d["documents"][0].update(documentId=""), "documents.0.documentId"),
        (lambda d: d["documents"][0].pop("documentName"), "documents.0.documentName"),
        (lambda d: d["documents"][0].update(pageCount=-1), "documents.0.pageCount"),
        (lambda d: d["documents"][0].update(pageCount="2"), "documents.0.pageCount"),
        (lambda d: d["documents"][0].update(pageCount=True), "documents.0.pageCount"),
        (lambda d: d["documents"][0]["pages"][0].update(pageNumber=0),
         "documents.0.pages.0.pageNumber"),
        (lambda d: d["documents"][0]["pages"][0].pop("pageText"),
         "documents.0.pages.0.pageText"),
        (lambda d: d["documents"][0]["pages"][0]["lines"][0].update(top="0.1"),
         "documents.0.pages.0.lines.0.top"),
        (lambda d: d["documents"][0]["pages"][0]["lines"][0].update(top=True),
         "documents.0.pages.0.lines.0.top"),
    ],
)
def test_struttura_non_valida(dati: dict[str, Any], modifica: Any, campo: str) -> None:
    modifica(dati)
    assert campo in campi_errore(dati)


@pytest.mark.parametrize("valore", [None, [], "testo", 3])
def test_radice_non_valida(valore: object) -> None:
    assert "pratica" in campi_errore(valore)


def test_document_id_duplicato(dati: dict[str, Any]) -> None:
    dati["documents"][1]["documentId"] = "DOC1"
    assert campi_errore(dati) == {"pratica": "documento_duplicato"}


def test_errore_non_espone_valori(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["lines"][0]["top"] = TESTO_RISERVATO
    dati["documents"][0]["pages"][0]["pageNumber"] = TESTO_RISERVATO
    with pytest.raises(ErroreInputPratica) as info:
        analizza_pratica(dati)
    errore = info.value
    assert TESTO_RISERVATO not in str(errore)
    assert TESTO_RISERVATO not in repr(errore)
    assert TESTO_RISERVATO not in repr(errore.dettagli)
    assert errore.__cause__ is None
    assert errore.__context__ is None


def _marca_documento(documento: dict[str, Any]) -> None:
    """Inserisce il marcatore riservato in nome, righe e pageText."""
    documento["documentName"] = TESTO_RISERVATO
    for pagina in documento["pages"]:
        for linea in pagina["lines"]:
            linea["text"] = TESTO_RISERVATO
        pagina["pageText"] = "\n".join(linea["text"] for linea in pagina["lines"])


SCENARI_AVVISI: dict[CodiceAvviso, Any] = {
    CodiceAvviso.DOCUMENTO_SENZA_PAGINE: lambda d: d.update(pages=[], pageCount=0),
    CodiceAvviso.PAGINA_DUPLICATA: lambda d: d["pages"].append(copy.deepcopy(d["pages"][0])),
    CodiceAvviso.PAGE_COUNT_INCOERENTE: lambda d: d.update(pageCount=1),
    CodiceAvviso.PAGINE_MANCANTI: lambda d: d.update(pageCount=5),
    CodiceAvviso.PAGINA_OLTRE_PAGE_COUNT: lambda d: d.update(pageCount=1),
    CodiceAvviso.PAGE_TEXT_INCOERENTE: lambda d: d["pages"][0].update(
        pageText=TESTO_RISERVATO + " altro"
    ),
    CodiceAvviso.RIGHE_ASSENTI: lambda d: d["pages"][0].update(lines=[]),
    CodiceAvviso.PAGINA_VUOTA: lambda d: d["pages"][0].update(lines=[], pageText=""),
    CodiceAvviso.COORDINATE_ANOMALE: lambda d: d["pages"][0]["lines"][0].update(top=2.0),
    CodiceAvviso.TESTO_NON_VALIDO: lambda d: d.update(documentName=TESTO_RISERVATO + "\ud800"),
}


CODICI_CHUNKING = {
    CodiceAvviso.DOCUMENTO_SENZA_CHUNK,
    CodiceAvviso.PARAGRAFO_DIVISO_PER_FRASI,
    CodiceAvviso.BLOCCO_OLTRE_MASSIMO,
}
# Avvisi della ricerca: coperti da tests/test_famiglie.py
CODICI_RICERCA = {
    CodiceAvviso.QUERY_NON_UFFICIALI,
    CodiceAvviso.GRUPPO_SCONOSCIUTO,
    CodiceAvviso.GRUPPO_DUPLICATO,
    CodiceAvviso.FAMIGLIE_MANCANTI,
    CodiceAvviso.QUERY_DIVERSE,
}
# Avviso di /index quando il salvataggio viene superato: coperto da tests/test_indice.py
CODICI_INDICIZZAZIONE = {CodiceAvviso.INDICE_SOSTITUITO}


def test_scenari_coprono_tutti_i_codici() -> None:
    assert set(SCENARI_AVVISI) == (
        set(CodiceAvviso) - CODICI_CHUNKING - CODICI_RICERCA - CODICI_INDICIZZAZIONE
    )


@pytest.mark.parametrize("codice", list(SCENARI_AVVISI))
def test_avvisi_non_espongono_testo(dati: dict[str, Any], codice: CodiceAvviso) -> None:
    documento = dati["documents"][0]
    _marca_documento(documento)
    SCENARI_AVVISI[codice](documento)
    _, avvisi = normalizza(dati)
    assert codice in codici(avvisi)
    assert all(TESTO_RISERVATO not in avviso.model_dump_json() for avviso in avvisi)


def test_repr_e_str_non_espongono_testo(dati: dict[str, Any]) -> None:
    _marca_documento(dati["documents"][0])
    grezza = analizza_pratica(dati)
    pratica, _ = valida_pratica(grezza)
    documento_grezzo = grezza.documents[0]
    pagina_grezza = documento_grezzo.pages[0]
    documento = pratica.documenti[0]
    pagina = documento.pagine[0]
    oggetti = [
        grezza, documento_grezzo, pagina_grezza, pagina_grezza.lines[0],
        pratica, documento, pagina, pagina.righe[0],
    ]
    for oggetto in oggetti:
        assert TESTO_RISERVATO not in repr(oggetto), type(oggetto).__name__
        assert TESTO_RISERVATO not in str(oggetto), type(oggetto).__name__


def test_identificativo_con_surrogato_rifiutato(dati: dict[str, Any]) -> None:
    dati["documents"][0]["documentId"] = "DOC\ud800"
    assert campi_errore(dati) == {"documents.0.documentId": "identificativo_non_valido"}


def test_surrogati_nel_testo_sostituiti(dati: dict[str, Any]) -> None:
    pagina = dati["documents"][0]["pages"][0]
    pagina["lines"][2]["text"] = "Testo \ud800 inventato"
    pagina["pageText"] = "1.\nOGGETTO DEL CONTRATTO\nTesto \ud800 inventato"
    dati["documents"][0]["documentType"] = "tipo\udfff"
    pratica, avvisi = normalizza(dati)
    documento = pratica.documenti[0]
    assert codici(avvisi) == [CodiceAvviso.TESTO_NON_VALIDO, CodiceAvviso.TESTO_NON_VALIDO]
    assert documento.documentType == "tipo�"
    assert documento.pagine[0].righe[2].testo == "Testo � inventato"
    documento.pagine[0].righe[2].testo.encode("utf-8")
    assert all(avviso.model_dump_json() for avviso in avvisi)


@pytest.mark.parametrize("valore", [10**400, -(10**400)])
def test_coordinata_intera_enorme_e_avviso(dati: dict[str, Any], valore: int) -> None:
    dati["documents"][0]["pages"][0]["lines"][0]["top"] = valore
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.COORDINATE_ANOMALE]
    assert pratica.documenti[0].pagine[0].righe[0].ha_coordinate is False


@pytest.mark.parametrize(
    "coordinate",
    [{"left": 0.9, "width": 0.5}, {"top": 0.99, "height": 0.5}],
)
def test_riquadro_fuori_pagina(dati: dict[str, Any], coordinate: dict[str, float]) -> None:
    dati["documents"][0]["pages"][0]["lines"][0].update(coordinate)
    _, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.COORDINATE_ANOMALE]


def test_riquadro_entro_tolleranza(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["lines"][0].update(top=0.99, height=0.015)
    _, avvisi = normalizza(dati)
    assert avvisi == []


def test_page_count_smisurato_non_entra_nel_messaggio(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pageCount"] = 10**5000
    _, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.PAGE_COUNT_INCOERENTE, CodiceAvviso.PAGINE_MANCANTI]
    assert all(len(avviso.messaggio) < 100 for avviso in avvisi)


def test_numero_pagina_oltre_il_massimo(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pages"][0]["pageNumber"] = 10**5000
    assert "documents.0.pages.0.pageNumber" in campi_errore(dati)


def test_a_capo_interno_alla_riga_compattato(dati: dict[str, Any]) -> None:
    pagina = dati["documents"][0]["pages"][0]
    pagina["lines"][2]["text"] = "uno\ndue"
    pagina["pageText"] = "1.\nOGGETTO DEL CONTRATTO\nuno\ndue"
    pratica, avvisi = normalizza(dati)
    assert avvisi == []
    assert pratica.documenti[0].pagine[0].righe[2].testo == "uno due"


def test_lines_solo_vuote_usa_page_text(dati: dict[str, Any]) -> None:
    pagina = dati["documents"][0]["pages"][0]
    pagina["lines"] = [{"text": "  ", "top": 0.1, "left": 0.1, "width": 0.1, "height": 0.02}]
    pratica, avvisi = normalizza(dati)
    assert codici(avvisi) == [CodiceAvviso.RIGHE_ASSENTI]
    assert "non contiene testo" in avvisi[0].messaggio
    assert len(pratica.documenti[0].pagine[0].righe) == 3


def test_determinismo(dati: dict[str, Any]) -> None:
    dati["documents"][0]["pageCount"] = 4
    dati["documents"][0]["pages"][0]["pageText"] = "Diverso"
    primo = normalizza(copy.deepcopy(dati))
    secondo = normalizza(copy.deepcopy(dati))
    assert primo == secondo


def test_core_non_dipende_da_azure() -> None:
    import ast

    cartella = Path(__file__).parent.parent / "core"
    for file in cartella.rglob("*.py"):
        albero = ast.parse(file.read_text(encoding="utf-8"))
        moduli = [
            nome
            for nodo in ast.walk(albero)
            for nome in (
                [alias.name for alias in nodo.names] if isinstance(nodo, ast.Import)
                else [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) else []
            )
        ]
        assert not any(modulo.split(".")[0] == "azure" for modulo in moduli), file.name
