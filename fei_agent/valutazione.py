"""Confronto con i valori attesi (gold) e riepilogo AGGREGATO: mai testi dei contratti.

Gold: {"<caso>": {"<CAMPO>": {"stato": "fatto"|"non_trovato"|"conflitto", "valore": "...",
"alternative": ["...", "..."]}}}. Valori equivalenti contano come corretti ("Italy" = "Italia").
"""

import re
import unicodedata
from dataclasses import dataclass, field

from fei_agent.campi import Confronto, definizione
from fei_agent.formati import giorni, numero
from fei_agent.config import CONFIG_FEI, MESI, SINONIMI_MODELLI, SINONIMI_PAESI, ConfigFEI
from fei_agent.schemi import Campo, EsitoCaso, RisultatoCampo, Stato

NO = ("no", "false")

RE_DATA_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
RE_DATA = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})")
RE_DATA_TESTO = re.compile(r"(\d{1,2})°?\s+([a-zà]+)\s+(\d{4})")
RE_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
RE_PAROLA = re.compile(r"\w{2,}")


def normalizza_valore(campo: Campo, valore: str | None) -> frozenset[str]:
    """Insieme canonico dei valori di un campo, per confrontare valori equivalenti."""
    if not valore:
        return frozenset()
    testo = unicodedata.normalize("NFC", valore).casefold()
    tipo = definizione(campo).confronto
    if tipo is Confronto.SINO:
        parole = re.findall(r"\w+", testo)
        return frozenset({"sì"} if parole and parole[0] in CONFIG_FEI.risposte_si_no_positive else {"no"} if parole and parole[0] in NO else ())
    if tipo is Confronto.DATA:
        date = {f"{int(g):02d}/{int(m):02d}/{a}" for g, m, a in RE_DATA.findall(testo)}
        date |= {f"{int(g):02d}/{MESI[m]:02d}/{a}" for g, m, a in RE_DATA_TESTO.findall(testo) if m in MESI}
        date |= {f"{g}/{m}/{a}" for a, m, g in RE_DATA_ISO.findall(testo)}
        return frozenset(date)
    if tipo is Confronto.TELEFONI:
        numeri = (re.sub(r"\D", "", re.split(r"int\.|interno|ext", p)[0]) for p in re.split(r"[;,/]", testo))
        return frozenset(re.sub(r"^(0039|39)", "", n) for n in numeri if n)  # senza prefisso internazionale
    if tipo is Confronto.GIORNI:
        trovato = giorni(testo)
        return frozenset({trovato[0]} if trovato else ())  # "3 mesi" vale 90, non 3
    if tipo is Confronto.NUMERO:
        cifre = numero(testo)
        return frozenset({cifre} if cifre else ())
    if tipo is Confronto.OPZIONI:
        return frozenset(" ".join(o.split()).strip(" .") for o in re.split(r"[;\n]", testo) if o.strip())
    if tipo is Confronto.NOMI:  # "S.p.A." = "SpA": i punti non contano
        return frozenset(" ".join(p.replace(".", "").split()) for p in re.split(r"[;\n]", testo) if p.strip())
    if tipo is Confronto.EMAIL:
        return frozenset(RE_EMAIL.findall(testo))
    if tipo is Confronto.TESTO:
        return frozenset(RE_PAROLA.findall(testo))
    dizionario = SINONIMI_MODELLI if tipo is Confronto.MODELLI else SINONIMI_PAESI
    trovati: set[str] = set()
    for voce in re.split(r"[;,/\n]", testo):
        note = [c for k, c in dizionario.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", voce)]
        if note:
            trovati.update(note)
        elif (residuo := " ".join(re.sub(r"\(.*?\)", " ", voce).split())):
            trovati.add(residuo)  # valore sconosciuto: resta nell'insieme, mai ignorato in silenzio
    return frozenset(trovati)


def equivalenti(campo: Campo, a: str | None, b: str | None, cfg: ConfigFEI = CONFIG_FEI) -> bool:
    """Due valori dello stesso campo sono equivalenti. Le descrizioni valgono per somiglianza di parole."""
    x, y = normalizza_valore(campo, a), normalizza_valore(campo, b)
    if not x or not y:
        return False
    if definizione(campo).confronto is Confronto.TESTO:
        return len(x & y) / len(x | y) >= cfg.soglia_testo
    return x == y


def e_corretto(campo: Campo, atteso: dict[str, object], risultato: RisultatoCampo, cfg: ConfigFEI = CONFIG_FEI) -> bool:
    """Vero se stato e valore coincidono con l'atteso (fatto e inferenza valgono come "fatto")."""
    stato_atteso = str(atteso["stato"])
    if stato_atteso == "non_trovato":
        return risultato.stato is Stato.NON_TROVATO
    if stato_atteso == "conflitto":
        if risultato.stato is not Stato.CONFLITTO:
            return False
        previsti = [str(v) for v in atteso.get("alternative", [])]  # type: ignore[union-attr]
        residui = list(previsti)
        for alternativa in risultato.alternative:  # ogni alternativa deve corrispondere a un valore diverso
            trovato = next((p for p in residui if equivalenti(campo, alternativa.valore, p, cfg)), None)
            if trovato is None:
                return False
            residui.remove(trovato)
        return not residui
    if risultato.stato not in (Stato.FATTO, Stato.INFERENZA):
        return False
    return equivalenti(campo, risultato.valore, str(atteso.get("valore")), cfg)


@dataclass
class Riepilogo:
    """Risultati aggregati di un gruppo di casi."""

    casi: int = 0
    campi: int = 0
    corretti: int = 0
    per_campo: dict[str, list[int]] = field(default_factory=dict)  # campo -> [corretti, totali]
    per_caso: dict[str, int] = field(default_factory=dict)  # caso -> corretti
    token_ingresso: int = 0
    token_uscita: int = 0
    chiamate: int = 0
    ricerche_agentiche: int = 0
    senza_citazione: int = 0  # segnalazioni del revisore (solo conteggi)
    segnalazioni: dict[str, int] = field(default_factory=dict)
    errori_gravi: int = 0  # "no" o valore inventato dove l'atteso era non trovato

    def esito(self, cfg: ConfigFEI = CONFIG_FEI) -> str:
        """Esito rispetto alla soglia (calibrata su 30 valori: 5 campi x 6 contratti)."""
        if self.campi == 0:
            return "NESSUN DATO"
        soglia = round(cfg.soglia_corretti * self.campi / cfg.campi_riferimento_soglia)
        return "SOPRA SOGLIA" if self.corretti >= soglia else "SOTTO SOGLIA"

    def testo(self, cfg: ConfigFEI = CONFIG_FEI, verdetto: bool = True) -> str:
        """Riepilogo stampabile: solo numeri e nomi di campo."""
        righe = [
            f"Casi: {self.casi}  Campi: {self.campi}  Corretti: {self.corretti}"
            + (f"  -> {self.esito(cfg)}" if verdetto else ""),
            "Per campo: " + ", ".join(f"{c} {v[0]}/{v[1]}" for c, v in sorted(self.per_campo.items())),
            "Per caso: " + ", ".join(f"{c}={n}" for c, n in sorted(self.per_caso.items())),
            f"Errori gravi (valore dove atteso 'non trovato'): {self.errori_gravi}",
            f"Segnalazioni del revisore: {dict(sorted(self.segnalazioni.items()))}",
            f"Costo: {self.token_ingresso} token in ingresso, {self.token_uscita} in uscita, "
            f"{self.chiamate} chiamate, {self.ricerche_agentiche} ricerche agentiche; per caso in media "
            f"{(self.token_ingresso + self.token_uscita) // max(self.casi, 1)} token",
        ]
        return "\n".join(righe)


def valuta(esiti: dict[str, EsitoCaso], gold: dict[str, dict[str, dict[str, object]]]) -> Riepilogo:
    """Confronta gli esiti (chiave = caso) con il gold. Un caso senza gold è un errore esplicito."""
    r = Riepilogo()
    for caso, esito in sorted(esiti.items()):
        atteso_caso = gold[caso]
        r.casi += 1
        r.per_caso[caso] = 0
        r.token_ingresso += esito.costi.token_ingresso
        r.token_uscita += esito.costi.token_uscita
        r.chiamate += esito.costi.chiamate
        r.ricerche_agentiche += esito.costi.ricerche_agentiche
        for risultato in esito.campi:
            atteso = atteso_caso[risultato.campo.value]
            ok = e_corretto(risultato.campo, atteso, risultato)
            r.campi += 1
            r.corretti += ok
            r.per_caso[caso] += ok
            voce = r.per_campo.setdefault(risultato.campo.value, [0, 0])
            voce[0] += ok
            voce[1] += 1
            if atteso["stato"] == "non_trovato" and risultato.stato is not Stato.NON_TROVATO:
                r.errori_gravi += 1
            for segnalazione in risultato.segnalazioni:
                r.segnalazioni[segnalazione] = r.segnalazioni.get(segnalazione, 0) + 1
    return r
