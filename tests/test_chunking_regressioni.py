"""Test di regressione sui problemi trovati dalla revisione del chunking."""

from dataclasses import replace

from core.chunking import crea_chunk
from core.chunking.dimensioni import dividi_per_frasi, renderizza
from core.chunking.indice_doc import rimuovi_blocchi_indice
from core.chunking.paragrafi import calcola_norma, costruisci_blocchi
from core.chunking.pulizia import rimuovi_intestazioni
from core.chunking.righe import classifica_righe, trova_tabelle
from core.chunking.tipi import Blocco, Frammento, TipoBlocco, TipoRiga
from core.config import ConfigChunking
from core.schemi import CodiceAvviso, DocumentoNormalizzato, Layout, RigaNormalizzata
from tests.fixtures.documenti import Riga, documento, frase, pagina

CFG = ConfigChunking()
CFG_PICCOLA = ConfigChunking(max_token=30, min_token=8, fattore_token=1.0)


def righe_di(*voci: object) -> list[RigaNormalizzata]:
    """Righe normalizzate di una pagina sintetica."""
    return list(documento(pagina(*voci)).pagine[0].righe)


def tipi_di(*voci: object) -> list[tuple[str, TipoRiga]]:
    """Testo e tipo delle righe classificate."""
    return [(c.riga.testo, c.tipo) for c in classifica_righe(righe_di(*voci), CFG)]


def blocchi_di(*voci: object) -> list[Blocco]:
    """Blocchi costruiti da una pagina sintetica."""
    righe = righe_di(*voci)
    return costruisci_blocchi(classifica_righe(righe, CFG), calcola_norma(righe), CFG)


def testi_puliti(doc: DocumentoNormalizzato) -> list[str]:
    """Righe rimaste dopo la pulizia."""
    return [riga.testo for riga in rimuovi_intestazioni(doc.pagine, CFG)]


def senza_coordinate(doc: DocumentoNormalizzato) -> DocumentoNormalizzato:
    """Copia del documento con righe prive di coordinate."""
    pagine = tuple(
        replace(
            p,
            righe=tuple(RigaNormalizzata(r.testo, r.pagina) for r in p.righe),
            ha_coordinate=False,
        )
        for p in doc.pagine
    )
    return replace(doc, pagine=pagine)


def test_titoli_in_cima_alla_pagina_conservati() -> None:
    doc = documento(
        pagina(Riga("Articolo 1", 0.05), "Testo uno."),
        pagina(Riga("Articolo 2", 0.05), "Testo due."),
    )
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].sezione == "Articolo 1"
    assert "Articolo 2" in chunk[0].testo


def test_numeri_di_titolo_in_fascia_alta_conservati() -> None:
    doc = documento(
        pagina(Riga("1.", 0.05), Riga("OGGETTO", 0.08), "Testo uno."),
        pagina(Riga("2.", 0.05), Riga("DURATA", 0.08), "Testo due."),
    )
    assert "1." in testi_puliti(doc)
    assert "2." in testi_puliti(doc)


def test_date_diverse_in_fascia_bassa_conservate() -> None:
    doc = documento(
        pagina("Testo.", Riga("Scadenza rata 01/01/2030", 0.93)),
        pagina("Altro.", Riga("Scadenza rata 02/02/2031", 0.93)),
    )
    assert "Scadenza rata 01/01/2030" in testi_puliti(doc)
    assert "Scadenza rata 02/02/2031" in testi_puliti(doc)


def test_etichetta_ripetuta_in_fascia_alta_conservata() -> None:
    doc = documento(
        pagina(Riga("CONTRAENTE", 0.05), Riga(": Primo Fittizio", 0.08), "Altro."),
        pagina(Riga("CONTRAENTE", 0.05), Riga(": Secondo Fittizio", 0.08), "Altro."),
    )
    chunk, _ = crea_chunk(doc, "CASO")
    assert "CONTRAENTE\n: Primo Fittizio" in chunk[0].testo
    assert "CONTRAENTE\n: Secondo Fittizio" in chunk[0].testo


def test_valore_numerico_a_fondo_pagina_conservato() -> None:
    doc = documento(pagina("Testo.", Riga("Numero rate", 0.92), Riga("12", 0.95)))
    assert "12" in testi_puliti(doc)


def test_ultima_cella_numerica_conservata() -> None:
    doc = documento(
        pagina(
            Riga("Voce", 0.92, 0.10), Riga("Quantita", 0.92, 0.40),
            Riga("Canone", 0.95, 0.10), Riga("1", 0.95, 0.40),
        )
    )
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == "Voce | Quantita\nCanone | 1"


