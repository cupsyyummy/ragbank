"""Test del riconoscimento dei telefoni (A27-A31): solo numeri inventati."""

import time
from dataclasses import replace

import pytest

from core.config import ConfigTokenizzazione
from core.telefono import trova_telefoni
from core.tokenizzazione import DATA, IMPORTO, PIVA, TELEFONO, token_di_tipo

CFG = ConfigTokenizzazione()

# ---------------------------------------------------------------- indizio: prefisso o etichetta

CON_PREFISSO = [
    "+39 02 1234 5678", "+39 333 1234567", "0039 02 12345678", "+390212345678", "+39 (0)2 1234 5678",
    "(+39) 02 1234 5678", "+ 39 333 1234567", "+39.02.1234.5678", "+39-333-1234567",
    "+39 000 0000001", "Referente: Mario Esempio, +39 333 123 4567.", "n. +39 02 1234 5678",
    "rif. +39 02 1234 5678",
]
CON_ETICHETTA = [
    "tel. 02 1234 5678", "Tel.: 0212345678", "cell. 3331234567", "fax: 06.1234.5678",
    "Telefono - 02 1234567", "numero di telefono 02 1234 5678", "recapito telefonico 000 1111111",
    "tel./fax 0212345678", "Tel.Fax 0212345678", "Cell./Mob. 3331234567", "tel. (02) 1234567",
    "Tel.+39 02 12345678.", "telefono 333 123 4567, email",
]
SENZA_INDIZIO = [
    "0212345678", "3331234567", "02 1234 5678", "333 1234567", "333 1234567 333 7654321",
    "Delibera 0456/2023", "0123-4567-0123-4567", "0331 234567 0331 234568", "0000 0000",
    "08.30-13.00", "competenza 01/2025", "c/c 0000 1234 5678", "prot. 0123/4567",
    "Tel. n. 02 1234 5678", "tel. pratica 02 1234 5678", "Telefono\n02 1234 5678",
    "ABI/CAB 03069/09606", "importo 300 000 000", "CAP 20121",
]


@pytest.mark.parametrize("testo", CON_PREFISSO + CON_ETICHETTA)
def test_telefono_con_indizio(testo: str) -> None:
    assert [t for t in token_di_tipo(testo) if t == TELEFONO] == [TELEFONO]


@pytest.mark.parametrize("testo", SENZA_INDIZIO)
def test_senza_indizio_mai_telefono(testo: str) -> None:
    assert TELEFONO not in token_di_tipo(testo)


@pytest.mark.parametrize(
    "testo", ["+39 02 12", "tel. 02 12", "tel. 0,50", "tel. 848 123 456", "numero verde 800 123 456",
              "tel. 1234 5678", "+39 1234 5678"]
)
def test_numero_non_valido_dopo_l_indizio(testo: str) -> None:
    assert TELEFONO not in token_di_tipo(testo)


@pytest.mark.parametrize(
    "testo",
    ["+41 22 123 45 67", "tel. +33 3 12 34 56 78", "tel. 0041 22 123 45 67", "+1 302 555 0100",
     "(+44) 20 1234 5678"],
)
def test_esteri_esclusi(testo: str) -> None:
    assert TELEFONO not in token_di_tipo(testo)


def test_tratto_comprende_il_prefisso() -> None:
    testo = "tel. +39 02 1234 5678 fine"
    tratto = trova_telefoni(testo, CFG)[0]
    assert testo[tratto.inizio : tratto.fine] == "+39 02 1234 5678"
    assert tratto.con_indizio is True


# ---------------------------------------------------------------- più numeri dopo un indizio


@pytest.mark.parametrize(
    ("testo", "quanti"),
    [
        ("Tel. 02 1234567 / 333 1234567", 1),  # " / " separa: il secondo non ha indizio
        ("Tel. 02 1234567/333 1234567", 2),
        ("tel. 0212345678 3331234567", 2),
        ("Tel 02 1234567 02 7654321", 2),
        ("Tel. 02 1234567 02 7654321 02 1111111", 3),
        ("+39 02 1234567 +39 333 1234567", 2),
        ("+39 333 1234567 333 7654321", 2),
    ],
)
def test_piu_numeri_dopo_un_indizio(testo: str, quanti: int) -> None:
    assert token_di_tipo(testo) == [TELEFONO] * quanti


def test_tratto_valido_piu_lungo_se_le_parti_non_coprono_tutto() -> None:
    testo = "tel. 02 1234567 2025"
    assert [testo[t.inizio : t.fine] for t in trova_telefoni(testo, CFG)] == ["02 1234567"]


def test_solo_il_primo_numero_eredita_l_indizio() -> None:
    tratti = trova_telefoni("Tel. 02 1234567 02 7654321", CFG)
    assert [t.con_indizio for t in tratti] == [True, False]


# ---------------------------------------------------------------- partita IVA (A28)


@pytest.mark.parametrize("testo", ["+39 06123456789", "tel. 03312345678", "cell. 03312345678"])
def test_telefono_con_indizio_vince_su_partita_iva(testo: str) -> None:
    assert token_di_tipo(testo) == [TELEFONO]


@pytest.mark.parametrize(
    "testo",
    ["01234567890", "P.IVA 01234567890", "partita iva: 01234567890", "tel. P.IVA 01234567890"],
)
def test_partita_iva_senza_indizio(testo: str) -> None:
    assert token_di_tipo(testo) == [PIVA]


