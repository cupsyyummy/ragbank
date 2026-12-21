"""Ricerca del LEI del fornitore su GLEIF (API pubblica, nessuna chiave, nessuna dipendenza nuova).

Si compila il LEI solo se la denominazione del fornitore corrisponde a UNA sola società (confronto sulle
denominazioni normalizzate, come per il gruppo). Più società con lo stesso nome: nessun valore, i candidati
vanno all'analista. Registrazione e autorità competente non si cercano qui: restano a mano.
La richiesta contiene solo la denominazione del fornitore (mai testi dei contratti né altri dati del caso).
"""

import http.client
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from fei_agent.anagrafica import RE_LEI, ErroreRicerca, EsitoRicerca, normalizza_azienda
from fei_agent.config import CONFIG_FEI, ConfigFEI

Scarica = Callable[[str], bytes]  # url -> corpo della risposta; sostituibile nei test


def _scarica_http(url: str, cfg: ConfigFEI) -> bytes:
    richiesta = urllib.request.Request(url, headers={"Accept": "application/vnd.api+json", "User-Agent": "fei-agent"})
    try:
        with urllib.request.urlopen(richiesta, timeout=cfg.gleif_timeout_s) as risposta:  # noqa: S310 (https fisso da config)
            corpo = risposta.read(cfg.gleif_max_byte_risposta + 1)
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as errore:
        raise ErroreRicerca(f"GLEIF non raggiungibile ({type(errore).__name__}).") from None
    if len(corpo) > cfg.gleif_max_byte_risposta:
        raise ErroreRicerca("Risposta di GLEIF troppo grande.")
    return corpo


class RicercaGleif:
    """Implementa `RicercaFornitore` con la ricerca testuale di GLEIF. Le risposte si ricordano per denominazione."""

    def __init__(self, cfg: ConfigFEI = CONFIG_FEI, scarica: Scarica | None = None) -> None:
        self._cfg = cfg
        self._scarica = scarica or (lambda url: _scarica_http(url, cfg))
        self._memoria: dict[str, EsitoRicerca] = {}
        self._blocco = threading.Lock()  # il server web è multi-thread

    def cerca(self, denominazione: str) -> EsitoRicerca:
        chiave = normalizza_azienda(denominazione, self._cfg)
        if not chiave:
            return EsitoRicerca(self._cfg.gleif_fonte)
        with self._blocco:
            if chiave not in self._memoria:
                self._memoria[chiave] = self._interroga(denominazione, chiave)
            return self._memoria[chiave]

    def _interroga(self, denominazione: str, chiave: str) -> EsitoRicerca:
        parametri = urllib.parse.urlencode({
            "filter[fulltext]": " ".join(denominazione.split()),
            "page[size]": self._cfg.gleif_max_risultati,
        })
        try:
            dati = json.loads(self._scarica(f"{self._cfg.gleif_url}?{parametri}"))
            record = dati["data"]
            corrispondenti: dict[str, str] = {}  # LEI -> descrizione, senza doppioni
            registrazioni: dict[str, tuple[str, str]] = {}  # LEI -> numero di registrazione (registeredAs), se GLEIF lo riporta
            for r in record:
                attributi: dict[str, Any] = r["attributes"]
                nome = attributi["entity"]["legalName"]["name"]
                lei = str(attributi["lei"]).upper()
                if RE_LEI.fullmatch(lei) and normalizza_azienda(nome, self._cfg) == chiave:  # LEI di formato errato: scartato
                    paese = (attributi["entity"].get("legalAddress") or {}).get("country") or "?"
                    corrispondenti[lei] = f"{lei} - {nome} ({paese})"
                    registrazione = " ".join(str(attributi["entity"].get("registeredAs") or "").split())
                    if registrazione and len(registrazione) <= self._cfg.valore_max_caratteri:  # valore esterno: stessi limiti dell'analista
                        registro = " ".join(str((attributi["entity"].get("registeredAt") or {}).get("id") or "").split())
                        registrazioni[lei] = (registrazione, registro[: self._cfg.fonte_max_caratteri] or self._cfg.gleif_registro_non_indicato)
        except (ValueError, KeyError, TypeError):
            raise ErroreRicerca("Risposta di GLEIF non leggibile.") from None
        if len(corrispondenti) == 1:
            lei = next(iter(corrispondenti))
            valori = {"fornitore_lei": lei}
            if lei in registrazioni:  # il numero dell'impresa; l'autorità di vigilanza NON è il registro: resta a mano
                valori["fornitore_registrazione"] = registrazioni[lei][0]
            registro = registrazioni[lei][1] if lei in registrazioni else ""
            return EsitoRicerca(self._cfg.gleif_fonte, valori, (corrispondenti[lei],), registro)
        return EsitoRicerca(self._cfg.gleif_fonte, {}, tuple(corrispondenti[k] for k in sorted(corrispondenti)))
