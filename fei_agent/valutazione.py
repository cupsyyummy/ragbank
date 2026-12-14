"""Confronto con i valori attesi (gold) e riepilogo AGGREGATO: mai testi dei contratti.

Gold: {"<caso>": {"<CAMPO>": {"stato": "fatto"|"non_trovato"|"conflitto", "valore": "...",
"alternative": ["...", "..."]}}}. Valori equivalenti contano come corretti ("Italy" = "Italia").
"""

import re
from dataclasses import dataclass, field

from fei_agent.config import CONFIG_FEI, SINONIMI_MODELLI, SINONIMI_PAESI, ConfigFEI
from fei_agent.schemi import CampoCloud, EsitoCaso, RisultatoCampo, Stato

SI = ("sì", "si", "yes", "true")
NO = ("no", "false")


def normalizza_valore(campo: CampoCloud, valore: str | None) -> frozenset[str]:
    """Insieme canonico dei valori di un campo, per confrontare valori equivalenti."""
    if not valore:
        return frozenset()
    testo = valore.casefold()
    if campo is CampoCloud.SENSITIVE_DATA_TRANSFER:
        parole = re.findall(r"\w+", testo)
        return frozenset({"sì"} if parole and parole[0] in SI else {"no"} if parole and parole[0] in NO else ())
    dizionario = SINONIMI_MODELLI if campo in (CampoCloud.CLOUD_SERVICE_MODELS, CampoCloud.CLOUD_DEPLOYMENT_MODELS) else SINONIMI_PAESI
    trovati: set[str] = set()
    for voce in re.split(r"[;,/\n]", testo):
        note = [c for k, c in dizionario.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", voce)]
        if note:
            trovati.update(note)
        elif (residuo := " ".join(re.sub(r"\(.*?\)", " ", voce).split())):
            trovati.add(residuo)  # valore sconosciuto: resta nell'insieme, mai ignorato in silenzio
    return frozenset(trovati)


def e_corretto(campo: CampoCloud, atteso: dict[str, object], risultato: RisultatoCampo) -> bool:
    """Vero se stato e valore coincidono con l'atteso (fatto e inferenza valgono come "fatto")."""
    stato_atteso = str(atteso["stato"])
    if stato_atteso == "non_trovato":
        return risultato.stato is Stato.NON_TROVATO
    if stato_atteso == "conflitto":
        if risultato.stato is not Stato.CONFLITTO:
            return False
        trovati = frozenset().union(*(normalizza_valore(campo, a.valore) for a in risultato.alternative))
        previsti = frozenset().union(*(normalizza_valore(campo, str(v)) for v in atteso.get("alternative", [])))  # type: ignore[union-attr]
        return trovati == previsti and len(risultato.alternative) == len(atteso.get("alternative", []))  # type: ignore[arg-type]
    if risultato.stato not in (Stato.FATTO, Stato.INFERENZA):
        return False
    previsto = normalizza_valore(campo, str(atteso.get("valore")))
    return bool(previsto) and normalizza_valore(campo, risultato.valore) == previsto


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

    def testo(self, cfg: ConfigFEI = CONFIG_FEI) -> str:
        """Riepilogo stampabile: solo numeri e nomi di campo."""
        righe = [
            f"Casi: {self.casi}  Campi: {self.campi}  Corretti: {self.corretti}  -> {self.esito(cfg)}",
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
