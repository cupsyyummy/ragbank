"""Coerenza tra campi di famiglie diverse: regole fisse (in `ConfigFEI`), nessuna chiamata al modello.

Le regole SEGNALANO le incoerenze, non le correggono: valore, stato, citazioni e sicurezza dei campi già decisi
non cambiano mai. Un campo non deciso (non trovato, in conflitto) o con un valore che non si legge nel formato
atteso non partecipa al confronto. Una segnalazione non è un errore grave: serve all'analista per rivedere.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from fei_agent.config import CONFIG_FEI, ConfigFEI, RegolaCoerenza
from fei_agent.formati import data_iso, giorni
from fei_agent.schemi import Stato

Decisi = Mapping[str, str]  # nome del campo -> valore, solo per i campi decisi (fatto o inferenza)


@dataclass(frozen=True)
class Incoerenza:
    """Una regola violata e i campi coinvolti."""

    regola: str
    messaggio: str
    campi: tuple[str, ...]

    def segnalazione(self, cfg: ConfigFEI = CONFIG_FEI) -> str:
        """Codice della segnalazione sul campo."""
        return f"{cfg.prefisso_incoerenza}{self.regola}"

    def motivo(self) -> str:
        """Testo per l'analista ("da rivedere")."""
        return f"incoerenza tra campi: {self.messaggio} ({', '.join(self.campi)})"


def valori_decisi(voci: list[tuple[str, str, str | None]]) -> dict[str, str]:
    """Da (campo, stato, valore) tiene solo i campi con un valore deciso (fatto o inferenza)."""
    decisi = (Stato.FATTO.value, Stato.INFERENZA.value)
    return {campo: valore for campo, stato, valore in voci if stato in decisi and valore}


def controlla_coerenza(decisi: Decisi, cfg: ConfigFEI = CONFIG_FEI) -> list[Incoerenza]:
    """Le regole violate dai valori decisi, nell'ordine delle regole (risultato deterministico)."""
    trovate: list[Incoerenza] = []
    for regola in cfg.regole_coerenza:
        if not all(c in decisi for c in regola.campi):
            continue
        if _violata(regola, decisi, cfg):
            trovate.append(Incoerenza(regola.nome, regola.messaggio, regola.campi))
    return trovate


def _violata(regola: RegolaCoerenza, decisi: Decisi, cfg: ConfigFEI) -> bool:
    if regola.tipo == "data_non_dopo":
        prima, dopo = (_data(decisi[c]) for c in regola.campi)
        return prima is not None and dopo is not None and prima > dopo
    if regola.tipo == "giorni_entro_durata":
        trovato = giorni(decisi[regola.campi[0]], cfg)
        inizio, fine = _data(decisi[regola.campi[1]]), _data(decisi[regola.campi[2]])
        if trovato is None or inizio is None or fine is None or fine < inizio:
            return False  # dati non leggibili o date già incoerenti (lo dice l'altra regola): niente confronto
        return int(trovato[0]) > (fine - inizio).days
    if regola.tipo == "valori_incompatibili":
        primo, secondo = regola.campi
        return regola.valori[0] in _voci(decisi[primo], cfg) and regola.valori[1] in _voci(decisi[secondo], cfg)
    raise ValueError(f"tipo di regola sconosciuto: {regola.tipo}")


def _data(valore: str) -> date | None:
    iso = data_iso(valore)
    return date.fromisoformat(iso) if iso else None


def _voci(valore: str, cfg: ConfigFEI) -> set[str]:
    """Le voci del valore, con "si", "yes" e simili portati a "sì" (come in `risposte_si_no_positive`)."""
    voci = {v.strip().casefold() for v in valore.split(";") if v.strip()}
    return {"sì" if v in cfg.risposte_si_no_positive else v for v in voci}
