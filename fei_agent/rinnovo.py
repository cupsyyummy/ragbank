"""Calcolo della data del prossimo rinnovo dal contratto (logica pura, senza modello né rete).

Regola (confermata da Stefano il 21/12): se il contratto si rinnova automaticamente, il prossimo rinnovo è la
scadenza del periodo iniziale; se questa è già passata, si aggiunge la durata di rinnovo finché la data è futura.
Senza rinnovo automatico (o senza i dati necessari) il valore resta "non trovato". È sempre un'inferenza da rivedere.
Il risultato dipende da "oggi": la data di riferimento si passa dall'esterno e si scrive nella fonte del valore.
"""

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.formati import data_iso

RE_PERIODO = re.compile(r"(?<!\w)(?=(\d+|[a-zà]+)\s+([a-zà]+))")  # lookahead: prova ogni posizione, le coppie si sovrappongono


@dataclass(frozen=True)
class Periodo:
    """Durata di un rinnovo: mesi di calendario e giorni (uno dei due può essere zero)."""

    mesi: int
    giorni: int


@dataclass(frozen=True)
class EsitoRinnovo:
    """Data calcolata (AAAA-MM-GG) e come si è ottenuta; senza data, il motivo per cui manca."""

    data: str | None
    spiegazione: str


def leggi_periodo(testo: str, cfg: ConfigFEI = CONFIG_FEI) -> Periodo | None:
    """"12 mesi", "dodici mesi", "per tre anni", "1 anno" -> Periodo.

    None se non si legge con certezza: nessuna quantità con unità, durata nulla, oppure più durate diverse
    ("1 anno e 6 mesi": meglio "non trovato" che una data sbagliata).
    """
    trovati: set[Periodo] = set()
    for corrispondenza in RE_PERIODO.finditer(testo.casefold()):
        quantita, unita = corrispondenza.groups()
        numero = int(quantita) if quantita.isdigit() else cfg.numeri_in_lettere.get(quantita)
        radice = next((r for r in cfg.unita_rinnovo if unita.startswith(r)), None)
        if numero and radice:
            mesi, giorni = cfg.unita_rinnovo[radice]
            trovati.add(Periodo(numero * mesi, numero * giorni))
    return next(iter(trovati)) if len(trovati) == 1 else None


def _aggiungi(partenza: date, periodo: Periodo, volte: int) -> date:
    """`volte` periodi dopo la partenza, sempre dalla scadenza originale (niente deriva sui mesi corti)."""
    totale = partenza.year * 12 + partenza.month - 1 + periodo.mesi * volte
    anno, mese = divmod(totale, 12)
    giorno = min(partenza.day, monthrange(anno, mese + 1)[1])
    return date(anno, mese + 1, giorno) + timedelta(days=periodo.giorni * volte)


def calcola_rinnovo(scadenza: str | None, rinnovo_automatico: str | None, durata: str | None, oggi: date,
                    cfg: ConfigFEI = CONFIG_FEI) -> EsitoRinnovo:
    """Prossimo rinnovo secondo la regola del modulo; `oggi` è la data di riferimento.

    Una scadenza uguale a `oggi` non è futura: si aggiunge un periodo (il rinnovo avviene oggi).
    """
    if rinnovo_automatico is None or rinnovo_automatico.strip().casefold() not in cfg.risposte_si_no_positive:
        return EsitoRinnovo(None, "il contratto non dice che si rinnova automaticamente")
    iso = data_iso(scadenza) if scadenza else None
    if iso is None:
        return EsitoRinnovo(None, "manca la data di scadenza del periodo iniziale")
    inizio = date.fromisoformat(iso)
    if inizio > oggi:
        return EsitoRinnovo(inizio.isoformat(), f"scadenza del periodo iniziale ({inizio.isoformat()}), ancora futura")
    periodo = leggi_periodo(durata, cfg) if durata else None
    if periodo is None or (periodo.mesi == 0 and periodo.giorni == 0):
        return EsitoRinnovo(None, "la scadenza iniziale è passata e manca la durata del rinnovo (o non si legge)")
    for volte in range(1, cfg.rinnovo_max_periodi + 1):
        candidata = _aggiungi(inizio, periodo, volte)
        if candidata > oggi:
            return EsitoRinnovo(candidata.isoformat(), f"scadenza iniziale {inizio.isoformat()} più {volte} rinnovi da {durata}")
    return EsitoRinnovo(None, "troppi rinnovi dalla scadenza iniziale: controllare le date")
