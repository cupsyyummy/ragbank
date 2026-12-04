"""Riconoscimento dei numeri di telefono italiani per il token __telefono__ (decisioni A27-A31).

Regole (A31, versione semplificata):
- un numero è telefono solo con un indizio: il prefisso +39 o 0039 (anche "(+39)" o "+ 39"),
  oppure un'etichetta di telefono ("tel.", "cell.", "fax"...) come ultima parola prima del numero,
  sulla stessa riga; senza indizio non è mai un telefono;
- dopo il prefisso: fisso se inizia con 0, mobile se inizia con 3, con le cifre ammesse in config;
- un prefisso estero (+33, 0041...) esclude il numero;
- più numeri dopo un solo indizio ("Tel. 02 1234567/333 1234567") si dividono solo se ogni
  parte è un numero valido e le parti coprono tutta la sequenza; altrimenti vale il tratto valido
  più lungo dall'inizio ("tel. 02 1234567 2025");
- solo il primo numero dopo l'indizio vince sulla P.IVA (A28): gli altri hanno con_indizio falso.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from core.config import ConfigTokenizzazione

_PAROLA = re.compile(r"\S+")
_GRUPPO = re.compile(r"(?:\(\+ ?\d+\)|\+ ?\d+)\d*|\d+")
_NON_CIFRA = re.compile(r"\D")


@dataclass(frozen=True)
class Tratto:
    """Posizione di un telefono; con_indizio vale per il primo numero dopo prefisso o etichetta."""

    inizio: int
    fine: int
    con_indizio: bool


@dataclass(frozen=True)
class _Gruppo:
    """Gruppo di cifre di una sequenza, con la sua posizione nel testo."""

    inizio: int
    fine: int
    cifre: str
    con_piu: bool


def trova_telefoni(testo: str, cfg: ConfigTokenizzazione) -> list[Tratto]:
    """Posizioni dei telefoni nel testo, in ordine."""
    etichette = _etichette(cfg)
    risultato: list[Tratto] = []
    for sequenza in _schema_sequenza(cfg).finditer(testo):
        gruppi = _gruppi(sequenza.start(), sequenza.group(0))
        for numero, blocco in enumerate(_blocchi(gruppi, cfg)):
            # L'etichetta vale solo per il primo blocco; gli altri iniziano con "+"
            etichetta = numero == 0 and _etichetta_prima(testo, sequenza.start(), etichette, cfg)
            risultato.extend(_telefoni_del_blocco(blocco, etichetta, cfg))
    return risultato


def _blocchi(gruppi: list[_Gruppo], cfg: ConfigTokenizzazione) -> list[list[_Gruppo]]:
    """Divide la sequenza a ogni prefisso internazionale ("+..." o "00..."):
    "+39 02 1234567 0039 333 1234567" sono due blocchi, ognuno con il suo prefisso."""
    blocchi: list[list[_Gruppo]] = []
    for gruppo in gruppi:
        if not blocchi or gruppo.con_piu or _apre_prefisso(gruppo, cfg):
            blocchi.append([gruppo])
        else:
            blocchi[-1].append(gruppo)
    return blocchi


def _apre_prefisso(gruppo: _Gruppo, cfg: ConfigTokenizzazione) -> bool:
    """Vero per un gruppo "0039..." o "0041...": prefisso internazionale (non "000...")."""
    internazionale = cfg.prefisso_internazionale
    resto = gruppo.cifre[len(internazionale) :]
    return gruppo.cifre.startswith(internazionale) and bool(resto) and resto[0] != "0"


def _telefoni_del_blocco(
    gruppi: list[_Gruppo], etichetta: bool, cfg: ConfigTokenizzazione
) -> list[Tratto]:
    """Telefoni di un blocco: servono il prefisso italiano o l'etichetta."""
    if _prefisso_estero(gruppi[0], cfg):
        return []
    inizio_blocco = gruppi[0].inizio
    gruppi, con_prefisso = _togli_prefisso(gruppi, cfg)
    if not gruppi or not (con_prefisso or etichetta):
        return []
    parti = _copertura_completa(gruppi, cfg) or _tratto_iniziale(gruppi, cfg)
    tratti: list[Tratto] = []
    for parte in parti:
        inizio = inizio_blocco if con_prefisso and not tratti else parte[0].inizio
        tratti.append(Tratto(inizio, parte[-1].fine, not tratti))
    return tratti


