"""Test della tokenizzazione BM25 e dei token di tipo, solo con dati inventati."""

from pathlib import Path

import pytest

from core.config import ConfigTokenizzazione
from core.tokenizzazione import (
    CF,
    DATA,
    EMAIL,
    IBAN,
    IMPORTO,
    PERCENTUALE,
    PIVA,
    TELEFONO,
    carica_stopword,
    testo_query_denso,
    token_di_tipo,
    tokenizza,
    tokenizza_query,
)

CFG = ConfigTokenizzazione()


def iban_italiano_fittizio(bban: str = "Z1234567890000000999999") -> str:
    """IBAN italiano inventato con codice di controllo corretto."""
    numerico = "".join(str(int(carattere, 36)) for carattere in bban + "IT00")
    controllo = 98 - int(numerico) % 97
    return f"IT{controllo:02d}{bban}"


# ---------------------------------------------------------------- parole


def test_minuscole_stopword_e_radici() -> None:
    assert tokenizza("Il CONTRATTO dei contratti") == ["contratt", "contratt"]


def test_elisione_con_apostrofo() -> None:
    assert tokenizza("dell'importo") == tokenizza("importo")
    assert tokenizza("dell’importo") == tokenizza("importo")


def test_non_resta_un_token() -> None:
    assert "non" in tokenizza("non rinnovabile")


def test_parole_accentate() -> None:
    assert tokenizza("città") == tokenizza("CITTÀ")


def test_numeri_restano_token() -> None:
    assert "30" in tokenizza("entro 30 giorni")


def test_niente_token_vuoti_e_niente_trattini_bassi() -> None:
    token = tokenizza("  — ; ... a_b ")
    assert "" not in token
    assert all("_" not in voce for voce in token)


def test_stopword_da_file() -> None:
    stopword = carica_stopword(CFG.percorso_stopword)
    assert {"il", "della", "dell", "e"} <= stopword
    assert "non" not in stopword
    assert not any(voce.startswith("#") for voce in stopword)


def test_stopword_configurabili(tmp_path: Path) -> None:
    file = tmp_path / "stop.txt"
    file.write_text("# commento\ncontratto\n", encoding="utf-8")
    cfg = ConfigTokenizzazione(percorso_stopword=file)
    assert tokenizza("il contratto", cfg) == ["il"]


def test_marcatore_di_pagina_ignorato_come_numero_di_tipo() -> None:
    assert token_di_tipo("[pag. 3] testo") == []


# ---------------------------------------------------------------- token di tipo aggiunti


@pytest.mark.parametrize(
    "testo",
    ["01/03/2025", "1/3/2025", "01.03.2025", "01-03-2025", "1 gennaio 2027", "1° gennaio 2027",
     "15 Marzo 2030", "1 gennaio"],
)
def test_data(testo: str) -> None:
    assert token_di_tipo(f"decorrenza {testo} inclusa") == [DATA]


@pytest.mark.parametrize("testo", ["32/01/2025", "01/13/2025", "1/2025", "2025", "12.3"])
def test_non_data(testo: str) -> None:
    assert DATA not in token_di_tipo(testo)


@pytest.mark.parametrize(
    "testo",
    ["€ 1.500,00", "€1.500", "1.500,00 €", "1.500 euro", "euro 200", "EUR 10,50", "1.500,00",
     "1.000.000,00", "€ 12,50"],
)
def test_importo(testo: str) -> None:
    assert token_di_tipo(f"canone {testo} mensile") == [IMPORTO]


@pytest.mark.parametrize(
    "testo",
    ["12", "durata 3 anni", "euro", "articolo 15", "2.000 mq", "12.345 abitanti", "ore 10,30",
     "voto 7,50", "1,50 m", "500,00", "1.000.000"],
)
def test_non_importo(testo: str) -> None:
    assert IMPORTO not in token_di_tipo(testo)


@pytest.mark.parametrize("testo", ["3%", "3,5 %", "12.5%", "10 per cento", "10 percento"])
def test_percentuale(testo: str) -> None:
    assert token_di_tipo(f"tasso {testo} annuo") == [PERCENTUALE]


