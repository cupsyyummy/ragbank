"""Rimozione di intestazioni, piè di pagina e numeri di pagina isolati."""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Sequence

from core.chunking.geometria import spazio_verticale, stessa_altezza
from core.chunking.paragrafi import calcola_norma, chiude_frase
from core.chunking.righe import RE_CASELLA, RE_ELENCO, e_maiuscola
from core.config import ConfigChunking
from core.schemi import PaginaNormalizzata, RigaNormalizzata

RE_PAGINA_DI = re.compile(r"^pag(?:ina|\.)?\s*\d+\s*(?:di|/)\s*\d+$", re.IGNORECASE)
RE_NUMERO_ISOLATO = re.compile(r"^\d{1,4}$")
RE_NUMERAZIONE = re.compile(r"^(?:art(?:icolo)?\.?\s*)?\d+(?:\.\d+)*[.)]?(?:\s|$)", re.IGNORECASE)

ChiaveRipetuta = tuple[str, str]
Occorrenza = tuple[int, str]


def rimuovi_intestazioni(
    pagine: Sequence[PaginaNormalizzata], cfg: ConfigChunking
) -> list[RigaNormalizzata]:
    """Restituisce le righe del documento, in ordine, senza intestazioni e piè di pagina."""
    ripetute = _chiavi_ripetute(pagine, cfg)
    per_pagina = [(p.pageNumber, _senza_ripetute(p, ripetute, cfg)) for p in pagine]
    scarto = _scarto_numerazione(per_pagina, cfg)
    risultato: list[RigaNormalizzata] = []
    for numero, righe in per_pagina:
        if _e_numero_finale(righe, numero, scarto, cfg):
            righe = righe[:-1]
        risultato.extend(righe)
    return risultato


def _senza_ripetute(
    pagina: PaginaNormalizzata, ripetute: set[ChiaveRipetuta], cfg: ConfigChunking
) -> list[RigaNormalizzata]:
    """Toglie "Pagina N di M" e le righe ripetute nella stessa fascia."""
    protette = _indici_protetti(pagina.righe, cfg)
    tenute: list[RigaNormalizzata] = []
    for i, riga in enumerate(pagina.righe):
        if RE_PAGINA_DI.match(riga.testo):
            continue
        fascia = _fascia(pagina.righe, i, cfg)
        ripetuta = fascia is not None and (fascia, _chiave(riga.testo)) in ripetute
        if ripetuta and i not in protette:
            continue
        tenute.append(riga)
    return tenute


def _indici_protetti(righe: Sequence[RigaNormalizzata], cfg: ConfigChunking) -> set[int]:
    """Indici delle righe che non possono essere intestazioni."""
    norma = calcola_norma(righe)
    return {i for i in range(len(righe)) if _protetta(righe, i, norma, cfg)}


def _protetta(
    righe: Sequence[RigaNormalizzata], i: int, norma: float, cfg: ConfigChunking
) -> bool:
    """Titoli numerati, caselle, voci, etichette e valori non sono mai intestazioni."""
    testo = righe[i].testo
    if testo.startswith(":") or any(
        schema.match(testo) for schema in (RE_NUMERAZIONE, RE_CASELLA, RE_ELENCO)
    ):
        return True
    return _precede_valore(righe, i, norma, cfg)


def _precede_valore(
    righe: Sequence[RigaNormalizzata], i: int, norma: float, cfg: ConfigChunking
) -> bool:
    """Vero se dalla riga parte un'etichetta, anche su più righe contigue."""
    soglia = max(norma * cfg.fattore_spazio_verticale, cfg.spazio_verticale_min)
    limite = min(i + cfg.max_righe_etichetta + 1, len(righe))
    for j in range(i + 1, limite):
        if righe[j].testo.startswith(":"):
            return True
        spazio = spazio_verticale(righe[j - 1], righe[j])
        staccata = spazio is not None and spazio > soglia
        if staccata or not e_maiuscola(righe[j].testo, cfg.min_lettere_etichetta):
            return False
    return False


def _chiavi_ripetute(
    pagine: Sequence[PaginaNormalizzata], cfg: ConfigChunking
) -> set[ChiaveRipetuta]:
    """Trova i testi ripetuti tra le pagine nella stessa fascia."""
    if len(pagine) < 2:
        return set()
    occorrenze: dict[ChiaveRipetuta, dict[int, str]] = defaultdict(dict)
    for pagina in pagine:
        protette = _indici_protetti(pagina.righe, cfg)
        for i, riga in enumerate(pagina.righe):
            fascia = _fascia(pagina.righe, i, cfg)
            if fascia is not None and i not in protette:
                occorrenze[(fascia, _chiave(riga.testo))].setdefault(pagina.pageNumber, riga.testo)
    soglia = max(
        cfg.min_ripetizioni_intestazione,
        math.ceil(cfg.quota_ripetizione_intestazione * len(pagine)),
    )
    return {
        chiave
        for chiave, per_pagina in occorrenze.items()
        if _ripetizione_valida(sorted(per_pagina.items()), soglia, cfg)
    }


