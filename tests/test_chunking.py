"""Test del chunking su documenti sintetici: un gruppo per ogni caso della specifica."""

from dataclasses import replace

import pytest

from core.chunking import ContatoreStimato, crea_chunk
from core.chunking.dimensioni import (
    dividi_blocchi,
    dividi_per_frasi,
    percorso_di,
    renderizza,
    testo_indicizzato,
    unisci_corte,
)
from core.chunking.indice_doc import rimuovi_blocchi_indice
from core.chunking.layout import layout_di
from core.chunking.paragrafi import calcola_norma, chiude_frase, costruisci_blocchi
from core.chunking.pulizia import rimuovi_intestazioni
from core.chunking.righe import classifica_righe, e_maiuscola, sembra_titolo, trova_tabelle
from core.chunking.tipi import Blocco, Frammento, RigaClassificata, Sezione, TipoBlocco, TipoRiga
from core.chunking.titoli import costruisci_sezioni
from core.config import ConfigChunking
from core.schemi import CodiceAvviso, Layout, RigaNormalizzata
from tests.fixtures.documenti import SALTO, Riga, documento, frase, pagina

CFG = ConfigChunking()
CFG_PICCOLA = ConfigChunking(max_token=30, min_token=8, fattore_token=1.0)
CONTATORE = ContatoreStimato(1.0)
RISERVATO = "TESTORISERVATOFINTO"


def righe_di(*voci: object) -> list[RigaNormalizzata]:
    """Righe normalizzate di una pagina sintetica."""
    return list(documento(pagina(*voci)).pagine[0].righe)


def testi(righe: list[RigaNormalizzata]) -> list[str]:
    """Testi delle righe."""
    return [riga.testo for riga in righe]


def tipi_di(*voci: object) -> list[tuple[str, TipoRiga]]:
    """Testo e tipo delle righe classificate."""
    return [(c.riga.testo, c.tipo) for c in classifica_righe(righe_di(*voci), CFG)]


def blocchi_di_voci(*voci: object) -> list[Blocco]:
    """Blocchi costruiti da una pagina sintetica."""
    righe = righe_di(*voci)
    return costruisci_blocchi(classifica_righe(righe, CFG), calcola_norma(righe), CFG)


def blocco(testo: str, tipo: TipoBlocco = TipoBlocco.PARAGRAFO, pagina_n: int = 1) -> Blocco:
    """Blocco con un solo frammento."""
    return Blocco(tipo, (Frammento(testo, pagina_n),))


def sezione(titolo: str, testo: str) -> Sezione:
    """Sezione semplice con un paragrafo."""
    return Sezione(titolo, (titolo,), 2, (blocco(testo),), blocco(titolo))


# ---------------------------------------------------------------- contatore


def test_contatore_stimato() -> None:
    assert ContatoreStimato(1.3).conta("uno due tre") == 4
    assert ContatoreStimato(1.0).conta("") == 0


# ---------------------------------------------------------------- intestazioni e piè di pagina


@pytest.mark.parametrize("testo", ["Pagina 2 di 9", "pagina 12 di 40", "Pag. 3/8"])
def test_pagina_n_di_m_rimossa_ovunque(testo: str) -> None:
    doc = documento(pagina("Testo inventato.", testo))
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["Testo inventato."]


def test_intestazione_ripetuta_rimossa() -> None:
    doc = documento(
        pagina(Riga("BANCA FITTIZIA", 0.03), "Primo testo."),
        pagina(Riga("BANCA FITTIZIA", 0.03), "Secondo testo."),
    )
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["Primo testo.", "Secondo testo."]


def test_ripetizione_con_cifre_normalizzate() -> None:
    doc = documento(
        pagina("Primo.", Riga("Modulo 1 versione 2024", 0.95)),
        pagina("Secondo.", Riga("Modulo 2 versione 2024", 0.95)),
        pagina("Terzo.", Riga("Modulo 3 versione 2024", 0.95)),
    )
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["Primo.", "Secondo.", "Terzo."]


def test_ripetizione_nel_corpo_conservata() -> None:
    doc = documento(pagina("Frase uguale."), pagina("Frase uguale."))
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["Frase uguale.", "Frase uguale."]


def test_riga_in_alto_non_ripetuta_conservata() -> None:
    doc = documento(pagina(Riga("TITOLO UNICO", 0.03), "Testo."), pagina("Altro testo."))
    assert "TITOLO UNICO" in testi(rimuovi_intestazioni(doc.pagine, CFG))