def test_percentuale_vince_su_importo() -> None:
    assert token_di_tipo("3,50%") == [PERCENTUALE]


def test_data_vince_su_importo() -> None:
    assert token_di_tipo("01.03.2025") == [DATA]


@pytest.mark.parametrize("testo", ["AAABBB00A00A000A", "aaabbb00a00a000a", "AAABBBLMALMALMNA"])
def test_codice_fiscale(testo: str) -> None:
    assert token_di_tipo(f"cf {testo} del cliente") == [CF]


@pytest.mark.parametrize("testo", ["AAABBB00A00A000", "AAABBB00Z00A000A", "XAAABBB00A00A000A"])
def test_non_codice_fiscale(testo: str) -> None:
    assert CF not in token_di_tipo(testo)


@pytest.mark.parametrize("testo", ["01234567890", "IT01234567890"])
def test_partita_iva(testo: str) -> None:
    assert token_di_tipo(f"partita iva {testo}") == [PIVA]


@pytest.mark.parametrize("testo", ["0123456789", "012345678901", "A01234567890"])
def test_non_partita_iva(testo: str) -> None:
    assert PIVA not in token_di_tipo(testo)


def test_undici_cifre_solo_partita_iva() -> None:
    assert token_di_tipo("01234567890") == [PIVA]


def test_iban_compatto_e_con_spazi() -> None:
    iban = iban_italiano_fittizio()
    con_spazi = " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))
    assert token_di_tipo(f"IBAN {iban} intestato") == [IBAN]
    assert token_di_tipo(f"IBAN {con_spazi} intestato a Soggetto Fittizio") == [IBAN]


def test_iban_non_assorbe_le_parole_seguenti() -> None:
    iban = iban_italiano_fittizio()
    assert token_di_tipo(f"{iban} BANCA FITTIZIA 01/01/2030") == [IBAN, DATA]


def test_iban_con_controllo_errato_ma_forma_italiana() -> None:
    iban = iban_italiano_fittizio()
    sbagliato = iban[:2] + ("00" if iban[2:4] != "00" else "01") + iban[4:]
    assert token_di_tipo(sbagliato) == [IBAN]


def test_iban_straniero_valido_con_controllo() -> None:
    bban = "123456789012345678"  # IBAN tedesco: 22 caratteri in tutto
    numerico = "".join(str(int(c, 36)) for c in bban + "DE00")
    iban = f"DE{98 - int(numerico) % 97:02d}{bban}"
    assert token_di_tipo(iban) == [IBAN]


def test_iban_falso_non_riconosciuto() -> None:
    assert IBAN not in token_di_tipo("AB12CDEFGHIJKLMNOP")


def test_token_di_tipo_aggiunti_non_sostitutivi() -> None:
    token = tokenizza("decorrenza 01/03/2025 canone € 1.500,00")
    assert token[:2] == [*tokenizza("decorrenza"), "01"]
    assert token[-2:] == [DATA, IMPORTO]
    assert "1" in token and "500" in token


def test_un_token_per_occorrenza_in_ordine() -> None:
    testo = "dal 01/01/2030 al 31/12/2030, canone 3% e rata € 100"
    assert token_di_tipo(testo) == [DATA, DATA, PERCENTUALE, IMPORTO]


# ---------------------------------------------------------------- query


def test_query_conserva_token_di_tipo_espliciti() -> None:
    token = tokenizza_query("durata decorrenza __data__")
    assert token == [*tokenizza("durata decorrenza"), DATA]
    assert tokenizza("data")[0] not in token


def test_query_con_data_scritta() -> None:
    assert DATA in tokenizza_query("scadenza 01/01/2030")


def test_query_token_sconosciuto_trattato_come_testo() -> None:
    token = tokenizza_query("__scadenza__ durata")
    assert "__scadenza__" not in token
    assert tokenizza("scadenza")[0] in token


def test_testo_denso_senza_token_di_tipo() -> None:
    assert testo_query_denso("durata decorrenza __data__") == "durata decorrenza"


def test_testo_denso_solo_token_di_tipo_usa_sostituti() -> None:
    assert testo_query_denso("__data__ __importo__") == "data importo"
    assert testo_query_denso("__iban__") == "iban"


