"""Test della lettura diretta di PDF e Word (dati sintetici)."""

from pathlib import Path

import docx
import pytest

from core.input import analizza_pratica, valida_pratica
from fei_agent.caricamento import ErroreCaricamento, carica_caso, carica_documento, pratica_da_documenti
from tests.fixtures.fei.contratti import genera


@pytest.fixture(scope="module")
def file_sintetici(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[Path]]:
    return genera(tmp_path_factory.mktemp("fei"))


def test_pdf_letto_con_pagine_e_righe(file_sintetici: dict[int, list[Path]]) -> None:
    documento = carica_documento(file_sintetici[1][0], 1)
    assert documento.dati["pageCount"] >= 2  # il contratto occupa più pagine
    testo = " ".join(p["pageText"] for p in documento.dati["pages"])
    assert "Software as a Service" in testo
    riga = documento.dati["pages"][0]["lines"][0]
    assert 0.0 <= riga["top"] <= 1.0 and 0.0 <= riga["width"] <= 1.0
    assert not documento.e_word


def test_word_in_pagine_virtuali_con_numero_di_paragrafo(file_sintetici: dict[int, list[Path]]) -> None:
    documento = carica_documento(file_sintetici[2][0], 1)
    assert documento.e_word
    assert documento.etichetta_posizione(1, "Il servizio è erogato dall'Italia") == "par. 7"
    assert documento.etichetta_posizione(1).startswith("par. 1-")
    assert documento.etichetta_posizione(1, "frase che non esiste nel documento").startswith("par. 1-")


def test_pratica_accettata_da_core(file_sintetici: dict[int, list[Path]]) -> None:
    documenti = carica_caso(file_sintetici[2] + file_sintetici[1][:1][:0])
    dati = pratica_da_documenti("FEI-0001", documenti)
    _, avvisi = valida_pratica(analizza_pratica(dati))
    assert avvisi == []


def test_ordine_stabile_e_nomi_duplicati(tmp_path: Path, file_sintetici: dict[int, list[Path]]) -> None:
    documenti = carica_caso(list(reversed(file_sintetici[1])))
    assert [d.documentID for d in documenti] == [f"DOC{i:02d}" for i in range(1, len(documenti) + 1)]
    assert [d.documentName for d in documenti] == sorted(d.documentName for d in documenti)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    copie = [tmp_path / "a" / "x.pdf", tmp_path / "b" / "x.pdf"]
    with pytest.raises(ErroreCaricamento):
        carica_caso(copie)


def test_formato_non_supportato_e_file_illeggibile(tmp_path: Path) -> None:
    (tmp_path / "x.txt").write_text("ciao")
    with pytest.raises(ErroreCaricamento, match="non supportato"):
        carica_documento(tmp_path / "x.txt", 1)
    (tmp_path / "rotto.pdf").write_bytes(b"non e' un pdf SEGRETO")
    with pytest.raises(ErroreCaricamento) as errore:
        carica_documento(tmp_path / "rotto.pdf", 1)
    assert "SEGRETO" not in str(errore.value)  # il messaggio non espone il contenuto


def test_word_vuoto_rifiutato(tmp_path: Path) -> None:
    docx.Document().save(str(tmp_path / "vuoto.docx"))
    with pytest.raises(ErroreCaricamento, match="vuoto"):
        carica_documento(tmp_path / "vuoto.docx", 1)


def test_tabella_word_una_riga_per_blocco(tmp_path: Path) -> None:
    d = docx.Document()
    d.add_paragraph("Introduzione al servizio.")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "Paese di erogazione"
    t.rows[0].cells[1].text = "Italia"
    d.save(str(tmp_path / "t.docx"))
    documento = carica_documento(tmp_path / "t.docx", 1)
    assert "Paese di erogazione : Italia" in documento.dati["pages"][0]["pageText"]