def test_pagina_unica_non_perde_la_riga_in_alto() -> None:
    doc = documento(pagina(Riga("DICHIARAZIONE", 0.03), "Testo."))
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["DICHIARAZIONE", "Testo."]


def test_numero_isolato_a_fine_pagina_rimosso() -> None:
    doc = documento(pagina("Testo.", Riga("1", 0.96)))
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["Testo."]


def test_numerazione_con_scarto_rimossa() -> None:
    doc = documento(
        pagina("Primo.", Riga("7", 0.96)),
        pagina("Secondo.", Riga("8", 0.96)),
    )
    assert testi(rimuovi_intestazioni(doc.pagine, CFG)) == ["Primo.", "Secondo."]


def test_numero_isolato_nel_corpo_conservato() -> None:
    doc = documento(pagina("Quantità", "7", "Testo finale."))
    assert "7" in testi(rimuovi_intestazioni(doc.pagine, CFG))


def test_numero_finale_fuori_fascia_conservato() -> None:
    doc = documento(pagina("Quantità", "7"))
    assert "7" in testi(rimuovi_intestazioni(doc.pagine, CFG))


# ---------------------------------------------------------------- indice


VOCI_INDICE = (
    "1. OGGETTO..........3",
    "2. DURATA E RECESSO..........5",
    "19. FORO COMPETENTE..........23",
)


def test_blocco_indice_rimosso_con_titolo() -> None:
    righe = righe_di("INDICE", *VOCI_INDICE, "Testo vero.")
    assert testi(rimuovi_blocchi_indice(righe, CFG, 30)) == ["Testo vero."]


def test_indice_con_riga_spezzata() -> None:
    righe = righe_di(VOCI_INDICE[0], "CONTINUAZIONE", VOCI_INDICE[1], VOCI_INDICE[2], "Fine.")
    assert testi(rimuovi_blocchi_indice(righe, CFG, 30)) == ["Fine."]


def test_indice_con_puntini_spaziati_e_ellissi() -> None:
    righe = righe_di("1. A . . . . 3", "2. B…… 5", "3. C..... 7", "Fine.")
    assert testi(rimuovi_blocchi_indice(righe, CFG, 30)) == ["Fine."]


def test_riga_isolata_con_puntini_conservata() -> None:
    righe = righe_di("Importo dovuto..........23", "Testo.")
    assert len(rimuovi_blocchi_indice(righe, CFG, 30)) == 2


def test_indice_su_pagina_intera_non_genera_chunk() -> None:
    doc = documento(pagina("INDICE", *VOCI_INDICE))
    chunk, avvisi = crea_chunk(doc, "CASO")
    assert chunk == []
    assert [a.codice for a in avvisi] == [CodiceAvviso.DOCUMENTO_SENZA_CHUNK]


# ---------------------------------------------------------------- paragrafi


def test_righe_visive_unite_in_un_paragrafo() -> None:
    blocchi = blocchi_di_voci("Il presente testo", "continua su più", "righe visive.")
    assert renderizza(blocchi) == "Il presente testo continua su più righe visive."


def test_riga_di_una_sola_parola_unita() -> None:
    blocchi = blocchi_di_voci("Il testo", "stretto", "continua qui.")
    assert renderizza(blocchi) == "Il testo stretto continua qui."


def test_spazio_verticale_separa() -> None:
    assert len(blocchi_di_voci("Primo testo", "senza punto", SALTO, "secondo testo")) == 2


def test_punteggiatura_e_maiuscola_separano() -> None:
    assert len(blocchi_di_voci("Prima frase.", "Seconda frase.")) == 2


def test_punteggiatura_e_numero_separano() -> None:
    assert len(blocchi_di_voci("Prima frase;", "3 giorni di preavviso.")) == 2


def test_punto_e_minuscola_non_separano() -> None:
    assert len(blocchi_di_voci("Testo con punto.", "minuscola dopo.")) == 1


@pytest.mark.parametrize("abbreviazione", ["art.", "Sig.", "S.p.A.", "n."])
def test_abbreviazione_non_chiude(abbreviazione: str) -> None:
    assert len(blocchi_di_voci(f"Come previsto da {abbreviazione}", "Quinto comma.")) == 1


def test_chiude_frase() -> None:
    assert chiude_frase("Fine.", CFG)
    assert chiude_frase("Domanda?", CFG)
    assert not chiude_frase("senza", CFG)
    assert not chiude_frase("vedi art.", CFG)