def test_testo_denso_sostituti_configurabili() -> None:
    sostituti = tuple((t, "giorno" if t == DATA else s) for t, s in CFG.testo_sostitutivo_tipi)
    cfg = ConfigTokenizzazione(testo_sostitutivo_tipi=sostituti)
    assert testo_query_denso("__data__", cfg) == "giorno"


@pytest.mark.parametrize("testo", ["__data__,", "__data__ e", "__DATA__ della"])
def test_testo_denso_con_sola_punteggiatura_o_stopword(testo: str) -> None:
    assert testo_query_denso(testo) == "data"


def test_token_di_tipo_maiuscolo_nella_query() -> None:
    assert tokenizza_query("__DATA__") == [DATA]


# ---------------------------------------------------------------- correzioni della revisione


@pytest.mark.parametrize(
    "testo",
    ["rif. AA00 come da modulo allegato alla domanda", "IT00 COME DA MODULO ALLEGATO ALLA DOMANDA",
     "codice DE12 ABCD EFGH IJKL MNOP QRST", "XX99 frase contrattuale qualsiasi senza codici"],
)
def test_codice_seguito_da_testo_non_e_iban(testo: str) -> None:
    assert IBAN not in token_di_tipo(testo)


def test_falsi_iban_rari_su_molte_frasi() -> None:
    frasi = ["come da modulo allegato", "secondo quanto previsto", "ALLA DATA DI FIRMA DEL"]
    codici = [f"{a}{b}{n:02d}" for a in "ADFGIS" for b in "ETRK" for n in range(0, 100, 7)]
    falsi = sum(IBAN in token_di_tipo(f"{c} {f}") for c in codici for f in frasi)
    assert falsi == 0


def test_iban_con_lettera_al_posto_di_cifra_nel_conto() -> None:
    iban = iban_italiano_fittizio()
    con_errore = iban[:20] + "O" + iban[21:]  # il conto è alfanumerico: resta valido per struttura
    assert token_di_tipo(con_errore) == [IBAN]


@pytest.mark.parametrize(
    ("posizione", "lettera"),
    [(3, "O"), (7, "O"), (9, "I"), (12, "l")],
)
def test_iban_con_errori_ocr_nelle_cifre(posizione: int, lettera: str) -> None:
    iban = iban_italiano_fittizio()
    con_errore = iban[:posizione] + lettera + iban[posizione + 1 :]
    con_spazi = " ".join(con_errore[i : i + 4] for i in range(0, len(con_errore), 4))
    assert token_di_tipo(f"IBAN {con_spazi} intestato") == [IBAN]


def test_iban_con_due_spazi_tra_i_blocchi() -> None:
    iban = iban_italiano_fittizio()
    con_spazi = "  ".join(iban[i : i + 4] for i in range(0, len(iban), 4))
    assert token_di_tipo(f"IBAN {con_spazi} intestato") == [IBAN]


def test_iban_con_tre_spazi_non_riconosciuto() -> None:
    iban = iban_italiano_fittizio()
    con_spazi = "   ".join(iban[i : i + 4] for i in range(0, len(iban), 4))
    assert IBAN not in token_di_tipo(con_spazi)


def test_correzioni_ocr_solo_per_iban_italiani() -> None:
    bban = "123456789012345678"
    numerico = "".join(str(int(c, 36)) for c in bban + "DE00")
    iban = f"DE{98 - int(numerico) % 97:02d}{bban}"
    assert IBAN not in token_di_tipo(iban[:6] + "O" + iban[7:])


def test_iban_seguito_da_parole_maiuscole() -> None:
    iban = iban_italiano_fittizio()
    con_spazi = " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))
    assert token_di_tipo(f"{con_spazi} BANCA FITTIZIA") == [IBAN]


def test_iban_paese_sconosciuto_ignorato() -> None:
    assert IBAN not in token_di_tipo("ZZ12345678901234567")


@pytest.mark.parametrize("testo", ["€ 1 500,00", "€ 15 000", "EUR 1 500", "1 500,00 euro"])
def test_importo_con_migliaia_separate_da_spazio(testo: str) -> None:
    assert token_di_tipo(testo) == [IMPORTO]


