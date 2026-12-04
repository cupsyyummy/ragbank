"""Esclusione dei blocchi di indice del documento."""

import re
from collections.abc import Sequence

from core.chunking.righe import RE_NUMERO_SOLO
from core.config import ConfigChunking
from core.schemi import RigaNormalizzata

RE_VOCE_INDICE = re.compile(r"(?:\.{3,}|…+|(?:\.\s){3,})\s*(\d{1,4})$")
RE_TITOLO_INDICE = re.compile(r"^(?:indice|sommario)(?:\s+\w+)?$", re.IGNORECASE)


def rimuovi_blocchi_indice(
    righe: Sequence[RigaNormalizzata], cfg: ConfigChunking, numero_pagine: int
) -> list[RigaNormalizzata]:
    """Toglie i gruppi di voci di indice, distinguendoli dagli importi con puntini."""
    da_togliere: set[int] = set()
    for voci in _gruppi_di_voci(righe, cfg):
        if len(voci) < cfg.min_righe_indice:
            continue
        inizio = _inizio_con_numeri(righe, voci[0])
        ha_titolo = inizio > 0 and bool(RE_TITOLO_INDICE.match(righe[inizio - 1].testo))
        if ha_titolo or _pagine_plausibili(righe, voci, numero_pagine, cfg):
            da_togliere.update(range(inizio - int(ha_titolo), voci[-1] + 1))
    return [riga for i, riga in enumerate(righe) if i not in da_togliere]


def _inizio_con_numeri(righe: Sequence[RigaNormalizzata], prima_voce: int) -> int:
    """Risale oltre il numero scritto su riga propria prima della prima voce."""
    inizio = prima_voce
    while inizio > 0 and RE_NUMERO_SOLO.match(righe[inizio - 1].testo):
        inizio -= 1
    return inizio


def _gruppi_di_voci(righe: Sequence[RigaNormalizzata], cfg: ConfigChunking) -> list[list[int]]:
    """Raggruppa gli indici delle voci vicine."""
    gruppi: list[list[int]] = []
    for i, riga in enumerate(righe):
        if _numero_voce(riga, cfg) is None:
            continue
        if gruppi and i - gruppi[-1][-1] <= cfg.max_righe_interruzione_indice + 1:
            gruppi[-1].append(i)
        else:
            gruppi.append([i])
    return gruppi


def _pagine_plausibili(
    righe: Sequence[RigaNormalizzata],
    voci: Sequence[int],
    numero_pagine: int,
    cfg: ConfigChunking,
) -> bool:
    """Senza titolo, i numeri devono essere pagine esistenti in ordine non decrescente."""
    numeri = [_numero_voce(righe[i], cfg) or 0 for i in voci]
    crescenti = all(a <= b for a, b in zip(numeri, numeri[1:]))
    return crescenti and numeri[-1] <= numero_pagine


def _numero_voce(riga: RigaNormalizzata, cfg: ConfigChunking) -> int | None:
    """Numero di pagina della voce; cerca solo in coda per restare lineare."""
    corrispondenza = RE_VOCE_INDICE.search(riga.testo[-cfg.coda_voce_indice :])
    return int(corrispondenza.group(1)) if corrispondenza else None