def test_parola_sillabata_ricomposta() -> None:
    assert renderizza(blocchi_di_voci("Il contrat-", "to resta valido.")) == (
        "Il contratto resta valido."
    )


def test_trattino_prima_di_maiuscola_non_ricomposto() -> None:
    testo = renderizza(blocchi_di_voci("Zona nord-", "Est del paese."))
    assert "nord- Est" in testo


def test_norma_verticale() -> None:
    righe = righe_di("uno", "due", "tre")
    assert calcola_norma(righe) == pytest.approx(0.005)
    assert calcola_norma([]) == 0.0


def test_paragrafo_attraversa_la_pagina() -> None:
    doc = documento(pagina("Il testo prosegue"), pagina("sulla pagina dopo."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert len(chunk) == 1
    assert chunk[0].testo == "Il testo prosegue [pag. 2] sulla pagina dopo."
    assert chunk[0].pagine == (1, 2)


def test_sillabazione_tra_pagine() -> None:
    doc = documento(pagina("Il contrat-"), pagina("to resta valido."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert "contratto" in chunk[0].testo
    assert chunk[0].pagine == (1, 2)
    assert chunk[0].pageIds == ("DOC1_P1", "DOC1_P2")


# ---------------------------------------------------------------- titoli


def test_titolo_su_due_righe() -> None:
    assert tipi_di("1.", "OGGETTO DEL CONTRATTO", "Il testo inventato.") == [
        ("1. OGGETTO DEL CONTRATTO", TipoRiga.TITOLO),
        ("Il testo inventato.", TipoRiga.TESTO),
    ]


def test_sottosezione_su_due_righe() -> None:
    classificate = classifica_righe(righe_di("4.2", "Termini di preavviso", "Testo."), CFG)
    assert classificate[0].riga.testo == "4.2 Termini di preavviso"
    assert classificate[0].livello == 3


def test_titolo_numerato_su_una_riga() -> None:
    assert tipi_di("10. LOCALI")[0] == ("10. LOCALI", TipoRiga.TITOLO)


@pytest.mark.parametrize("testo", ["2. Durata e recesso", "2. durata e recesso"])
def test_titolo_minuscolo(testo: str) -> None:
    assert tipi_di(testo, "Il testo inventato.")[0][1] is TipoRiga.TITOLO


def test_sottosezione_titolo() -> None:
    classificate = classifica_righe(righe_di("4.2 Termini di preavviso"), CFG)
    assert classificate[0].tipo is TipoRiga.TITOLO
    assert classificate[0].livello == 3


def test_clausola_numerata_separa_numero_e_testo() -> None:
    assert tipi_di("4.2 Il preavviso è di trenta giorni.") == [
        ("4.2", TipoRiga.TITOLO),
        ("Il preavviso è di trenta giorni.", TipoRiga.TESTO),
    ]


@pytest.mark.parametrize(
    "testo", ["Articolo 4 – Durata e recesso", "Art. 4 - Durata", "ARTICOLO 4: DURATA"]
)
def test_articolo(testo: str) -> None:
    assert tipi_di(testo, "Il testo inventato.")[0] == (testo, TipoRiga.TITOLO)


def test_articolo_con_titolo_sotto() -> None:
    assert tipi_di("Articolo 4", "Durata e recesso", "Testo.")[0] == (
        "Articolo 4 – Durata e recesso",
        TipoRiga.TITOLO,
    )


def test_citazione_di_articolo_non_e_titolo() -> None:
    assert tipi_di("Art. 5 del presente contratto si applica.")[0][1] is TipoRiga.TESTO


def test_importo_a_inizio_riga_non_e_titolo() -> None:
    assert tipi_di("1.500 euro dovuti al fornitore")[0][1] is TipoRiga.TESTO


def test_elenco_numerato_non_e_titolo() -> None:
    risultato = tipi_di("1. primo punto", "2. secondo punto", "3. terzo punto")
    assert [tipo for _, tipo in risultato] == [TipoRiga.ELENCO] * 3


def test_voce_con_punteggiatura_non_e_titolo() -> None:
    assert tipi_di("1. il contraente dichiara quanto segue;")[0][1] is TipoRiga.ELENCO


def test_numero_che_non_cresce_non_e_titolo() -> None:
    risultato = tipi_di("5. DURATA", "Testo inventato.", "3. Altro punto")
    assert risultato[2][1] is TipoRiga.ELENCO


def test_titolo_maiuscolo_senza_numero() -> None:
    assert tipi_di("CONDIZIONI GENERALI", "Testo.")[0][1] is TipoRiga.TITOLO


def test_parola_maiuscola_dopo_titoli_numerati_non_e_titolo() -> None:
    risultato = tipi_di("1. OGGETTO", "Testo inventato.", "IMPORTANTE")
    assert risultato[2][1] is TipoRiga.TESTO


def test_sembra_titolo_e_maiuscola() -> None:
    assert sembra_titolo("Durata del contratto", CFG)
    assert not sembra_titolo("Frase conclusa.", CFG)
    assert not sembra_titolo("123", CFG)
    assert not sembra_titolo("x" * 101, CFG)
    assert e_maiuscola("DURATA E RECESSO", 3)
    assert not e_maiuscola("Durata", 3)
    assert not e_maiuscola("A1", 3)
    assert e_maiuscola("CF", 2)


def test_percorso_gerarchico() -> None:
    righe = righe_di(
        "CONDIZIONI GENERALI",
        "4. DURATA E RECESSO",
        "4.1 Durata",
        "Testo della durata.",
        "4.2 Preavviso",
        "Testo del preavviso.",
        "5. CORRISPETTIVO",
        "Testo del corrispettivo.",
    )
    sezioni = costruisci_sezioni(classifica_righe(righe, CFG), calcola_norma(righe), CFG)
    assert [s.percorso for s in sezioni] == [
        ("CONDIZIONI GENERALI", "4. DURATA E RECESSO", "4.1 Durata"),
        ("CONDIZIONI GENERALI", "4. DURATA E RECESSO", "4.2 Preavviso"),
        ("CONDIZIONI GENERALI", "5. CORRISPETTIVO"),
    ]


def test_titolo_finale_senza_testo_conservato() -> None:
    righe = righe_di("1. OGGETTO", "Testo.", "2. ALLEGATI")
    sezioni = costruisci_sezioni(classifica_righe(righe, CFG), calcola_norma(righe), CFG)
    assert sezioni[-1].titolo == "2. ALLEGATI"
    assert sezioni[-1].solo_titolo is True
    assert renderizza(sezioni[-1].blocchi) == "2. ALLEGATI"


def test_percorso_con_radice() -> None:
    assert percorso_di("Contratto", sezione("4. DURATA", "x")) == "Contratto › 4. DURATA"
    assert percorso_di("", replace(sezione("A", "x"), percorso=())) == ""


# ---------------------------------------------------------------- etichetta e valore


def test_riga_maiuscola_con_due_punti_e_etichetta() -> None:
    assert tipi_di("CONTRAENTE", ": Soggetto Fittizio") == [
        ("CONTRAENTE", TipoRiga.ETICHETTA),
        (": Soggetto Fittizio", TipoRiga.VALORE),
    ]


def test_etichetta_e_valore_mai_separati() -> None:
    blocchi = blocchi_di_voci("CONTRAENTE", ": Soggetto Fittizio", "DECORRENZA", ": 01/01/2030")
    assert [b.tipo for b in blocchi] == [TipoBlocco.COPPIA, TipoBlocco.COPPIA]
    assert renderizza([blocchi[0]]) == "CONTRAENTE\n: Soggetto Fittizio"


def test_coppia_a_cavallo_di_pagina() -> None:
    doc = documento(pagina("CONTRAENTE"), pagina(": Soggetto Fittizio"))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == "CONTRAENTE\n[pag. 2] : Soggetto Fittizio"


def test_valore_su_piu_righe() -> None:
    blocchi = blocchi_di_voci("INDIRIZZO", ": Via Inventata 1", "Città Immaginaria")
    assert len(blocchi) == 1
    assert "Città Immaginaria" in renderizza(blocchi)


def test_etichetta_non_diventa_titolo_numerato() -> None:
    risultato = tipi_di("1.", "CONTRAENTE", ": Soggetto Fittizio")
    assert risultato[1] == ("CONTRAENTE", TipoRiga.ETICHETTA)


# ---------------------------------------------------------------- blocchi da tenere insieme


def test_frase_introduttiva_con_elenco() -> None:
    blocchi = blocchi_di_voci("Il contraente dichiara:", "a) prima voce;", "b) seconda voce.")
    assert len(blocchi) == 1
    assert blocchi[0].tipo is TipoBlocco.ELENCO
    assert renderizza(blocchi) == "Il contraente dichiara:\na) prima voce;\nb) seconda voce."


@pytest.mark.parametrize("voce", ["- voce", "• voce", "(a) voce", "1) voce"])
def test_forme_di_elenco(voce: str) -> None:
    assert tipi_di(voce)[0][1] is TipoRiga.ELENCO


def test_voce_di_elenco_su_piu_righe() -> None:
    blocchi = blocchi_di_voci("- prima voce che", "continua qui", "- seconda voce")
    assert renderizza(blocchi) == "- prima voce che continua qui\n- seconda voce"


def test_domanda_con_caselle() -> None:
    blocchi = blocchi_di_voci("Il locale è assicurato?", "[X] Sì", "[ ] No")
    assert len(blocchi) == 1
    assert blocchi[0].tipo is TipoBlocco.CASELLE
    assert renderizza(blocchi) == "Il locale è assicurato?\n[X] Sì\n[ ] No"


def test_tabella_tenuta_insieme() -> None:
    blocchi = blocchi_di_voci(
        "Testo prima.", ["Voce", "Quantità", "Importo"], ["Canone", "12", "100,00"],
        ["Spese", "1", "50,00"], "Testo dopo.",
    )
    assert [b.tipo for b in blocchi] == [
        TipoBlocco.PARAGRAFO, TipoBlocco.TABELLA, TipoBlocco.PARAGRAFO,
    ]
    assert renderizza([blocchi[1]]) == (
        "Voce | Quantità | Importo\nCanone | 12 | 100,00\nSpese | 1 | 50,00"
    )


def test_trova_tabelle() -> None:
    righe = righe_di("Testo.", ["A", "B"], ["C", "D"])
    assert trova_tabelle(righe, CFG) == {1: 0, 2: 0, 3: 0, 4: 0}


def test_due_colonne_di_testo_non_sono_tabella() -> None:
    sinistra = "testo inventato della colonna di sinistra che resta lunga"
    destra = "testo inventato della colonna di destra che resta lunga"
    righe = righe_di([sinistra, destra], [sinistra, destra], [sinistra, destra])
    assert trova_tabelle(righe, CFG) == {}


def test_righe_con_colonne_diverse_non_sono_tabella() -> None:
    righe = righe_di(
        Riga("A", 0.20, 0.10), Riga("B", 0.20, 0.40),
        Riga("C", 0.23, 0.25), Riga("D", 0.23, 0.70),
    )
    assert trova_tabelle(righe, CFG) == {}


def test_riga_affiancata_singola_non_e_tabella() -> None:
    assert trova_tabelle(righe_di(["A", "B"], "Testo."), CFG) == {}


# ---------------------------------------------------------------- layout


def test_layout_modulo_e_clausole() -> None:
    coppia = blocco("X", TipoBlocco.COPPIA)
    testo = blocco("Y")
    assert layout_di([coppia, coppia, testo], CFG) is Layout.MODULO
    assert layout_di([coppia, testo, testo], CFG) is Layout.CLAUSOLE
    assert layout_di([], CFG) is Layout.CLAUSOLE


def test_modulo_breve_e_chunk_unico() -> None:
    doc = documento(pagina("CONTRAENTE", ": Soggetto Fittizio", "DURATA", ": Dodici mesi"))
    chunk, avvisi = crea_chunk(doc, "CASO")
    assert len(chunk) == 1
    assert chunk[0].layout is Layout.MODULO
    assert avvisi == []


def test_modulo_lungo_diviso_in_gruppi_di_coppie() -> None:
    voci: list[str] = []
    for i in range(12):
        voci += [f"CAMPO NUMERO {'A' * (i + 3)}", f": valore inventato {i}"]
    chunk, _ = crea_chunk(documento(pagina(*voci)), "CASO", CFG_PICCOLA)
    assert len(chunk) > 1
    assert all(c.layout is Layout.MODULO for c in chunk)
    for c in chunk:
        righe_chunk = c.testo.split("\n")
        assert all(
            riga.startswith(":") == (i % 2 == 1) for i, riga in enumerate(righe_chunk)
        )


def test_testo_a_clausole_diviso_per_sottosezione() -> None:
    doc = documento(pagina("1. OGGETTO", frase(20), "2. DURATA", frase(20, "durata")))
    chunk, _ = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert [c.sezione for c in chunk] == ["1. OGGETTO", "2. DURATA"]
    assert all(c.layout is Layout.CLAUSOLE for c in chunk)


# ---------------------------------------------------------------- dimensioni


def test_documento_sotto_il_massimo_e_chunk_unico() -> None:
    doc = documento(pagina("1. OGGETTO", frase(5), "2. DURATA", frase(5, "durata")))
    chunk, _ = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert len(chunk) == 1
    assert chunk[0].parte is None
    assert "2. DURATA" in chunk[0].testo
    assert chunk[0].sezione == "1. OGGETTO"


def test_documento_di_una_pagina() -> None:
    doc = documento(pagina("Dichiaro quanto segue."), tipo="dichiarazione")
    chunk, _ = crea_chunk(doc, "CASO")
    assert len(chunk) == 1
    assert chunk[0].pagine == (1, 1)
    assert chunk[0].percorso == "dichiarazione"


def test_divisione_su_confini_con_overlap() -> None:
    blocchi = [blocco(frase(12, f"p{i}x")) for i in range(4)]
    parti, codici = dividi_blocchi(blocchi, "percorso", CONTATORE, CFG_PICCOLA)
    assert codici == []
    assert len(parti) == 3
    assert parti[1][0] is parti[0][-1]
    assert parti[2][0] is parti[1][-1]


def test_nessun_overlap_senza_divisione() -> None:
    blocchi = [blocco(frase(5)), blocco(frase(5))]
    parti, _ = dividi_blocchi(blocchi, "percorso", CONTATORE, CFG_PICCOLA)
    assert len(parti) == 1
    assert len(parti[0]) == 2


def test_overlap_saltato_se_supera_il_massimo() -> None:
    blocchi = [blocco(frase(20, "a")), blocco(frase(20, "b"))]
    parti, _ = dividi_blocchi(blocchi, "p", CONTATORE, CFG_PICCOLA)
    assert [len(parte) for parte in parti] == [1, 1]


def test_parte_numerata_nei_chunk() -> None:
    paragrafi = [frase(12, f"p{i}x") for i in range(4)]
    chunk, _ = crea_chunk(documento(pagina("1. OGGETTO", *paragrafi)), "CASO", CFG_PICCOLA)
    assert [c.parte for c in chunk] == ["1/3", "2/3", "3/3"]


def test_sezione_corta_unita_alla_successiva() -> None:
    gruppi = unisci_corte(
        [sezione("A", frase(2)), sezione("B", frase(15)), sezione("C", frase(25))],
        "r", CONTATORE, CFG_PICCOLA,
    )
    assert [[s.titolo for s in gruppo] for gruppo in gruppi] == [["A", "B"], ["C"]]


def test_ultima_sezione_corta_unita_alla_precedente() -> None:
    gruppi = unisci_corte(
        [sezione("A", frase(15)), sezione("B", frase(2))], "r", CONTATORE, CFG_PICCOLA
    )
    assert [[s.titolo for s in gruppo] for gruppo in gruppi] == [["A", "B"]]


def test_corta_con_successiva_troppo_lunga_va_alla_precedente() -> None:
    gruppi = unisci_corte(
        [sezione("A", frase(15)), sezione("B", frase(2)), sezione("C", frase(28))],
        "r", CONTATORE, CFG_PICCOLA,
    )
    assert [[s.titolo for s in gruppo] for gruppo in gruppi] == [["A", "B"], ["C"]]


def test_corta_senza_vicini_compatibili_resta_corta() -> None:
    gruppi = unisci_corte(
        [sezione("A", frase(28)), sezione("B", frase(2)), sezione("C", frase(28))],
        "r", CONTATORE, CFG_PICCOLA,
    )
    assert [[s.titolo for s in gruppo] for gruppo in gruppi] == [["A"], ["B"], ["C"]]


def test_titolo_della_sezione_unita_resta_nel_testo() -> None:
    doc = documento(
        pagina("1. BREVE", "Poche parole.", "2. LUNGA", frase(15), "3. ALTRA", frase(25, "z"))
    )
    chunk, _ = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert chunk[0].sezione == "1. BREVE"
    assert "2. LUNGA" in chunk[0].testo


def test_paragrafo_oltre_il_massimo_diviso_per_frasi() -> None:
    frasi = [frase(12, f"f{i}x") for i in range(5)]
    doc = documento(pagina("1. OGGETTO", " ".join(frasi)))
    chunk, avvisi = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert CodiceAvviso.PARAGRAFO_DIVISO_PER_FRASI in [a.codice for a in avvisi]
    assert len(chunk) > 1
    assert all(CONTATORE.conta(c.testo_indicizzato) <= CFG_PICCOLA.max_token for c in chunk)
    assert all(c.testo.endswith(".") for c in chunk)


def test_dividi_per_frasi_conserva_le_pagine() -> None:
    originale = Blocco(
        TipoBlocco.PARAGRAFO,
        (Frammento("Prima frase. Seconda", 1), Frammento("frase finita. Terza.", 2)),
    )
    frasi = dividi_per_frasi(originale, CFG)
    assert len(frasi) == 3
    assert frasi[1].pagine == {1, 2}
    assert frasi[0].continua is False
    assert frasi[1].continua is True
    assert renderizza(frasi) == "Prima frase. Seconda [pag. 2] frase finita. Terza."


def test_abbreviazione_non_divide_la_frase() -> None:
    originale = blocco("Come da art. 5 del contratto. Fine.")
    assert len(dividi_per_frasi(originale, CFG)) == 2


def test_frase_oltre_il_massimo_resta_intera_con_avviso() -> None:
    doc = documento(pagina("1. OGGETTO", frase(60)))
    chunk, avvisi = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert len(chunk) == 1
    assert [a.codice for a in avvisi] == [CodiceAvviso.BLOCCO_OLTRE_MASSIMO]


def test_elenco_oltre_il_massimo_resta_intero_con_avviso() -> None:
    voci = [f"- voce {i} inventata con parole" for i in range(10)]
    doc = documento(pagina("1. OGGETTO", "Il contraente dichiara:", *voci))
    chunk, avvisi = crea_chunk(doc, "CASO", CFG_PICCOLA)
    assert len(chunk) == 1
    assert chunk[0].testo.count("- voce") == 10
    assert [a.codice for a in avvisi] == [CodiceAvviso.BLOCCO_OLTRE_MASSIMO]


def test_tabella_oltre_il_massimo_resta_intera_con_avviso() -> None:
    voci = [[f"Voce{i}", "uno due", "tre quattro"] for i in range(10)]
    chunk, avvisi = crea_chunk(documento(pagina("1. OGGETTO", *voci)), "CASO", CFG_PICCOLA)
    assert len(chunk) == 1
    assert chunk[0].testo.count("|") == 20
    assert [a.codice for a in avvisi] == [CodiceAvviso.BLOCCO_OLTRE_MASSIMO]


# ---------------------------------------------------------------- marcatori e testo indicizzato


def test_marcatore_al_cambio_pagina_tra_paragrafi() -> None:
    doc = documento(pagina("Prima frase."), pagina("Seconda frase."), pagina("Terza frase."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == "Prima frase.\n[pag. 2] Seconda frase.\n[pag. 3] Terza frase."


def test_nessun_marcatore_iniziale() -> None:
    doc = documento(pagina("Prima frase."), pagina("Seconda frase."))
    assert not crea_chunk(doc, "CASO")[0][0].testo.startswith("[pag.")


def test_testo_indicizzato_con_percorso_senza_marcatori() -> None:
    doc = documento(pagina("1. OGGETTO", "Prima frase."), pagina("Seconda frase."))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo_indicizzato == (
        "contratto › 1. OGGETTO\nPrima frase.\nSeconda frase."
    )
    assert "[pag. 2]" in chunk[0].testo


def test_marcatori_in_indice_configurabili() -> None:
    cfg = ConfigChunking(marcatori_in_indice=True)
    assert testo_indicizzato("p", "a\n[pag. 2] b", cfg) == "p\na\n[pag. 2] b"
    assert testo_indicizzato("p", "a\n[pag. 2] b", CFG) == "p\na\nb"


# ---------------------------------------------------------------- metadati


def test_metadati_del_chunk() -> None:
    doc = documento(
        pagina("1. OGGETTO", frase(20)),
        pagina("2. DURATA", frase(20, "durata"), "continua su altra riga"),
        pagina("della stessa clausola."),
        tipo="contratto",
        nome="contratto_sintetico.pdf",
    )
    chunk, _ = crea_chunk(doc, "CASO_X", CFG_PICCOLA)
    secondo = chunk[1]
    assert secondo.caseId == "CASO_X"
    assert secondo.documentId == "DOC1"
    assert secondo.documentName == "contratto_sintetico.pdf"
    assert secondo.documentType == "contratto"
    assert secondo.chunk_id == "DOC1#0001"
    assert secondo.posizione == 1
    assert secondo.sezione == "2. DURATA"
    assert secondo.percorso == "contratto › 2. DURATA"
    assert secondo.pagine[0] == 2
    assert all(page_id.startswith("DOC1_P") for page_id in secondo.pageIds)


def test_radice_con_tipo_vuoto_usa_il_nome() -> None:
    doc = documento(pagina("1. OGGETTO", "Testo."), tipo="", nome="modulo_sintetico.pdf")
    assert crea_chunk(doc, "CASO")[0][0].percorso == "modulo_sintetico.pdf › 1. OGGETTO"


def test_chunk_senza_titolo_ha_sezione_vuota() -> None:
    chunk, _ = crea_chunk(documento(pagina("Testo senza titoli.")), "CASO")
    assert chunk[0].sezione == ""
    assert chunk[0].percorso == "contratto"


def test_documento_senza_pagine() -> None:
    doc = replace(documento(pagina("Testo.")), pagine=())
    chunk, avvisi = crea_chunk(doc, "CASO")
    assert chunk == []
    assert [a.codice for a in avvisi] == [CodiceAvviso.DOCUMENTO_SENZA_CHUNK]


def test_riga_senza_coordinate_gestita() -> None:
    doc = documento(pagina("Primo testo", "continua."))
    pagina_0 = doc.pagine[0]
    senza = tuple(RigaNormalizzata(r.testo, r.pagina) for r in pagina_0.righe)
    doc = replace(doc, pagine=(replace(pagina_0, righe=senza, ha_coordinate=False),))
    chunk, _ = crea_chunk(doc, "CASO")
    assert chunk[0].testo == "Primo testo continua."


# ---------------------------------------------------------------- proprietà generali


def _documento_completo() -> object:
    """Documento che attraversa tutti i casi principali."""
    return documento(
        pagina(Riga("BANCA FITTIZIA", 0.03), "INDICE", "1. OGGETTO.....3", "2. DURATA.....4",
               "3. FINE.....5", Riga("Pagina 1 di 3", 0.95)),
        pagina(Riga("BANCA FITTIZIA", 0.03), "1.", "OGGETTO", frase(40), "Il contraente dichiara:",
               "a) prima voce;", "b) seconda voce.", Riga("Pagina 2 di 3", 0.95)),
        pagina(Riga("BANCA FITTIZIA", 0.03), "2. DURATA", "2.1 Termini", frase(40, "durata"),
               "CONTRAENTE", ": Soggetto Fittizio", ["Voce", "Importo"], ["Canone", "100,00"],
               Riga("Pagina 3 di 3", 0.95)),
    )


def test_documento_completo() -> None:
    chunk, _ = crea_chunk(_documento_completo(), "CASO", CFG_PICCOLA)  # type: ignore[arg-type]
    insieme = "\n".join(c.testo for c in chunk)
    assert "BANCA FITTIZIA" not in insieme
    assert "Pagina" not in insieme
    assert "....." not in insieme
    assert "a) prima voce;\nb) seconda voce." in insieme
    assert "CONTRAENTE\n: Soggetto Fittizio" in insieme
    assert "Voce | Importo\nCanone | 100,00" in insieme
    assert [c.posizione for c in chunk] == list(range(len(chunk)))


def test_determinismo() -> None:
    primo = crea_chunk(_documento_completo(), "CASO", CFG_PICCOLA)  # type: ignore[arg-type]
    secondo = crea_chunk(_documento_completo(), "CASO", CFG_PICCOLA)  # type: ignore[arg-type]
    assert primo == secondo


def test_contatore_iniettabile() -> None:
    class ContaCaratteri:
        def conta(self, testo: str) -> int:
            return len(testo)

    doc = documento(pagina("1. OGGETTO", frase(10), "2. DURATA", frase(10, "durata")))
    cfg = ConfigChunking(max_token=120, min_token=10)
    assert len(crea_chunk(doc, "CASO", cfg, ContaCaratteri())[0]) == 2


def test_repr_e_avvisi_non_espongono_testo() -> None:
    doc = documento(
        pagina(f"1. {RISERVATO}", f"Testo {RISERVATO} " + frase(60)),
        nome=RISERVATO,
    )
    righe = rimuovi_intestazioni(doc.pagine, CFG_PICCOLA)
    classificate = classifica_righe(righe, CFG_PICCOLA)
    sezioni = costruisci_sezioni(classificate, calcola_norma(righe), CFG_PICCOLA)
    chunk, avvisi = crea_chunk(doc, "CASO", CFG_PICCOLA)
    oggetti: list[object] = [*chunk, *avvisi, *sezioni, *classificate, *sezioni[0].blocchi]
    oggetti.append(sezioni[0].blocchi[0].frammenti[0])
    assert isinstance(classificate[0], RigaClassificata)
    assert avvisi
    for oggetto in oggetti:
        assert RISERVATO not in repr(oggetto), type(oggetto).__name__
        assert RISERVATO not in str(oggetto), type(oggetto).__name__