@pytest.mark.parametrize("testo", ["P.IVA01234567890", "p.iva01234567890", "P.IVA: 01234567890"])
def test_partita_iva_con_etichetta_attaccata(testo: str) -> None:
    assert token_di_tipo(testo) == [PIVA]


@pytest.mark.parametrize("testo", ["1°gennaio 2027", "01 / 03 / 2025"])
def test_date_con_spaziature_ocr(testo: str) -> None:
    assert token_di_tipo(testo) == [DATA]


def test_molte_occorrenze_restano_veloci() -> None:
    import time

    testo = " ".join(["01/01/2030"] * 10_000)
    inizio = time.perf_counter()
    assert len(token_di_tipo(testo)) == 10_000
    assert time.perf_counter() - inizio < 2.0


@pytest.mark.parametrize(
    ("testo", "attesi"),
    [
        ("entro il 30/06/2025 € 1.000 a titolo", [DATA, IMPORTO]),
        ("scadenza 31/12/2025 euro 500", [DATA, IMPORTO]),
        ("il 1 gennaio 2025 euro 300", [DATA, IMPORTO]),
        ("dal 01/01/2030 al 31/12/2030 € 100", [DATA, DATA, IMPORTO]),
    ],
)
def test_importo_dopo_una_data(testo: str, attesi: list[str]) -> None:
    assert token_di_tipo(testo) == attesi


@pytest.mark.parametrize("testo", ["123 " * 8000, "150.000 " * 4000, "1.2" * 20000, "€ " + "1 " * 20000])
def test_sequenze_di_numeri_restano_veloci(testo: str) -> None:
    import time

    inizio = time.perf_counter()
    token_di_tipo(testo)
    assert time.perf_counter() - inizio < 1.0


FORMATI_IBAN = [
    lambda c: f"IBAN {c[:2]} {c[2:4]} {c[4]} {c[5:10]} {c[10:15]} {c[15:]}",
    lambda c: "IBAN " + " ".join(c),
    lambda c: f"IBAN {c[:4]}\t{c[4:8]}\t{c[8:]}",
    lambda c: f"IBAN {c[:4]} {c[4:8]} {c[8:]}",
    lambda c: f"IBAN{c}",
]


@pytest.mark.parametrize("formato", FORMATI_IBAN)
def test_iban_a_campi_caselle_e_separatori(formato: object) -> None:
    testo = formato(iban_italiano_fittizio())  # type: ignore[operator]
    assert token_di_tipo(testo) == [IBAN]


def test_correzioni_ocr_iban_configurabili() -> None:
    iban = iban_italiano_fittizio()
    assert iban[9] == "5"
    con_s = iban[:9] + "S" + iban[10:]  # S letta al posto di 5 nell'ABI
    assert IBAN not in token_di_tipo(con_s)
    cfg = ConfigTokenizzazione(correzioni_ocr_iban=(*CFG.correzioni_ocr_iban, ("S", "5")))
    assert token_di_tipo(con_s, cfg) == [IBAN]


def test_paesi_strutturati_configurabili() -> None:
    iban = iban_italiano_fittizio()
    sbagliato = iban[:2] + ("00" if iban[2:4] != "00" else "01") + iban[4:]
    cfg = ConfigTokenizzazione(paesi_iban_struttura=())
    assert IBAN not in token_di_tipo(sbagliato, cfg)


@pytest.mark.parametrize("testo", ["€: 1.500", "€  1.500", "importo EUR1.500", "500euro"])
def test_varianti_di_importo_con_valuta(testo: str) -> None:
    assert token_di_tipo(testo) == [IMPORTO]


@pytest.mark.parametrize("testo", ["pagine 1 - 2 - 30", "versione 1.2.10", "commi 1.2.30"])
def test_numerazioni_non_sono_date(testo: str) -> None:
    assert DATA not in token_di_tipo(testo)


# ---------------------------------------------------------------- telefono ed email (scheda Contacts)


