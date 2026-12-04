"""Riconoscimento del layout: testo a clausole o modulo etichetta-valore."""

from collections.abc import Sequence

from core.chunking.tipi import Blocco, TipoBlocco
from core.config import ConfigChunking
from core.schemi import Layout


def layout_di(blocchi: Sequence[Blocco], cfg: ConfigChunking) -> Layout:
    """È un modulo se la quota di coppie etichetta-valore raggiunge la soglia."""
    if not blocchi:
        return Layout.CLAUSOLE
    coppie = sum(1 for blocco in blocchi if blocco.tipo is TipoBlocco.COPPIA)
    return Layout.MODULO if coppie / len(blocchi) >= cfg.min_quota_etichette else Layout.CLAUSOLE
