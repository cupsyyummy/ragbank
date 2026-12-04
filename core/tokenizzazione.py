"""Tokenizzazione per BM25: minuscole, stopword, stemmer italiano e token di tipo aggiunti."""

import re
import string
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import snowballstemmer

from core.config import CONFIG_TOKENIZZAZIONE, ConfigTokenizzazione
from core.telefono import trova_telefoni

DATA = "__data__"
IMPORTO = "__importo__"
CF = "__cf__"
PIVA = "__piva__"
IBAN = "__iban__"
PERCENTUALE = "__percentuale__"
TELEFONO = "__telefono__"
EMAIL = "__email__"
TOKEN_DI_TIPO = (DATA, IMPORTO, CF, PIVA, IBAN, PERCENTUALE, TELEFONO, EMAIL)
APOSTROFI = ("’", "‘", "´", "`", "ʼ")
# Posizioni numeriche dell'IBAN italiano: controllo (2-3), ABI e CAB (5-14)
POSIZIONI_NUMERICHE_IBAN_IT = (2, 3, *range(5, 15))

RE_PAROLA = re.compile(r"[^\W_]+")
RE_TOKEN_DI_TIPO = re.compile(r"__[a-z]+__", re.IGNORECASE)
MESI = (
    "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre"
)
GIORNO = r"(?:0?[1-9]|[12]\d|3[01])"
MESE = r"(?:0?[1-9]|1[0-2])"
# gg/mm/aa e gg-mm-aa compatti; con il punto o con spazi serve l'anno a 4 cifre ("versione 1.2.10")
RE_DATA_COMPATTA = re.compile(
    rf"(?<![\d.,/-]){GIORNO}([/\-]){MESE}\1(?:\d{{4}}|\d{{2}})(?![\d.,/-]?\d)"
)
RE_DATA_ANNO_LUNGO = re.compile(
    rf"(?<![\d.,/-]){GIORNO} ?([/.\-]) ?{MESE} ?\1 ?\d{{4}}(?![\d.,/-]?\d)"
)
RE_DATA_TESTUALE = re.compile(
    rf"(?<!\d){GIORNO}\s?[°º]?\s*(?:{MESI})(?:\s+\d{{4}})?\b", re.IGNORECASE
)
RE_PERCENTUALE = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)?\s?(?:%|per\s?cento\b)", re.IGNORECASE)
RE_CF = re.compile(
    r"(?<![A-Z0-9])[A-Z]{6}[0-9LMNP-V]{2}[A-EHLMPRST][0-9LMNP-V]{2}[A-Z][0-9LMNP-V]{3}[A-Z](?![A-Z0-9])",
    re.IGNORECASE,
)
RE_EMAIL = re.compile(
    r"(?<![\w.%+-])[A-Za-z0-9](?:[A-Za-z0-9._%+-]{0,63})\s?@\s?"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})(?:\.[A-Za-z0-9-]{1,63}){0,5}\.[A-Za-z]{2,24}(?![\w-])"
)
# Ammessa anche l'etichetta attaccata, frequente nell'OCR: "P.IVA01234567890"
RE_PIVA = re.compile(
    r"(?:(?<![A-Za-z0-9])|(?<=IVA)|(?<=iva))(?:IT)?\d{11}(?![A-Za-z0-9])", re.IGNORECASE
)


class _Stemmer(Protocol):
    """Interfaccia minima dello stemmer Snowball."""

    def stemWords(self, parole: Sequence[str]) -> list[str]:  # noqa: N802 (nome della libreria)
        """Riduce le parole alla radice."""
        ...


@dataclass(frozen=True)
class _Occorrenza:
    """Posizione di un token di tipo nel testo."""

    inizio: int
    fine: int
    token: str


@dataclass(frozen=True)
class _Schemi:
    """Espressioni che dipendono dalla configurazione, compilate una volta."""

    importi: tuple[re.Pattern[str], ...]
    inizio_iban: re.Pattern[str]
    iban_strutturato: re.Pattern[str]
    caratteri_iban: frozenset[str]