def _ripetizione_valida(
    occorrenze: Sequence[Occorrenza], soglia: int, cfg: ConfigChunking
) -> bool:
    """Testo identico, oppure una sola cifra variabile che segue il numero di pagina."""
    if len(occorrenze) < soglia:
        return False
    if len({testo for _, testo in occorrenze}) == 1:
        return True
    return len(occorrenze) >= cfg.min_ripetizioni_cifre_variabili and _cifra_segue_pagina(
        occorrenze, cfg
    )


def _cifra_segue_pagina(occorrenze: Sequence[Occorrenza], cfg: ConfigChunking) -> bool:
    """Vero se varia un solo numero e la differenza dalla pagina è costante."""
    numeri = [re.findall(r"\d+", testo) for _, testo in occorrenze]
    if len({len(voce) for voce in numeri}) != 1:  # un "#" letterale pareggia la chiave
        return False
    variabili = [
        posizione
        for posizione in range(len(numeri[0]))
        if len({voce[posizione] for voce in numeri}) > 1
    ]
    if len(variabili) != 1:
        return False
    valori = [voce[variabili[0]] for voce in numeri]
    if any(len(valore) > cfg.max_cifre_confrontabili for valore in valori):
        return False
    scarti = {int(valore) - pagina for valore, (pagina, _) in zip(valori, occorrenze)}
    return len(scarti) == 1


def _scarto_numerazione(
    per_pagina: Sequence[tuple[int, list[RigaNormalizzata]]], cfg: ConfigChunking
) -> int | None:
    """Differenza costante tra numero stampato a fine pagina e numero di pagina."""
    scarti = Counter(
        int(righe[-1].testo) - numero
        for numero, righe in per_pagina
        if _puo_essere_numero_pagina(righe, cfg)
    )
    if not scarti:
        return None
    migliore = min(scarti, key=lambda scarto: (-scarti[scarto], scarto))
    return migliore if scarti[migliore] >= cfg.min_ripetizioni_intestazione else None


def _puo_essere_numero_pagina(righe: Sequence[RigaNormalizzata], cfg: ConfigChunking) -> bool:
    """Numero isolato in ultima riga, in fascia bassa e senza celle accanto."""
    if not righe or not RE_NUMERO_ISOLATO.match(righe[-1].testo):
        return False
    ultima = righe[-1]
    if ultima.top is not None and ultima.top < cfg.fascia_bassa:
        return False
    return len(righe) < 2 or not stessa_altezza(righe[-2], ultima, cfg.tolleranza_top_tabella)


def _e_numero_finale(
    righe: Sequence[RigaNormalizzata], numero_pagina: int, scarto: int | None, cfg: ConfigChunking
) -> bool:
    """Vero se segue una progressione tra pagine, o coincide con la pagina ed è isolato."""
    if not _puo_essere_numero_pagina(righe, cfg):
        return False
    valore = int(righe[-1].testo)
    if scarto is not None and valore - numero_pagina == scarto:
        return True
    return valore == numero_pagina and not _e_valore_della_riga_sopra(righe, cfg)


def _e_valore_della_riga_sopra(righe: Sequence[RigaNormalizzata], cfg: ConfigChunking) -> bool:
    """Vero se la riga precedente è vicina e non chiude una frase, come "Numero rate"."""
    if len(righe) < 2:
        return False
    spazio = spazio_verticale(righe[-2], righe[-1])
    soglia = max(calcola_norma(righe) * cfg.fattore_spazio_verticale, cfg.spazio_verticale_min)
    vicina = spazio is None or spazio <= soglia
    return vicina and not chiude_frase(righe[-2].testo, cfg)


def _fascia(righe: Sequence[RigaNormalizzata], i: int, cfg: ConfigChunking) -> str | None:
    """Fascia della riga; senza coordinate valgono la prima e l'ultima riga della pagina."""
    riga = righe[i]
    if riga.top is None:
        if i == 0:
            return "alta"
        return "bassa" if i == len(righe) - 1 else None
    if riga.top <= cfg.fascia_alta:
        return "alta"
    if riga.top >= cfg.fascia_bassa:
        return "bassa"
    return None


def _chiave(testo: str) -> str:
    """Forma confrontabile di una riga: minuscole, spazi compatti, cifre sostituite."""
    return re.sub(r"\d+", "#", " ".join(testo.casefold().split()))
