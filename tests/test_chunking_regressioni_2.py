"""Test di regressione sui problemi trovati dalla seconda revisione del chunking."""

import time

import pytest

from core.chunking import crea_chunk
from core.chunking.dimensioni import renderizza
from core.chunking.indice_doc import rimuovi_blocchi_indice
from core.chunking.paragrafi import calcola_norma, costruisci_blocchi
from core.chunking.pulizia import rimuovi_intestazioni
from core.chunking.righe import classifica_righe, trova_tabelle
from core.chunking.tipi import Blocco, TipoBlocco, TipoRiga
from core.config import ConfigChunking
from core.schemi import DocumentoNormalizzato, RigaNormalizzata
from tests.fixtures.documenti import SALTO, Riga, documento, frase, pagina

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


def test_cancelletto_letterale_non_causa_crash() -> None:
    doc = documento(
        pagina(Riga("Rif 3 7", 0.05), "Uno."),
        pagina(Riga("Rif # 8", 0.05), "Due."),
        pagina(Riga("Rif # 9", 0.05), "Tre."),
    )
    assert "Rif 3 7" in testi_puliti(doc)


def test_caselle_ripetute_conservate() -> None:
    doc = documento(
        pagina("Domanda uno?", Riga("[ ] Si", 0.92), Riga("[X] No", 0.95)),
        pagina("Domanda due?", Riga("[ ] Si", 0.92), Riga("[X] No", 0.95)),
    )
    assert testi_puliti(doc).count("[X] No") == 2


def test_voci_ripetute_conservate() -> None:
    doc = documento(
        pagina("Primo:", Riga("- voce uguale", 0.95)),
        pagina("Secondo:", Riga("- voce uguale", 0.95)),
    )
    assert testi_puliti(doc).count("- voce uguale") == 2


def test_etichetta_su_due_righe_in_fascia_alta() -> None:
    voci = (Riga("CODICE", 0.05), Riga("FISCALE", 0.07), Riga(": AAA", 0.09), "Testo.")
    doc = documento(pagina(*voci), pagina(*voci))
    assert testi_puliti(doc).count("CODICE") == 2


def test_intestazione_prima_di_etichetta_rimossa() -> None:
    voci = (Riga("BANCA FITTIZIA", 0.03), Riga("CONTRAENTE", 0.20), Riga(": Alfa", 0.22))
    doc = documento(pagina(*voci), pagina(*voci))
    assert "BANCA FITTIZIA" not in testi_puliti(doc)


def test_valore_uguale_al_numero_di_pagina_conservato() -> None:
    doc = documento(pagina(Riga("Numero rate", 0.92), Riga("1", 0.935)))
    assert "1" in testi_puliti(doc)


def test_numero_di_pagina_confermato_su_piu_pagine() -> None:
    doc = documento(
        pagina(Riga("Testo uno", 0.92), Riga("1", 0.935)),
        pagina(Riga("Testo due", 0.92), Riga("2", 0.935)),
    )
    assert testi_puliti(doc) == ["Testo uno", "Testo due"]


def test_titolo_prima_di_etichetta_non_si_fonde() -> None:
    assert tipi_di("MODULO DI ADESIONE", "CONTRAENTE", ": Alfa") == [
        ("MODULO DI ADESIONE", TipoRiga.TITOLO),
        ("CONTRAENTE", TipoRiga.ETICHETTA),
        (": Alfa", TipoRiga.VALORE),
    ]


def test_campo_vuoto_non_si_fonde_con_il_successivo() -> None:
    risultato = tipi_di("CONTRAENTE", "CODICE FISCALE", ": Alfa")
    assert ("CODICE FISCALE", TipoRiga.ETICHETTA) in risultato
    assert risultato[0][1] is not TipoRiga.ETICHETTA


def test_citta_resta_nel_valore() -> None:
    blocchi = blocchi_di(
        "INDIRIZZO", ": VIA FITTIZIA 1", "SAN DONATO MILANESE", "COMUNE", ": Roma"
    )
    assert renderizza([blocchi[0]]) == "INDIRIZZO\n: VIA FITTIZIA 1 SAN DONATO MILANESE"
    assert renderizza([blocchi[1]]) == "COMUNE\n: Roma"