def test_importi_con_puntini_non_sono_indice() -> None:
    righe = righe_di(
        "Riepilogo costi:", "Canone mensile..........500", "Spese..........50",
        "Totale..........550", "Fine.",
    )
    assert len(rimuovi_blocchi_indice(righe, CFG, 10)) == 5


def test_voci_oltre_le_pagine_senza_titolo_conservate() -> None:
    righe = righe_di("Canone..........100", "Spese..........200", "Totale..........300")
    assert len(rimuovi_blocchi_indice(righe, CFG, 10)) == 3


def test_clausola_su_piu_righe_resta_intera() -> None:
    risultato = tipi_di(
        "4.2 Il preavviso deve essere comunicato", "con lettera raccomandata entro il mese."
    )
    assert risultato[0] == ("4.2", TipoRiga.TITOLO)
    assert risultato[1] == ("Il preavviso deve essere comunicato", TipoRiga.TESTO)


def test_clausola_con_numero_principale_resta_intera() -> None:
    doc = documento(pagina("1. Il presente contratto ha per oggetto", "la fornitura inventata."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].sezione == "1."
    assert chunk[0].testo == "Il presente contratto ha per oggetto la fornitura inventata."


def test_falso_titolo_a_meta_frase() -> None:
    risultato = tipi_di(
        "Testo che rimanda al punto", "12. Il contraente deve pagare", "entro il mese.",
        "2. DURATA", "Testo durata.", "3. RECESSO", "Testo recesso.",
    )
    assert risultato[1][1] is TipoRiga.TESTO
    assert ("2. DURATA", TipoRiga.TITOLO) in risultato
    assert ("3. RECESSO", TipoRiga.TITOLO) in risultato


def test_importo_con_decimali_non_e_sottosezione() -> None:
    assert tipi_di("12.50 euro per ogni rata")[0][1] is TipoRiga.TESTO


def test_citazioni_a_meta_frase_non_sono_titoli() -> None:
    risultato = tipi_di("Come indicato al punto", "4.2 del presente contratto le parti", "art. 5")
    assert all(tipo is TipoRiga.TESTO for _, tipo in risultato)


def test_etichetta_corta_resta_con_il_valore() -> None:
    doc = documento(pagina(frase(25), "CF", ": AAABBB00A00A000A", frase(25, "altra")))
    chunk, _ = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert any("CF\n: AAABBB00A00A000A" in c.testo for c in chunk)
    assert not any(c.sezione.startswith(":") for c in chunk)


def test_etichetta_con_punti() -> None:
    assert tipi_di("C.F.", ": AAABBB00A00A000A")[0] == ("C.F.", TipoRiga.ETICHETTA)


def test_riga_con_due_punti_non_e_titolo() -> None:
    assert tipi_di("Testo.", ": VALORE ISOLATO")[1][1] is TipoRiga.TESTO


def test_sillabazione_tra_pagine_ha_marcatore() -> None:
    doc = documento(pagina("Il contrat-"), pagina("to resta valido."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == "Il contratto [pag. 2] resta valido."


def test_divisione_per_frasi_conserva_pagina_fine() -> None:
    originale = Blocco(
        TipoBlocco.PARAGRAFO,
        (Frammento("Inizio contratto", 1, " ", 2), Frammento("resta. Altra frase.", 2)),
    )
    frasi = dividi_per_frasi(originale, CFG)
    assert frasi[0].pagine == {1, 2}
    assert frasi[1].pagine == {2}


def test_titolo_padre_resta_nel_chunk_unito() -> None:
    doc = documento(
        pagina("1. OGGETTO", "Testo uno.", "2. DURATA E RECESSO", "2.1 Termini", "Testo due.")
    )
    chunk, _ = crea_chunk(doc, "CASO")
    assert "2. DURATA E RECESSO\n2.1 Termini" in chunk[0].testo


def test_coppie_affiancate_non_sono_tabella() -> None:
    voci: list[object] = [[f"CAMPO {'A' * (i + 2)}", f": valore {i}"] for i in range(12)]
    righe = righe_di(*voci)
    assert trova_tabelle(righe, CFG) == {}
    chunk, _ = crea_chunk(documento(pagina(*voci)), "CASO", CFG_PICCOLA)
    assert len(chunk) > 1
    assert all(c.layout is Layout.MODULO for c in chunk)


def test_etichetta_su_due_righe() -> None:
    assert tipi_di("CODICE", "FISCALE", ": AAABBB00A00A000A") == [
        ("CODICE FISCALE", TipoRiga.ETICHETTA),
        (": AAABBB00A00A000A", TipoRiga.VALORE),
    ]


def test_titolo_su_piu_righe() -> None:
    risultato = tipi_di("1.", "OGGETTO DEL CONTRATTO E", "DISPOSIZIONI GENERALI", "Testo.")
    assert risultato[0] == (
        "1. OGGETTO DEL CONTRATTO E DISPOSIZIONI GENERALI",
        TipoRiga.TITOLO,
    )
    assert len(risultato) == 2


def test_paragrafo_maiuscolo_non_e_serie_di_titoli() -> None:
    risultato = tipi_di("IL CONTRAENTE DEVE LEGGERE", "CON ATTENZIONE LE PRESENTI")
    assert all(tipo is TipoRiga.TESTO for _, tipo in risultato)


def test_paragrafo_dopo_casella_non_assorbito() -> None:
    blocchi = blocchi_di("[ ] No", frase(50))
    assert [b.tipo for b in blocchi] == [TipoBlocco.CASELLE, TipoBlocco.PARAGRAFO]


def test_paragrafo_dopo_voce_non_assorbito() -> None:
    blocchi = blocchi_di("b) seconda voce", frase(50))
    assert [b.tipo for b in blocchi] == [TipoBlocco.ELENCO, TipoBlocco.PARAGRAFO]


def test_paragrafo_dopo_valore_non_assorbito() -> None:
    blocchi = blocchi_di("CONTRAENTE", ": Soggetto Fittizio", frase(50))
    assert [b.tipo for b in blocchi] == [TipoBlocco.COPPIA, TipoBlocco.PARAGRAFO]


def test_voce_rientrata_continua() -> None:
    blocchi = blocchi_di(Riga("- Prima voce", 0.20), Riga("Continua rientrata", 0.22, 0.15))
    assert len(blocchi) == 1


def test_tabella_con_cella_vuota() -> None:
    blocchi = blocchi_di(
        ["Voce", "Qta", "Importo"], ["Canone", "12", "100"], ["Spese", "50"],
        ["Bollo", "1", "2"], ["Tassa", "3", "4"],
    )
    assert len(blocchi) == 1
    assert "Spese | 50" in renderizza(blocchi)


def test_celle_in_ordine_ocr_diverso() -> None:
    blocchi = blocchi_di(
        Riga("A", 0.20, 0.10), Riga("B", 0.20, 0.40),
        Riga("D", 0.23, 0.40), Riga("C", 0.23, 0.10),
        Riga("E", 0.26, 0.10), Riga("F", 0.26, 0.40),
    )
    assert renderizza(blocchi) == "A | B\nC | D\nE | F"


def test_elenco_precedente_non_blocca_titolo() -> None:
    risultato = tipi_di(
        "1. Oggetto", "Testo.", "1. prima voce;", "Altro testo.", "2. Durata", "Testo finale."
    )
    assert ("2. Durata", TipoRiga.TITOLO) in risultato


def test_numero_solo_non_si_unisce_a_casella() -> None:
    risultato = tipi_di("1.", "[X] Si", "[ ] No")
    assert risultato[1] == ("[X] Si", TipoRiga.CASELLA)
    assert risultato[2] == ("[ ] No", TipoRiga.CASELLA)


def test_voce_con_numero_a_fine_pagina() -> None:
    doc = documento(
        pagina("Il contraente dichiara:", "1."),
        pagina("di aver letto il testo;", "2. di accettare."),
    )
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == (
        "Il contraente dichiara:\n1. [pag. 2] di aver letto il testo;\n2. di accettare."
    )


def test_pagina_del_titolo_nei_metadati() -> None:
    doc = documento(pagina("2. DURATA"), pagina(frase(5)))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].pagine == (1, 2)
    assert chunk[0].pageIds == ("DOC1_P1", "DOC1_P2")


def test_frase_singola_non_segnala_divisione() -> None:
    _, avvisi = crea_chunk(documento(pagina("1. OGGETTO", frase(60))), "CASO", CFG_PICCOLA)
    assert CodiceAvviso.PARAGRAFO_DIVISO_PER_FRASI not in [a.codice for a in avvisi]


def test_intestazione_senza_coordinate_rimossa() -> None:
    doc = senza_coordinate(
        documento(
            pagina("BANCA FITTIZIA", "Testo uno.", "Fine uno."),
            pagina("BANCA FITTIZIA", "Testo due.", "Fine due."),
        )
    )
    assert "BANCA FITTIZIA" not in testi_puliti(doc)