def tokenizza(testo: str, cfg: ConfigTokenizzazione = CONFIG_TOKENIZZAZIONE) -> list[str]:
    """Token di un chunk: parole normalizzate e, in coda, i token di tipo trovati."""
    return [*_token_parole(testo, cfg), *token_di_tipo(testo, cfg)]


def tokenizza_query(testo: str, cfg: ConfigTokenizzazione = CONFIG_TOKENIZZAZIONE) -> list[str]:
    """Token di una query: come il testo, ma i token di tipo scritti nella query restano intatti."""
    pulito = _senza_token_di_tipo(testo)
    return [*_token_parole(pulito, cfg), *_token_espliciti(testo), *token_di_tipo(pulito, cfg)]


def testo_query_denso(testo: str, cfg: ConfigTokenizzazione = CONFIG_TOKENIZZAZIONE) -> str:
    """Testo della query per l'embedding: senza token di tipo, o con il loro sostituto.

    Il sostituto vale quando, tolti i token di tipo, non resta nessuna parola utile.
    """
    pulito = " ".join(_senza_token_di_tipo(testo).split())
    espliciti = _token_espliciti(testo)
    if _ha_parole_utili(pulito, cfg) or not espliciti:
        return pulito
    sostituti = dict(cfg.testo_sostitutivo_tipi)
    return " ".join(sostituti[token] for token in espliciti)


def token_di_tipo(testo: str, cfg: ConfigTokenizzazione = CONFIG_TOKENIZZAZIONE) -> list[str]:
    """Token di tipo in ordine di posizione; tra corrispondenze sovrapposte vince la prioritaria."""
    occupati = bytearray(len(testo))
    accettate: list[_Occorrenza] = []
    for occorrenza in _candidati(testo, cfg):
        if any(occupati[occorrenza.inizio : occorrenza.fine]):
            continue
        occupati[occorrenza.inizio : occorrenza.fine] = b"\x01" * (occorrenza.fine - occorrenza.inizio)
        accettate.append(occorrenza)
    return [occorrenza.token for occorrenza in sorted(accettate, key=lambda o: (o.inizio, o.fine))]


def carica_stopword(percorso: Path) -> frozenset[str]:
    """Legge il file delle stopword, ignorando righe vuote e commenti."""
    return _stopword(str(percorso))


def _token_parole(testo: str, cfg: ConfigTokenizzazione) -> list[str]:
    """Parole in minuscolo, senza stopword, ridotte alla radice."""
    stopword = carica_stopword(cfg.percorso_stopword)
    parole = [p for p in RE_PAROLA.findall(_apostrofi_dritti(testo).casefold()) if p not in stopword]
    return list(_stemmer(cfg.lingua_stemmer).stemWords(parole))


def _ha_parole_utili(testo: str, cfg: ConfigTokenizzazione) -> bool:
    """Vero se il testo contiene almeno una parola che non è una stopword."""
    stopword = carica_stopword(cfg.percorso_stopword)
    return any(p not in stopword for p in RE_PAROLA.findall(_apostrofi_dritti(testo).casefold()))


def _candidati(testo: str, cfg: ConfigTokenizzazione) -> list[_Occorrenza]:
    """Corrispondenze di tutti i tipi, in ordine di priorità: IBAN, CF, email, data,
    percentuale, importo, primo telefono dopo l'indizio, P.IVA, altri telefoni (A28).

    Ogni forma ha la sua espressione: così una corrispondenza scartata (per esempio "2025 €",
    che perde contro la data) non nasconde quella giusta che la segue ("€ 1.000").
    """
    schemi = _schemi(cfg)
    candidati = _iban(testo, cfg)
    regole: list[tuple[re.Pattern[str], str]] = [
        (RE_CF, CF), (RE_EMAIL, EMAIL),
        (RE_DATA_COMPATTA, DATA), (RE_DATA_ANNO_LUNGO, DATA), (RE_DATA_TESTUALE, DATA),
        (RE_PERCENTUALE, PERCENTUALE),
        *((schema, IMPORTO) for schema in schemi.importi),
    ]
    for schema, token in regole:
        candidati.extend(_Occorrenza(m.start(), m.end(), token) for m in schema.finditer(testo))
    telefoni = trova_telefoni(_coperto(testo, candidati, (DATA, IMPORTO)), cfg)
    candidati.extend(_Occorrenza(t.inizio, t.fine, TELEFONO) for t in telefoni if t.con_indizio)
    candidati.extend(_Occorrenza(m.start(), m.end(), PIVA) for m in RE_PIVA.finditer(testo))
    candidati.extend(_Occorrenza(t.inizio, t.fine, TELEFONO) for t in telefoni if not t.con_indizio)
    return candidati