def test_etichette_affiancate_accoppiate_per_colonna() -> None:
    blocchi = blocchi_di(["CONTRAENTE", "COMUNE"], [": Alfa", ": Beta"])
    assert [renderizza([b]) for b in blocchi] == ["CONTRAENTE\n: Alfa", "COMUNE\n: Beta"]


def test_elenco_numerato_dopo_introduzione() -> None:
    blocchi = blocchi_di(
        "Il contraente dichiara:", "1. Di aver letto il testo", "che precede;",
        "2. Di accettare le condizioni", "qui riportate.",
    )
    assert len(blocchi) == 1
    assert blocchi[0].tipo is TipoBlocco.ELENCO


def test_elenco_con_numero_su_riga_propria_dopo_introduzione() -> None:
    risultato = tipi_di("Il contraente dichiara:", "1.", "Di aver letto il testo", "2.", "Di accettare")
    assert all(tipo is not TipoRiga.TITOLO for _, tipo in risultato)


def test_articolo_non_assorbe_la_frase() -> None:
    doc = documento(pagina("Articolo 4", "Il contraente deve versare il premio", "entro il mese."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].sezione == "Articolo 4"
    assert chunk[0].testo == "Il contraente deve versare il premio entro il mese."


def test_riga_maiuscola_a_meta_frase() -> None:
    risultato = tipi_di("Il contratto è stipulato con", "BANCA FITTIZIA SPA", "con sede in Roma.")
    assert all(tipo is TipoRiga.TESTO for _, tipo in risultato)


def test_citazione_dopo_voce_non_blocca_i_titoli() -> None:
    risultato = tipi_di(
        "1. OGGETTO", "Testo:", "a) come previsto dall", "art. 12", "del contratto;",
        "2. DURATA", "Testo.", "3. RECESSO",
    )
    assert ("art. 12", TipoRiga.TITOLO) not in risultato
    assert ("2. DURATA", TipoRiga.TITOLO) in risultato
    assert ("3. RECESSO", TipoRiga.TITOLO) in risultato


def test_importo_dopo_titolo_con_stesso_numero() -> None:
    risultato = tipi_di("12. PREZZI", "Il prezzo:", "12.50 euro per ogni rata")
    assert risultato[2][1] is not TipoRiga.TITOLO


def test_importo_su_riga_propria_non_altera_i_titoli() -> None:
    risultato = tipi_di("Importo.", "7.50", "Canone mensile", "1. OGGETTO", "Testo.", "2. DURATA")
    assert ("7.50 Canone mensile", TipoRiga.TITOLO) not in risultato
    assert ("1. OGGETTO", TipoRiga.TITOLO) in risultato
    assert ("2. DURATA", TipoRiga.TITOLO) in risultato


def test_titolo_maiuscolo_con_corpo_minuscolo() -> None:
    doc = documento(pagina("1. OGGETTO", "il presente contratto regola", "la fornitura."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].sezione == "1. OGGETTO"
    assert chunk[0].testo == "il presente contratto regola la fornitura."


def test_titolo_non_assorbe_paragrafo_maiuscolo() -> None:
    risultato = tipi_di("1. OGGETTO", "IL PRESENTE CONTRATTO REGOLA", "LA FORNITURA DEI SERVIZI.")
    assert risultato[0] == ("1. OGGETTO", TipoRiga.TITOLO)


def test_titolo_non_si_estende_tra_pagine() -> None:
    doc = documento(
        pagina("1. OGGETTO"), pagina("AVVERTENZE IMPORTANTI", "Testo inventato.")
    )
    righe = rimuovi_intestazioni(doc.pagine, CFG)
    assert classifica_righe(righe, CFG)[0].riga.testo == "1. OGGETTO"


def test_voce_sospesa_continua_con_maiuscola() -> None:
    blocchi = blocchi_di(
        "Il cliente dichiara:", "a) di aver ricevuto da", "Banca Fittizia la copia;",
        "b) di accettare.",
    )
    assert len(blocchi) == 1


def test_casella_sospesa_continua_con_maiuscola() -> None:
    blocchi = blocchi_di("Conferma?", "[X] Copia ricevuta da", "Banca Fittizia", "[ ] No")
    assert len(blocchi) == 1


def test_domanda_breve_senza_punto_interrogativo() -> None:
    blocchi = blocchi_di("Stato civile", "[ ] Celibe", "[X] Coniugato")
    assert len(blocchi) == 1
    assert blocchi[0].tipo is TipoBlocco.CASELLE
    assert renderizza(blocchi) == "Stato civile\n[ ] Celibe\n[X] Coniugato"


def test_frase_lunga_sopra_le_caselle_non_agganciata() -> None:
    blocchi = blocchi_di(frase(12)[:-1], "[ ] Si", "[ ] No")
    assert [b.tipo for b in blocchi] == [TipoBlocco.PARAGRAFO, TipoBlocco.CASELLE]


def test_frase_conclusa_sopra_le_caselle_non_agganciata() -> None:
    blocchi = blocchi_di("Testo concluso.", "[ ] Si", "[ ] No")
    assert len(blocchi) == 2


def test_riga_breve_staccata_non_agganciata() -> None:
    blocchi = blocchi_di("Stato civile", "testo", SALTO, "[ ] Celibe", "[X] Coniugato")
    assert len(blocchi) == 2


@pytest.mark.parametrize("domanda", ["Sesso", "Cittadinanza italiana", "STATO CIVILE", "Ha figli?"])
def test_coppia_non_assorbe_la_domanda(domanda: str) -> None:
    blocchi = blocchi_di("RESIDENZA", ": Roma", domanda, "[ ] Si", "[ ] No")
    assert [renderizza([b]) for b in blocchi] == [
        "RESIDENZA\n: Roma",
        f"{domanda}\n[ ] Si\n[ ] No",
    ]


def test_valore_sospeso_prosegue_anche_prima_delle_caselle() -> None:
    blocchi = blocchi_di("INDIRIZZO", ": Via Fittizia della", "Stazione", "[ ] Si")
    assert renderizza([blocchi[0]]) == "INDIRIZZO\n: Via Fittizia della Stazione"


def test_domanda_a_fine_pagina_con_caselle_dopo() -> None:
    doc = documento(pagina("Testo.", "Stato civile"), pagina("[ ] Celibe", "[X] Coniugato"))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == "Testo.\nStato civile\n[pag. 2] [ ] Celibe\n[X] Coniugato"


def test_domanda_breve_senza_coordinate() -> None:
    righe = [
        RigaNormalizzata(testo, 1)
        for testo in ("Testo.", "Stato civile", "[ ] Celibe", "[X] Coniugato")
    ]
    blocchi = costruisci_blocchi(classifica_righe(righe, CFG), calcola_norma(righe), CFG)
    assert renderizza([blocchi[-1]]) == "Stato civile\n[ ] Celibe\n[X] Coniugato"


def test_domanda_breve_con_parola_sillabata() -> None:
    blocchi = blocchi_di("Stato ci-", "vile", "[ ] Celibe")
    assert renderizza(blocchi) == "Stato civile\n[ ] Celibe"


def test_tabella_sopra_le_caselle_non_agganciata() -> None:
    blocchi = blocchi_di(["Voce", "Qta"], ["Canone", "1"], "[ ] Si", "[ ] No")
    assert [b.tipo for b in blocchi] == [TipoBlocco.TABELLA, TipoBlocco.CASELLE]


def test_elenco_sopra_le_caselle_non_agganciato() -> None:
    blocchi = blocchi_di("- prima voce.", "[ ] Si", "[ ] No")
    assert [b.tipo for b in blocchi] == [TipoBlocco.ELENCO, TipoBlocco.CASELLE]


def test_domanda_su_due_righe_brevi() -> None:
    blocchi = blocchi_di("Indicare lo stato", "civile attuale", "[ ] Celibe", "[X] Coniugato")
    assert len(blocchi) == 1
    assert renderizza(blocchi) == "Indicare lo stato civile attuale\n[ ] Celibe\n[X] Coniugato"


def test_testo_su_due_righe_oltre_il_limite_non_agganciato() -> None:
    blocchi = blocchi_di("Il cliente ha ricevuto la", "copia del contratto", "[ ] Si")
    assert [b.tipo for b in blocchi] == [TipoBlocco.PARAGRAFO, TipoBlocco.CASELLE]


@pytest.mark.parametrize(
    ("righe", "titolo", "testo"),
    [
        (("1.1 Definizioni", "le parti convengono quanto segue."), "1.1 Definizioni",
         "le parti convengono quanto segue."),
        (("1. Premesse", "le premesse fanno parte del contratto."), "1. Premesse",
         "le premesse fanno parte del contratto."),
        (("Articolo 4", "Durata", "il contratto dura un anno."), "Articolo 4 – Durata",
         "il contratto dura un anno."),
        (("1.", "Oggetto", "il presente contratto regola."), "1. Oggetto",
         "il presente contratto regola."),
    ],
)
def test_titolo_breve_con_testo_minuscolo(righe: tuple[str, ...], titolo: str, testo: str) -> None:
    chunk, _ = crea_chunk(documento(pagina(*righe)), "CASO")
    assert chunk[0].sezione == titolo
    assert chunk[0].testo == testo


@pytest.mark.parametrize(
    "righe",
    [
        ("2. Il contraente", "deve pagare il canone."),
        ("4.1 L'oggetto", "del contratto è la fornitura."),
        ("3. Di aver letto", "il testo."),
    ],
)
def test_inizio_di_frase_non_diventa_titolo_breve(righe: tuple[str, ...]) -> None:
    chunk, _ = crea_chunk(documento(pagina(*righe)), "CASO")
    assert chunk[0].testo == " ".join(righe).split(" ", 1)[1]


def test_voci_minuscole_non_diventano_titoli_brevi() -> None:
    risultato = tipi_di(
        "PAGAMENTO", "Sono ammessi i mezzi seguenti.", "1. bonifico", "bancario;",
        "2. assegno", "circolare;", "AVVERTENZE", "Testo.",
    )
    assert ("1. bonifico", TipoRiga.TITOLO) not in risultato
    assert ("2. assegno", TipoRiga.TITOLO) not in risultato
    assert ("AVVERTENZE", TipoRiga.TITOLO) in risultato


def test_quantita_minuscola_non_diventa_sottosezione() -> None:
    risultato = tipi_di("3. PREZZO", "Testo concluso.", "3.5 milioni", "di euro sono dovuti.")
    assert risultato[2][1] is TipoRiga.TESTO


def test_numero_solo_con_voce_minuscola_non_e_titolo() -> None:
    risultato = tipi_di("1. OGGETTO", "Testo.", "2.", "bonifico", "sul conto.")
    assert all(tipo is not TipoRiga.TITOLO for testo, tipo in risultato if "bonifico" in testo)


@pytest.mark.parametrize(
    ("righe", "sezione", "testo"),
    [
        (("1. OGGETTO", "Testo.", "2. Paga-", "mento entro trenta giorni."), "2.",
         "Pagamento entro trenta giorni."),
        (("Articolo 1", "Corrispet-", "tivo dovuto dal cliente."), "Articolo 1",
         "Corrispettivo dovuto dal cliente."),
    ],
)
def test_parola_sillabata_non_spezzata_dal_titolo(
    righe: tuple[str, ...], sezione: str, testo: str
) -> None:
    classificate = classifica_righe(righe_di(*righe), CFG)
    titoli = [c.riga.testo for c in classificate if c.tipo is TipoRiga.TITOLO]
    assert titoli[-1] == sezione
    chunk, _ = crea_chunk(documento(pagina(*righe)), "CASO")
    assert chunk[0].testo.endswith(testo)


def test_apostrofo_tipografico_inizia_una_frase() -> None:
    risultato = tipi_di("1. OGGETTO", "Testo.", "1.1 L’oggetto", "del contratto è la fornitura.")
    assert ("1.1 L’oggetto", TipoRiga.TITOLO) not in risultato


@pytest.mark.parametrize("inizio", ["Nel caso", "Ai sensi", "Nell'ipotesi", "All'atto"])
def test_preposizione_articolata_inizia_una_frase(inizio: str) -> None:
    risultato = tipi_di("1. OGGETTO", "Testo.", f"2. {inizio}", "di mancato pagamento.")
    assert (f"2. {inizio}", TipoRiga.TITOLO) not in risultato


def test_articolo_non_assorbe_la_sottosezione() -> None:
    righe = righe_di(
        "Articolo 1", "1.1 Oggetto", "il contratto regola la fornitura.", "1.2 Durata", "Testo."
    )
    titoli = [(c.riga.testo, c.livello) for c in classifica_righe(righe, CFG) if c.tipo is TipoRiga.TITOLO]
    assert titoli == [("Articolo 1", 2), ("1.1 Oggetto", 3), ("1.2 Durata", 3)]


def test_articolo_a_inizio_frase_e_citazione() -> None:
    risultato = tipi_di("1. OGGETTO", "Testo concluso.", "Art. 5", "comma 2 si applica.", "2. DURATA", "Testo.")
    assert ("Art. 5", TipoRiga.TITOLO) not in risultato
    assert ("2. DURATA", TipoRiga.TITOLO) in risultato


def test_domanda_su_due_righe_dopo_una_coppia() -> None:
    blocchi = blocchi_di(
        "RESIDENZA", ": Roma", "Indicare lo stato", "civile attuale", "[ ] Celibe", "[X] Coniugato"
    )
    assert [renderizza([b]) for b in blocchi] == [
        "RESIDENZA\n: Roma",
        "Indicare lo stato civile attuale\n[ ] Celibe\n[X] Coniugato",
    ]


def test_elenco_con_numeri_su_riga_propria_resta_unito() -> None:
    blocchi = blocchi_di(
        "Il pagamento avviene tramite:", "1.", "bonifico", "bancario;", "2.", "assegno",
        "circolare.",
    )
    assert len(blocchi) == 1
    assert renderizza(blocchi) == (
        "Il pagamento avviene tramite:\n1. bonifico bancario;\n2. assegno circolare."
    )


def test_numero_solo_con_titolo_sillabato() -> None:
    doc = documento(
        pagina("1. OGGETTO", "Testo concluso.", "2.", "Paga-", "menti del canone entro il mese.",
               "3.", "Durata", "Testo.")
    )
    righe = rimuovi_intestazioni(doc.pagine, CFG)
    titoli = [c.riga.testo for c in classifica_righe(righe, CFG) if c.tipo is TipoRiga.TITOLO]
    assert titoli == ["1. OGGETTO", "2.", "3. Durata"]
    chunk, _ = crea_chunk(doc, "CASO")
    assert "Pagamenti del canone entro il mese." in chunk[0].testo


@pytest.mark.parametrize(
    ("righe", "titolo"),
    [
        (("3. PAGA-", "MENTI E SPESE", "Le spese sono addebitate."), "3. PAGAMENTI E SPESE"),
        (("1.1 PAGA-", "MENTI E SPESE", "Le spese sono addebitate."), "1.1 PAGAMENTI E SPESE"),
        (("2.", "PAGA-", "MENTI", "Le spese sono addebitate."), "2. PAGAMENTI"),
    ],
)
def test_titolo_maiuscolo_sillabato_ricomposto(righe: tuple[str, ...], titolo: str) -> None:
    assert tipi_di(*righe)[0] == (titolo, TipoRiga.TITOLO)


def test_titolo_maiuscolo_sillabato_senza_seguito_va_nel_testo() -> None:
    doc = documento(pagina("3. PAGA-", "menti dovuti entro il mese."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].sezione == "3."
    assert chunk[0].testo == "PAGAmenti dovuti entro il mese."


@pytest.mark.parametrize(
    "righe",
    [
        ("2.", "12.50 euro sono dovuti a titolo di penale."),
        ("Sono dovuti:", "1.", "10.000 euro di franchigia;", "2.", "2.5 milioni di euro di massimale."),
    ],
)
def test_importo_dopo_numero_solo_resta_nella_voce(righe: tuple[str, ...]) -> None:
    blocchi = blocchi_di(*righe)
    assert len(blocchi) == 1
    assert blocchi[0].tipo is TipoBlocco.ELENCO


@pytest.mark.parametrize("apostrofo", ["’", "´", "`", "ʼ"])
def test_apostrofi_ocr_iniziano_una_frase(apostrofo: str) -> None:
    risultato = tipi_di("1. OGGETTO", "Testo.", f"1.1 L{apostrofo}oggetto", "del contratto.")
    assert (f"1.1 L{apostrofo}oggetto", TipoRiga.TITOLO) not in risultato


@pytest.mark.parametrize("titolo", ["1. «Definizioni»", "2. (Oggetto)"])
def test_titolo_breve_tra_virgolette_o_parentesi(titolo: str) -> None:
    assert tipi_di(titolo, "le parti convengono quanto segue.")[0] == (titolo, TipoRiga.TITOLO)


@pytest.mark.parametrize(
    "inizio", ["Qualora il cliente", "Salvo diverso accordo", "E' facoltà", "Entro trenta giorni"]
)
def test_parole_di_inizio_clausola(inizio: str) -> None:
    chunk, _ = crea_chunk(documento(pagina(f"2. {inizio}", "del cliente stesso.")), "CASO")
    assert chunk[0].sezione == "2."
    assert chunk[0].testo == f"{inizio} del cliente stesso."


@pytest.mark.parametrize(
    ("righe", "titolo"),
    [
        (("ARTICOLO 1 – PAGA-", "MENTI", "Testo."), "ARTICOLO 1 – PAGAMENTI"),
        (("ARTICOLO 2", "OBBLI-", "GHI", "Testo."), "ARTICOLO 2 – OBBLIGHI"),
        (("1. CONDIZIONI GENE-", "RALI DEL CONTRAT-", "TO", "Testo."),
         "1. CONDIZIONI GENERALI DEL CONTRATTO"),
    ],
)
def test_titoli_maiuscoli_sillabati_ricomposti(righe: tuple[str, ...], titolo: str) -> None:
    assert tipi_di(*righe)[0] == (titolo, TipoRiga.TITOLO)


def test_articolo_sillabato_senza_seguito_va_nel_testo() -> None:
    doc = documento(pagina("ARTICOLO 1 – PAGA-", "menti dovuti entro il mese."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].sezione == "ARTICOLO 1"
    assert chunk[0].testo == "PAGAmenti dovuti entro il mese."


def test_tabella_con_riga_a_cella_singola() -> None:
    blocchi = blocchi_di(
        ["Voce", "Qta", "Importo"], ["Canone", "1", "100"], "Sconto", ["Spese", "2", "50"]
    )
    assert len(blocchi) == 1
    assert "Sconto" in renderizza(blocchi)


def test_intestazione_senza_prima_cella() -> None:
    righe = righe_di(
        Riga("Qta", 0.20, 0.40), Riga("Importo", 0.20, 0.70),
        Riga("Canone", 0.23, 0.10), Riga("1", 0.23, 0.40), Riga("100", 0.23, 0.70),
        Riga("Spese", 0.26, 0.10), Riga("2", 0.26, 0.40), Riga("50", 0.26, 0.70),
    )
    assert len(trova_tabelle(righe, CFG)) == 8


def test_riga_di_puntini_lunghissima_resta_veloce() -> None:
    righe = righe_di("." * 20_000)
    inizio = time.perf_counter()
    rimuovi_blocchi_indice(righe, CFG, 10)
    assert time.perf_counter() - inizio < 0.5


def test_indice_con_numero_su_riga_propria_e_titolo_composto() -> None:
    righe = righe_di(
        "INDICE GENERALE", "1.", "OGGETTO.....2", "2.", "DURATA.....3", "3.", "FINE.....4",
        "Testo vero.",
    )
    assert [r.testo for r in rimuovi_blocchi_indice(righe, CFG, 10)] == ["Testo vero."]


def test_documento_realistico_senza_parole_perse() -> None:
    corpo = [frase(25, f"s{i}x") for i in range(6)]
    pagine = [
        pagina(Riga("BANCA FITTIZIA", 0.03), "1. OGGETTO", corpo[0], "2. DURATA", "2.1 Termini",
               corpo[1], Riga("Pagina 1 di 2", 0.95)),
        pagina(Riga("BANCA FITTIZIA", 0.03), "2.2 Recesso", corpo[2], "3. DATI", "CONTRAENTE",
               ": Soggetto Fittizio", "Il cliente dichiara:", "a) prima voce;", "b) seconda voce.",
               corpo[3], Riga("Pagina 2 di 2", 0.95)),
    ]
    chunk, _ = crea_chunk(documento(*pagine), "CASO", CFG_PICCOLA)
    insieme = " ".join(c.testo for c in chunk)
    for testo in corpo[:4]:
        assert all(parola in insieme for parola in testo.split())
    assert "BANCA FITTIZIA" not in insieme
