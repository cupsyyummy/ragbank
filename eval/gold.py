"""Gold set: righe del CSV della specifica (sez. 10) e casi della modalità "domanda"."""

import csv
from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from typing import TypeVar

ASSENTE = "ASSENTE"
_T = TypeVar("_T")


@dataclass(frozen=True)
class RigaGold:
    """Un valore di un campo in un punto di un documento; ASSENTE se il campo manca (B30).

    set_id = caseId, file = documentName, famiglia = nome del gruppo.
    """

    set_id: str
    famiglia: str
    campo: str
    valore: str
    file: str
    pagina: str
    estratto: str

    @property
    def assente(self) -> bool:
        """Vero se il campo manca nella pratica."""
        return self.estratto == ASSENTE


@dataclass(frozen=True)
class CasoDomanda:
    """Domanda di esempio, query che l'agente dovrebbe generare e campo che cerca."""

    set_id: str
    famiglia: str
    campo: str
    domanda: str
    query: str


def scrivi_csv(percorso: Path, righe: Sequence[RigaGold] | Sequence[CasoDomanda]) -> None:
    """Scrive il CSV con l'intestazione dei campi della dataclass."""
    if not righe:
        raise ValueError("nessuna riga da scrivere")
    percorso.parent.mkdir(parents=True, exist_ok=True)
    with percorso.open("w", encoding="utf-8", newline="") as file:
        scrittore = csv.writer(file)
        scrittore.writerow([campo.name for campo in fields(righe[0])])
        scrittore.writerows(astuple(riga) for riga in righe)


def leggi_gold(percorso: Path) -> list[RigaGold]:
    """Legge il gold set."""
    return list(_leggi(percorso, RigaGold))


def leggi_domande(percorso: Path) -> list[CasoDomanda]:
    """Legge i casi della modalità "domanda"."""
    return list(_leggi(percorso, CasoDomanda))


def _leggi(percorso: Path, tipo: type[_T]) -> Iterable[_T]:
    """Righe del CSV come istanze della dataclass; l'intestazione deve coincidere."""
    nomi = [campo.name for campo in fields(tipo)]  # type: ignore[arg-type]
    with percorso.open(encoding="utf-8", newline="") as file:
        lettore = csv.DictReader(file)
        if lettore.fieldnames != nomi:
            raise ValueError(f"intestazione inattesa in {percorso.name}")
        for riga in lettore:
            yield tipo(**riga)
