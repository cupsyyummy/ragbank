"""Metriche sul gold set (specifica sez. 10): solo numeri aggregati, mai testo dei documenti.

Un valore è trovato se il suo estratto è contenuto in un chunk selezionato per la sua famiglia,
nello stesso documento (B27). Un campo è trovato se almeno uno dei suoi valori lo è (A33).
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from core.indice import IndicePratica
from core.ricerca import Candidato
from eval.gold import RigaGold

_MARCATORE_PAGINA = re.compile(r"\[pag\. \d+\]")
_SILLABA = re.compile(r"(?<=\w)-\s+(?=\w)")


def normalizza_testo(testo: str) -> str:
    """Testo confrontabile: senza marcatori di pagina, sillabazione ricomposta, spazi uniformi (B27)."""
    senza_marcatori = _MARCATORE_PAGINA.sub(" ", testo)
    return " ".join(_SILLABA.sub("", senza_marcatori).split()).casefold()


@dataclass(frozen=True)
class EsitoCampo:
    """Esito di un campo presente nel gold: trovato o no, e coseno migliore del chunk giusto."""

    set_id: str
    famiglia: str
    campo: str
    trovato: bool
    coseno_giusto: float | None  # tra tutti i candidati, anche scartati da tau
    # False se nessuna riga del campo ha il suo estratto in un chunk: errore nel gold o nel testo
    estratto_nell_indice: bool = True


@dataclass(frozen=True)
class Riepilogo:
    """Numeri aggregati di una valutazione."""

    campi: int
    trovati: int
    recall_per_famiglia: dict[str, float]
    chunk_restituiti: float  # media per pratica, dopo la deduplica
    token_restituiti: float  # media per pratica
    coseni_giusti: tuple[float, ...]
    coseni_sbagliati: tuple[float, ...]
    campi_senza_estratto_nell_indice: int = 0  # campi il cui estratto non compare in nessun chunk

    @property
    def recall(self) -> float:
        """Quota dei campi presenti trovati."""
        return self.trovati / self.campi if self.campi else 0.0


def chunk_con_estratto(indice: IndicePratica, riga: RigaGold) -> set[int]:
    """Posizioni dei chunk del documento giusto che contengono l'estratto."""
    estratto = normalizza_testo(riga.estratto)
    return {
        posizione
        for posizione, chunk in enumerate(indice.chunk)
        if chunk.documentName == riga.file and estratto in normalizza_testo(chunk.testo)
    }


def valuta_pratica(
    indice: IndicePratica, gold: Sequence[RigaGold], candidati: Sequence[Candidato]
) -> tuple[list[EsitoCampo], list[float], list[float], set[int]]:
    """Esiti dei campi, coseni dei candidati giusti e sbagliati, posizioni restituite."""
    giusti_per_famiglia: dict[str, set[int]] = defaultdict(set)
    righe_per_campo: dict[tuple[str, str], list[set[int]]] = defaultdict(list)
    for riga in gold:
        if riga.set_id != indice.caseID or riga.assente:
            continue
        posizioni = chunk_con_estratto(indice, riga)
        righe_per_campo[(riga.famiglia, riga.campo)].append(posizioni)
        giusti_per_famiglia[riga.famiglia] |= posizioni
    passati: dict[str, set[int]] = defaultdict(set)
    coseni: dict[tuple[str, int], float] = {}
    for candidato in candidati:
        chiave = (candidato.gruppo, candidato.posizione)
        coseni[chiave] = max(coseni.get(chiave, candidato.coseno), candidato.coseno)
        if candidato.passa:
            passati[candidato.gruppo].add(candidato.posizione)
    esiti = [
        EsitoCampo(
            indice.caseID, famiglia, campo,
            trovato=any(posizioni & passati[famiglia] for posizioni in elenco),
            coseno_giusto=max(
                (coseni[(famiglia, p)] for posizioni in elenco for p in posizioni if (famiglia, p) in coseni),
                default=None,
            ),
            estratto_nell_indice=any(posizioni for posizioni in elenco),
        )
        for (famiglia, campo), elenco in righe_per_campo.items()
    ]
    giusti = [c for (f, p), c in coseni.items() if p in giusti_per_famiglia[f]]
    sbagliati = [c for (f, p), c in coseni.items() if p not in giusti_per_famiglia[f]]
    restituiti = set().union(*passati.values()) if passati else set()
    return esiti, giusti, sbagliati, restituiti


def riepiloga(
    esiti: Iterable[EsitoCampo],
    coseni_giusti: Iterable[float],
    coseni_sbagliati: Iterable[float],
    chunk_per_pratica: Sequence[int],
    token_per_pratica: Sequence[int],
) -> Riepilogo:
    """Aggrega gli esiti di più pratiche."""
    elenco = list(esiti)
    per_famiglia: dict[str, list[bool]] = defaultdict(list)
    for esito in elenco:
        per_famiglia[esito.famiglia].append(esito.trovato)
    pratiche = max(1, len(chunk_per_pratica))
    return Riepilogo(
        campi=len(elenco),
        trovati=sum(e.trovato for e in elenco),
        recall_per_famiglia={f: sum(v) / len(v) for f, v in sorted(per_famiglia.items())},
        chunk_restituiti=sum(chunk_per_pratica) / pratiche,
        token_restituiti=sum(token_per_pratica) / pratiche,
        coseni_giusti=tuple(sorted(coseni_giusti)),
        coseni_sbagliati=tuple(sorted(coseni_sbagliati)),
        campi_senza_estratto_nell_indice=sum(1 for e in elenco if not e.estratto_nell_indice),
    )