@pytest.mark.parametrize(
    "testo",
    ["tel. 02 1234 5678", "+39 333 1234567", "0039 02 12345678", "cell. 3331234567",
     "tel. 02-1234567", "cell. 333/1234567", "fax: 06.1234.5678", "Tel.+39 02 12345678.", "numero di telefono 02 1234 5678",
     "recapito 0612345678", "cell. 333 1234567."],
)
def test_telefono(testo: str) -> None:
    assert token_di_tipo(testo) == [TELEFONO]


@pytest.mark.parametrize(
    "testo",
    ["0212345678", "3331234567", "02-1234567", "333 1234567", "CAP 20121", "350.000.000", "pratica 0001234567",
     "protocollo n. 0123 4567 del", "prot. 0123/4567", "rif.: 02 1234 5678", "entro 30 giorni",
     "versione 3.1.2", "art. 3 comma 2", "tel. 0,50", "333 12", "tel. 02 12"],
)
def test_non_telefono(testo: str) -> None:
    assert TELEFONO not in token_di_tipo(testo)


def test_telefono_con_prefisso_dopo_un_altra_parola() -> None:
    assert token_di_tipo("n. +39 02 1234 5678") == [TELEFONO]


def test_telefono_scarta_l_anno_che_segue() -> None:
    assert token_di_tipo("tel. 02 1234567 2025") == [TELEFONO]


def test_telefono_seguito_da_virgola() -> None:
    assert token_di_tipo("telefono 333 123 4567, email a@esempio.it") == [TELEFONO, EMAIL]


def test_priorita_su_partita_iva_e_data() -> None:
    assert token_di_tipo("01234567890") == [PIVA]
    assert token_di_tipo("02/03/2025") == [DATA]
    assert token_di_tipo("3 500 000 euro") == [IMPORTO]


@pytest.mark.parametrize(
    "testo",
    ["m.esempio@fornitore-fittizio.example", "pec: ufficio.legale@pec.esempio.it",
     "mario @ esempio.it", "A.B-C_d+e@sotto.dominio.example"],
)
def test_email(testo: str) -> None:
    assert token_di_tipo(testo) == [EMAIL]


@pytest.mark.parametrize("testo", ["@esempio.it", "mario@", "mario@esempio", "pagina @ 3", "a@b.c"])
def test_non_email(testo: str) -> None:
    assert EMAIL not in token_di_tipo(testo)


def test_email_resta_anche_come_parole() -> None:
    token = tokenizza("scrivere a ufficio.legale@pec.esempio.it")
    assert token[-1] == EMAIL
    assert tokenizza("legale")[0] in token


def test_sostituti_telefono_ed_email() -> None:
    assert testo_query_denso("__telefono__ __email__") == "telefono email"
    assert tokenizza_query("recapiti __email__") == [*tokenizza("recapiti"), EMAIL]


def test_telefono_soglie_configurabili() -> None:
    cfg = ConfigTokenizzazione(cifre_telefono_fisso=(11, 11))  # 10 cifre: troppo poche
    assert TELEFONO not in token_di_tipo("tel. 02 1234 5678", cfg)


@pytest.mark.parametrize("testo", ["3 " * 20000, "02 " * 20000, "a@" * 20000, "a." * 20000 + "@x"])
def test_telefono_ed_email_restano_veloci(testo: str) -> None:
    import time

    inizio = time.perf_counter()
    token_di_tipo(testo)
    assert time.perf_counter() - inizio < 1.0


def test_negazioni_e_limiti_restano_token() -> None:
    token = tokenizza("non più di trenta giorni né oltre")
    for parola in ("non", "più", "né"):
        radice = tokenizza(parola)
        assert radice and radice[0] in token


def test_elisioni_e_pronomi_sono_stopword() -> None:
    assert tokenizza("d'ufficio c'è esso essa") == tokenizza("ufficio")


def test_configurazione_hashable() -> None:
    assert hash(CFG) == hash(ConfigTokenizzazione())


def test_testo_denso_vuoto() -> None:
    assert testo_query_denso("   ") == ""


def test_determinismo() -> None:
    testo = f"Il canone di € 1.500,00 dal 01/01/2030, IBAN {iban_italiano_fittizio()}."
    assert tokenizza(testo) == tokenizza(testo)
    assert tokenizza_query(testo) == tokenizza_query(testo)
