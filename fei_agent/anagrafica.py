"""Anagrafica: valori che non stanno nei contratti e si ricavano senza il modello linguistico.

Qui c'è solo logica pura (nessun file, nessuna rete): l'elenco delle società del gruppo e il confronto
con la denominazione del fornitore. Chi chiama decide dove sta la fonte (cartella del caso) e come si
mostra. Un'eventuale ricerca online (Bloomberg, GLEIF, un connettore MCP) si collega dietro
`RicercaFornitore`, senza toccare il resto: oggi la fa l'analista a mano.
"""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Protocol

from fei_agent.config import CONFIG_FEI, ConfigFEI

RE_LEI = re.compile(r"[A-Z0-9]{18}[0-9]{2}")  # ISO 17442: 20 caratteri, ultime due cifre di controllo


class ErroreAnagrafica(ValueError):
    """Fonte non valida. Il messaggio è per l'utente."""


class ErroreRicerca(RuntimeError):
    """La ricerca online non è riuscita (rete, servizio, risposta illeggibile). Il messaggio non contiene dati del caso."""


@dataclass(frozen=True)
class EsitoRicerca:
    """Risultato di una ricerca online sul fornitore.

    `valori`: un valore per nome campo, SOLO se la denominazione corrisponde a una sola società.
    `candidati`: descrizioni delle società trovate quando sono più di una (ambiguo: nessun valore).
    `fonte`: nome della fonte, da mostrare accanto al valore.
    """

    fonte: str
    valori: dict[str, str] = field(default_factory=dict)
    candidati: tuple[str, ...] = ()
    registro: str = ""  # registro che ha emesso il numero di registrazione, se la fonte lo dice


class RicercaFornitore(Protocol):
    """Punto di collegamento per una ricerca automatica dei dati del fornitore (oggi: GLEIF per il LEI)."""

    def cerca(self, denominazione: str) -> EsitoRicerca:
        """Cerca il fornitore; solleva `ErroreRicerca` se il servizio non risponde."""
        ...


@dataclass(frozen=True)
class EsitoGruppo:
    """Relazione di gruppo calcolata: etichetta, riga dell'elenco (da 1) e voce trovata, se c'è."""

    etichetta: str
    riga: int | None
    voce: str | None


def normalizza_azienda(nome: str, cfg: ConfigFEI = CONFIG_FEI) -> str:
    """Denominazione confrontabile: senza accenti, punteggiatura e forme giuridiche (S.p.A., S.r.l., ...)."""
    testo = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().casefold()
    parole = re.sub(r"[^a-z0-9]+", " ", testo.replace(".", "")).split()
    # la forma giuridica si toglie solo in coda: "Se Costruzioni" non diventa "Costruzioni"
    while len(parole) > 1 and parole[-1] in cfg.forme_giuridiche:
        parole.pop()
    return " ".join(parole)


def leggi_elenco_gruppo(contenuto: bytes, cfg: ConfigFEI = CONFIG_FEI) -> list[str]:
    """Elenco delle società del gruppo: CSV o un nome per riga, si legge la prima colonna.

    Righe vuote saltate; una prima riga di intestazione (es. "Denominazione") viene scartata.
    """
    if len(contenuto) > cfg.elenco_gruppo_max_byte:
        raise ErroreAnagrafica("L'elenco del gruppo è troppo grande.")
    try:
        testo = contenuto.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ErroreAnagrafica("L'elenco del gruppo deve essere un file di testo (CSV) in UTF-8.") from None
    separatore = ";" if testo.count(";") > testo.count(",") else ","
    nomi: list[str] = []
    try:
        for riga in csv.reader(io.StringIO(testo), delimiter=separatore):
            nome = " ".join(riga[0].split()) if riga else ""
            if nome:
                nomi.append(nome)
    except csv.Error:
        raise ErroreAnagrafica("L'elenco del gruppo non è un CSV valido.") from None
    if nomi and normalizza_azienda(nomi[0], cfg) in cfg.elenco_gruppo_intestazioni:
        nomi = nomi[1:]
    if not nomi:
        raise ErroreAnagrafica("L'elenco del gruppo è vuoto.")
    if len(nomi) > cfg.elenco_gruppo_max_righe:
        raise ErroreAnagrafica("L'elenco del gruppo ha troppe righe.")
    return nomi


def relazione_gruppo(fornitore: str, elenco: list[str], cfg: ConfigFEI = CONFIG_FEI) -> EsitoGruppo:
    """Il fornitore è nell'elenco delle società del gruppo? Confronto esatto sulle denominazioni normalizzate."""
    cercato = normalizza_azienda(fornitore, cfg)
    for numero, voce in enumerate(elenco, start=1):
        if cercato and normalizza_azienda(voce, cfg) == cercato:
            return EsitoGruppo(cfg.etichetta_intragruppo, numero, voce)
    return EsitoGruppo(cfg.etichetta_fuori_gruppo, None, None)


def valida_valore_anagrafica(campo: str, valore: str, cfg: ConfigFEI = CONFIG_FEI) -> str:
    """Formato dei valori scritti a mano per i campi dell'anagrafica; restituisce il valore normalizzato."""
    pulito = " ".join(valore.split())
    if campo not in cfg.campi_anagrafica:
        return pulito
    if len(pulito) > cfg.valore_max_caratteri:
        raise ErroreAnagrafica("Il valore è troppo lungo.")
    if campo == "fornitore_lei":
        lei = pulito.replace(" ", "").upper()
        if not RE_LEI.fullmatch(lei):
            raise ErroreAnagrafica("Il LEI ha 20 caratteri (lettere e cifre, le ultime due sono cifre).")
        return lei
    if campo == "relazione_gruppo":
        ammesse = {cfg.etichetta_intragruppo, cfg.etichetta_fuori_gruppo, cfg.etichetta_ips}
        trovata = next((a for a in ammesse if a.casefold() == pulito.casefold()), None)
        if trovata is None:
            raise ErroreAnagrafica("La relazione di gruppo è una tra: " + ", ".join(sorted(ammesse)) + ".")
        return trovata
    return pulito
