"""Misure geometriche tra righe visive."""

from core.schemi import RigaNormalizzata


def spazio_verticale(prima: RigaNormalizzata, seconda: RigaNormalizzata) -> float | None:
    """Spazio verticale tra due righe della stessa pagina, se misurabile."""
    if prima.pagina != seconda.pagina or prima.top is None or seconda.top is None:
        return None
    return seconda.top - (prima.top + (prima.height or 0.0))


def stessa_altezza(
    prima: RigaNormalizzata, riga: RigaNormalizzata, tolleranza: float
) -> bool:
    """Vero se le due righe stanno sulla stessa linea della stessa pagina."""
    if prima.top is None or riga.top is None or prima.pagina != riga.pagina:
        return False
    return abs(prima.top - riga.top) <= tolleranza