def _copertura_completa(gruppi: list[_Gruppo], cfg: ConfigTokenizzazione) -> list[list[_Gruppo]]:
    """Divisione di tutti i gruppi in numeri validi; vuota se non esiste.

    Tra più divisioni vincono le parti più lunghe da sinistra. Memorizzata per indice di
    partenza: il tempo è quadratico nel numero di gruppi (al più max_gruppi_telefono + 1).
    """
    memoria: dict[int, list[list[_Gruppo]] | None] = {len(gruppi): []}

    def da(inizio: int) -> list[list[_Gruppo]] | None:
        if inizio not in memoria:
            memoria[inizio] = None
            for fine in range(len(gruppi), inizio, -1):
                if _cifre_valide(_cifre(gruppi[inizio:fine]), cfg):
                    resto = da(fine)
                    if resto is not None:
                        memoria[inizio] = [gruppi[inizio:fine], *resto]
                        break
        return memoria[inizio]

    return da(0) or []


def _tratto_iniziale(gruppi: list[_Gruppo], cfg: ConfigTokenizzazione) -> list[list[_Gruppo]]:
    """Il tratto valido più lungo che parte dal primo gruppo, se esiste."""
    for fine in range(len(gruppi), 0, -1):
        if _cifre_valide(_cifre(gruppi[:fine]), cfg):
            return [gruppi[:fine]]
    return []


def _cifre(gruppi: list[_Gruppo]) -> str:
    """Cifre di più gruppi unite."""
    return "".join(gruppo.cifre for gruppo in gruppi)


def _cifre_valide(cifre: str, cfg: ConfigTokenizzazione) -> bool:
    """Prima cifra di fisso o mobile e numero di cifre nell'intervallo previsto."""
    if not cifre:
        return False
    if cifre[0] in cfg.cifre_iniziali_fisso:
        minimo, massimo = cfg.cifre_telefono_fisso
    elif cifre[0] in cfg.cifre_iniziali_mobile:
        minimo, massimo = cfg.cifre_telefono_mobile
    else:
        return False
    return minimo <= len(cifre) <= massimo


def _prefisso_estero(primo: _Gruppo, cfg: ConfigTokenizzazione) -> bool:
    """Vero per "+33..." o "0041...": prefisso internazionale diverso da quello italiano."""
    if primo.con_piu:
        return not primo.cifre.startswith(cfg.prefisso_telefono)
    if not _apre_prefisso(primo, cfg):
        return False  # i prefissi di paese non iniziano con 0: "000 1111111" non è estero
    return not primo.cifre[len(cfg.prefisso_internazionale) :].startswith(cfg.prefisso_telefono)


def _togli_prefisso(
    gruppi: list[_Gruppo], cfg: ConfigTokenizzazione
) -> tuple[list[_Gruppo], bool]:
    """Toglie +39 o 0039, anche attaccati al numero; indica se c'erano."""
    primo = gruppi[0]
    forma = (
        cfg.prefisso_telefono
        if primo.con_piu
        else cfg.prefisso_internazionale + cfg.prefisso_telefono
    )
    if primo.cifre == forma:
        return gruppi[1:], True
    if primo.cifre.startswith(forma):
        resto = _Gruppo(primo.inizio, primo.fine, primo.cifre[len(forma) :], False)
        return [resto, *gruppi[1:]], True
    return gruppi, False