@pytest.mark.parametrize(
    "testo",
    ["Tel. 02 1234567 P.I. 01234567890", "Tel. 02 1234567 01234567890",
     "Fax 02 1234567 - 01234567890", "+39 02 1234567 01234567890"],
)
def test_secondo_numero_resta_partita_iva(testo: str) -> None:
    assert token_di_tipo(testo) == [TELEFONO, PIVA]


# ---------------------------------------------------------------- vicinanza con date e importi


@pytest.mark.parametrize(
    ("testo", "attesi"),
    [
        ("in data 01/02/2025 tel. 02 1234 5678", [DATA, TELEFONO]),
        ("tel. 02 1234567 01/02/2025", [TELEFONO, DATA]),
        ("importo 1.500,00 euro +39 333 123 4567", [IMPORTO, TELEFONO]),
        ("cell. 333 1234567 euro", [TELEFONO]),
        ("€ 1.500 +39 333 1234567", [IMPORTO, TELEFONO]),
    ],
)
def test_telefono_vicino_a_date_e_importi(testo: str, attesi: list[str]) -> None:
    assert token_di_tipo(testo) == attesi


# ---------------------------------------------------------------- parametri


def test_parametri_cifre() -> None:
    assert TELEFONO not in token_di_tipo("tel. 02 1234 5678", replace(CFG, cifre_telefono_fisso=(11, 11)))
    assert TELEFONO in token_di_tipo("tel. 800 123 456", replace(CFG, cifre_iniziali_fisso="08"))


def test_parametri_etichette_e_finestra() -> None:
    assert TELEFONO not in token_di_tipo("recapito 0212345678", replace(CFG, parole_etichetta_telefono=()))
    contatto = replace(CFG, parole_etichetta_telefono=("contatto",))
    assert TELEFONO in token_di_tipo("contatto 0212345678", contatto)
    assert TELEFONO not in token_di_tipo("tel. 0212345678", replace(CFG, finestra_etichetta_telefono=2))


def test_parametro_gruppi_massimi() -> None:
    testo = "tel. 0 2 1 2 3 4 5 6 7 8"
    assert TELEFONO in token_di_tipo(testo, replace(CFG, max_gruppi_telefono=10))
    assert TELEFONO not in token_di_tipo(testo, replace(CFG, max_gruppi_telefono=3))


def test_parametro_prefisso() -> None:
    svizzero = replace(CFG, prefisso_telefono="41", cifre_iniziali_fisso="02")
    assert TELEFONO in token_di_tipo("+41 22 123 45 67", svizzero)
    assert TELEFONO not in token_di_tipo("+39 02 1234 5678", svizzero)


# ---------------------------------------------------------------- tempi


def _durata(testo: str) -> float:
    """Tempo migliore su due esecuzioni, per ridurre il rumore."""
    tempi = []
    for _ in range(2):
        inizio = time.perf_counter()
        token_di_tipo(testo)
        tempi.append(time.perf_counter() - inizio)
    return min(tempi)


@pytest.mark.parametrize(
    "blocco", ["0 ", "0-", "tel. 0123 4567 ", "+39 02 1234567 ", "tel. 333 1234567 333 7654321 "]
)
def test_prestazioni_lineari(blocco: str) -> None:
    """Con un testo 4 volte più lungo il tempo cresce al più di 8 volte (niente tempi quadratici)."""
    piccolo = _durata(blocco * 5_000)
    grande = _durata(blocco * 20_000)
    assert grande < 8 * piccolo + 0.05


# ---------------------------------------------------------------- revisione di A31


@pytest.mark.parametrize(
    ("testo", "quanti"),
    [("+39 02 1234567 0041 22 123 45 67", 1), ("Tel. 02 1234567 0039 333 1234567", 2),
     ("+39 02 1234567 0039 02 7654321", 2), ("+39 333 1234567,+39 02 1234567", 2)],
)
def test_prefisso_in_mezzo_alla_sequenza_apre_un_numero(testo: str, quanti: int) -> None:
    assert token_di_tipo(testo) == [TELEFONO] * quanti


@pytest.mark.parametrize(
    "testo", ["Tel. | 02 1234567", "Tel. / 02 1234567", "Tel. — 02 1234567", "Tel. » 3331234567",
              "Tel. _____ 02 1234567"],
)
def test_parole_senza_lettere_ne_cifre_saltate(testo: str) -> None:
    assert token_di_tipo(testo) == [TELEFONO]


@pytest.mark.parametrize("testo", ["+39(0)2 1234 5678", "+39(02)12345678", "Tel.+39(0)212345678"])
def test_parentesi_attaccata_al_prefisso(testo: str) -> None:
    assert token_di_tipo(testo) == [TELEFONO]


def test_sequenza_non_inizia_dentro_un_decimale() -> None:
    assert TELEFONO not in token_di_tipo("tel. 1,5 0212345678")
    assert token_di_tipo("fax: 06.1234.5678") == [TELEFONO]


def test_parametro_cifre_tra_parentesi() -> None:
    assert TELEFONO not in token_di_tipo("+39 (02) 1234567", replace(CFG, max_cifre_parentesi_telefono=1))
