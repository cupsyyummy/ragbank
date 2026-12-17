"""Formati dei valori del modulo BCE: normalizzazione in codice (date AAAA-MM-GG, giorni, importi).

Il modello scrive il valore come lo legge nel testo; qui il codice lo porta nel formato del modulo, in modo
deterministico. Se non è possibile, restituisce None e il revisore segnala il valore da rivedere.
"""

import re
from decimal import Decimal, InvalidOperation

from fei_agent.config import CONFIG_FEI, MESI, ConfigFEI

RE_DATA_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
RE_DATA = re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?!\d)")
RE_DATA_TESTO = re.compile(r"(?<!\d)(\d{1,2})°?\s+([a-zà]+)\s+(\d{4})")
RE_NUMERO = re.compile(r"\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")
RE_QUANTITA_UNITA = re.compile(r"(\d+)\s*([a-zà]+)")


def data_iso(testo: str) -> str | None:
    """La data scritta nel testo come AAAA-MM-GG; None se non c'è una sola data valida."""
    t = testo.casefold()
    trovate = {f"{a}-{m}-{g}" for a, m, g in RE_DATA_ISO.findall(t)}
    trovate |= {f"{a}-{int(m):02d}-{int(g):02d}" for g, m, a in RE_DATA.findall(t)}
    trovate |= {f"{a}-{MESI[m]:02d}-{int(g):02d}" for g, m, a in RE_DATA_TESTO.findall(t) if m in MESI}
    valide = {d for d in trovate if _valida(d)}
    return next(iter(valide)) if len(valide) == 1 and len(valide) == len(trovate) else None


def _valida(iso: str) -> bool:
    anno, mese, giorno = (int(x) for x in iso.split("-"))
    return 1 <= mese <= 12 and 1 <= giorno <= 31


def numero(testo: str) -> str | None:
    """Il primo numero del testo come cifre normalizzate ("125.000,00 EUR" -> "125000"); None se non c'è."""
    trovato = RE_NUMERO.search(testo)
    if not trovato:
        return None
    grezzo = trovato.group()
    if re.fullmatch(r"\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?", grezzo):
        grezzo = re.sub(r"[.\s]", "", grezzo)  # separatori delle migliaia
    grezzo = grezzo.replace(",", ".")
    try:
        valore = Decimal(grezzo)
    except InvalidOperation:
        return None
    return format(valore.normalize(), "f")


def giorni(testo: str, cfg: ConfigFEI = CONFIG_FEI) -> tuple[str, bool] | None:
    """Giorni di un preavviso: (numero, convertito). "90" -> ("90", False); "3 mesi" -> ("90", True)."""
    pulito = testo.strip().casefold()
    if re.fullmatch(r"\d+", pulito):
        return pulito, False
    trovato = RE_QUANTITA_UNITA.search(pulito)
    if not trovato:
        return None
    quantita, unita = int(trovato.group(1)), trovato.group(2)
    fattore = next((f for radice, f in cfg.giorni_per_unita.items() if unita.startswith(radice)), None)
    if fattore is None:
        return None
    return str(quantita * fattore), fattore != 1