def _etichetta_prima(
    testo: str, inizio: int, etichette: frozenset[str], cfg: ConfigTokenizzazione
) -> bool:
    """Vero se l'ultima parola prima del numero, sulla stessa riga, è un'etichetta di telefono."""
    inizio_finestra = max(0, inizio - cfg.finestra_etichetta_telefono)
    # l'a capo si cerca solo nella finestra: cercarlo in tutto il testo sarebbe quadratico
    inizio_riga = testo.rfind("\n", inizio_finestra, inizio) + 1
    finestra = testo[max(inizio_riga, inizio_finestra) : inizio]
    for parola in reversed(_PAROLA.findall(finestra.casefold())):
        if not any(carattere.isalnum() for carattere in parola):
            continue  # parole senza lettere né cifre (":", "|", "—", "____") si saltano
        return _e_etichetta(parola.strip(cfg.punteggiatura_etichette), etichette, cfg)
    return False


def _e_etichetta(parola: str, etichette: frozenset[str], cfg: ConfigTokenizzazione) -> bool:
    """La parola, o una sua parte divisa da "/", "-" o ".", è un'etichetta di telefono."""
    if parola in etichette:
        return True
    if not any(divisore in parola for divisore in cfg.divisori_etichette):
        return False
    return any(parte in etichette for parte in _schema_divisori(cfg).split(parola) if parte)


def _gruppi(inizio: int, sequenza: str) -> list[_Gruppo]:
    """Gruppi di cifre della sequenza, con parentesi, spazi e + tolti dalle cifre."""
    return [
        _Gruppo(
            inizio + parte.start(),
            inizio + parte.end(),
            _NON_CIFRA.sub("", parte.group(0)),
            "+" in parte.group(0),
        )
        for parte in _GRUPPO.finditer(sequenza)
    ]


@lru_cache(maxsize=8)
def _schema_sequenza(cfg: ConfigTokenizzazione) -> re.Pattern[str]:
    """Sequenza di gruppi di cifre separati da un solo separatore."""
    massimo = max(cfg.cifre_telefono_fisso[1], cfg.cifre_telefono_mobile[1]) + len(
        cfg.prefisso_internazionale + cfg.prefisso_telefono
    )
    cifre = rf"\d{{1,{massimo}}}"
    altre = rf"(?:\d{{1,{massimo}}})?"
    tra_parentesi = rf"\(\d{{1,{cfg.max_cifre_parentesi_telefono}}}\)"  # "(0)" o "(02)"
    # "(+39)", "+39" o "+ 39" (anche "+39(0)2"), cifre tra parentesi, cifre; la parentesi
    # chiusa vale solo dopo una aperta; la sequenza non inizia dentro "1,5" o "2.3", salvo con "+"
    gruppo = (
        rf"(?:\(\+ ?{cifre}\){altre}|{tra_parentesi}{altre}|\+ ?{cifre}(?:{tra_parentesi})?{altre}"
        rf"|{cifre}{altre}(?![\d)]))"
    )
    separatore = "[" + re.escape(cfg.separatori_telefono) + "]"
    aggiuntivi = cfg.max_gruppi_telefono - 1
    return re.compile(
        rf"(?<![\w+(])(?:(?=[+(])|(?<!\d[.,])){gruppo}(?:{separatore}{gruppo}){{0,{aggiuntivi}}}(?!\w|[.,]\d)"
    )


@lru_cache(maxsize=8)
def _schema_divisori(cfg: ConfigTokenizzazione) -> re.Pattern[str]:
    """Divide le etichette composte ("tel./fax") nelle loro parti."""
    return re.compile("[" + re.escape(cfg.divisori_etichette) + "]")


@lru_cache(maxsize=8)
def _etichette(cfg: ConfigTokenizzazione) -> frozenset[str]:
    """Etichette di telefono normalizzate."""
    return frozenset(
        parola.casefold().strip(cfg.punteggiatura_etichette)
        for parola in cfg.parole_etichetta_telefono
    )