def _coperto(testo: str, candidati: list[_Occorrenza], tipi: tuple[str, ...]) -> str:
    """Testo con date e importi coperti da spazi, così non si fondono con un telefono vicino:
    "il 01/02/2025 tel. 02 1234 5678", "€ 1.500 +39 333 1234567"."""
    caratteri = list(testo)
    for occorrenza in candidati:
        if occorrenza.token in tipi:
            caratteri[occorrenza.inizio : occorrenza.fine] = " " * (occorrenza.fine - occorrenza.inizio)
    return "".join(caratteri)


def _iban(testo: str, cfg: ConfigTokenizzazione) -> list[_Occorrenza]:
    """IBAN di un paese noto, compatto o diviso in blocchi o caselle, della lunghezza esatta."""
    schemi = _schemi(cfg)
    lunghezze = dict(cfg.lunghezze_iban)
    risultato: list[_Occorrenza] = []
    for inizio in schemi.inizio_iban.finditer(testo):
        lunghezza = lunghezze.get(inizio.group(1) + inizio.group(2))
        if lunghezza is None:
            continue
        letto = _leggi_iban(testo, inizio.start(), lunghezza, cfg)
        if letto is not None and _iban_valido(letto[1], cfg):
            risultato.append(_Occorrenza(inizio.start(), letto[0], IBAN))
    return risultato


def _leggi_iban(
    testo: str, inizio: int, lunghezza: int, cfg: ConfigTokenizzazione
) -> tuple[int, str] | None:
    """Legge esattamente `lunghezza` caratteri IBAN, saltando pochi separatori tra di essi."""
    caratteri_iban = _schemi(cfg).caratteri_iban
    caratteri: list[str] = []
    posizione = inizio
    while posizione < len(testo) and len(caratteri) < lunghezza:
        if testo[posizione] in caratteri_iban:
            caratteri.append(testo[posizione])
            posizione += 1
            continue
        spazi = _separatori_prima_del_codice(testo, posizione, caratteri_iban, cfg)
        if not caratteri or spazi == 0:
            break
        posizione += spazi
    if len(caratteri) != lunghezza:
        return None
    if posizione < len(testo) and testo[posizione].isalnum():
        return None  # il codice prosegue: non è un IBAN di questa lunghezza
    return posizione, "".join(caratteri)


def _separatori_prima_del_codice(
    testo: str, posizione: int, caratteri_iban: frozenset[str], cfg: ConfigTokenizzazione
) -> int:
    """Numero di separatori da saltare se dopo di essi continua il codice, altrimenti 0."""
    fine = posizione
    while (
        fine < len(testo)
        and testo[fine] in cfg.separatori_iban
        and fine - posizione < cfg.max_spazi_iban
    ):
        fine += 1
    if fine == posizione or fine >= len(testo) or testo[fine] not in caratteri_iban:
        return 0
    return fine - posizione


def _iban_valido(letto: str, cfg: ConfigTokenizzazione) -> bool:
    """Codice di controllo corretto, oppure struttura italiana completa (errore OCR sul controllo)."""
    strutturato = letto[:2] in cfg.paesi_iban_struttura
    compatto = _corretto_ocr(letto, cfg) if strutturato else letto
    if strutturato and _schemi(cfg).iban_strutturato.match(compatto):
        return True
    return compatto.isalnum() and compatto == compatto.upper() and _controllo_iban(compatto)


def _corretto_ocr(letto: str, cfg: ConfigTokenizzazione) -> str:
    """Corregge le lettere lette dall'OCR al posto delle cifre nelle posizioni numeriche."""
    correzioni = dict(cfg.correzioni_ocr_iban)
    caratteri = list(letto)
    for posizione in POSIZIONI_NUMERICHE_IBAN_IT:
        if posizione < len(caratteri):
            caratteri[posizione] = correzioni.get(caratteri[posizione], caratteri[posizione])
    return "".join(caratteri)


def _controllo_iban(compatto: str) -> bool:
    """Verifica del codice di controllo IBAN (modulo 97)."""
    riordinato = compatto[4:] + compatto[:4]
    cifre = "".join(str(int(carattere, 36)) for carattere in riordinato)
    return int(cifre) % 97 == 1


@lru_cache(maxsize=8)
def _schemi(cfg: ConfigTokenizzazione) -> _Schemi:
    """Compila le espressioni che dipendono dalla configurazione."""
    gruppi = cfg.max_gruppi_migliaia
    # Un solo tipo di separatore delle migliaia per numero; un numero non deve proseguire con
    # " cifra" (sarebbe l'inizio di un telefono: "euro +39 333 123 4567"); prima della valuta non
    # deve seguire "cifra " (sarebbe la fine di un telefono: "cell. 333 1234567 euro")
    numero = (
        rf"(?:\d{{1,3}}(?:\.\d{{3}}){{1,{gruppi}}}"
        rf"|\d{{1,3}}(?: \d{{3}}){{1,{gruppi}}}(?! \d)"
        rf"|\d{{1,{cfg.max_cifre_importo}}}(?! \d))"
        r"(?:,\d{1,2})?"
    )
    valuta = r"(?:€|(?<![A-Za-z])eur(?:o)?(?![A-Za-z]))"
    importi = (
        re.compile(rf"{valuta}[ \t:.]{{0,2}}{numero}(?![\d.,]?\d)", re.IGNORECASE),
        re.compile(rf"(?<![\d.,])(?<!\d ){numero}[ \t]?{valuta}", re.IGNORECASE),
        re.compile(
            rf"(?<![\d.,])\d{{1,3}}(?:\.\d{{3}}){{1,{cfg.max_gruppi_migliaia}}},\d{{2}}(?![\d.,]?\d)"
        ),
    )
    separatori = "[" + re.escape(cfg.separatori_iban) + rf"]{{0,{cfg.max_spazi_iban}}}"
    inizio = re.compile(rf"(?:(?<![A-Za-z0-9])|(?<=IBAN))([A-Z]){separatori}([A-Z])")
    paesi = "|".join(re.escape(paese) for paese in cfg.paesi_iban_struttura)
    strutturato = re.compile(rf"^(?:{paesi})\d{{2}}[A-Z]\d{{10}}[A-Z0-9]{{12}}$")
    caratteri = frozenset(string.ascii_uppercase + string.digits).union(
        origine for origine, _ in cfg.correzioni_ocr_iban
    )
    return _Schemi(importi, inizio, strutturato, caratteri)


def _token_espliciti(testo: str) -> list[str]:
    """Token di tipo scritti nella query, anche in maiuscolo."""
    trovati = (token.casefold() for token in RE_TOKEN_DI_TIPO.findall(testo))
    return [token for token in trovati if token in TOKEN_DI_TIPO]


def _senza_token_di_tipo(testo: str) -> str:
    """Toglie dal testo i token di tipo scritti esplicitamente."""
    return RE_TOKEN_DI_TIPO.sub(
        lambda m: " " if m.group(0).casefold() in TOKEN_DI_TIPO else m.group(0), testo
    )


def _apostrofi_dritti(testo: str) -> str:
    """Uniforma gli apostrofi tipografici, così "dell’importo" si divide come "dell'importo"."""
    for apostrofo in APOSTROFI:
        testo = testo.replace(apostrofo, "'")
    return testo


@lru_cache(maxsize=8)
def _stopword(percorso: str) -> frozenset[str]:
    """Stopword lette una volta per percorso."""
    righe = Path(percorso).read_text(encoding="utf-8").splitlines()
    voci = (riga.strip().casefold() for riga in righe)
    return frozenset(voce.rstrip("'") for voce in voci if voce and not voce.startswith("#"))


@lru_cache(maxsize=4)
def _stemmer(lingua: str) -> _Stemmer:
    """Stemmer Snowball per la lingua, creato una sola volta."""
    stemmer: _Stemmer = snowballstemmer.stemmer(lingua)
    return stemmer
