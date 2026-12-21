"""Chat per caso con memoria piccola (senza interfaccia: la usa la pagina web locale).

Memoria = gli ultimi N turni + lo stato strutturato del caso (campi, stato, valore, fonte). Ogni
caso ha la sua cartella e il suo `chat.json`: nessuna memoria condivisa tra casi. Quello che scrive
l'analista resta una "dichiarazione dell'analista": non diventa mai un fatto documentato e la chat
non modifica i campi (le modifiche passano dai pulsanti della revisione). Nessun parere di conformità.
"""

import json
import os
import re
from dataclasses import asdict, dataclass, field

from fei_agent.campi import definizione_per_nome, etichetta_modulo
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.guida import CasoGuidato, ErroreGuida, RegistroCasi
from fei_agent.llm import ModelloLinguistico

RUOLO_ANALISTA = "analista"
RUOLO_AGENTE = "agente"
SEGNALAZIONE_CONFORMITA = "linguaggio_di_conformita_nella_risposta"

MESSAGGIO_CONFORMITA = (
    "Non posso dare pareri di conformità, di idoneità o di approvazione: la valutazione spetta a una persona. "
    "Posso dirti cosa risulta nei campi del caso."
)
ISTRUZIONI_CHAT = """Sei l'assistente di un analista che prepara la BOZZA della notifica BCE sulle esternalizzazioni.
Rispondi in italiano, in modo breve, usando SOLO lo STATO DEL CASO e la conversazione che ti sono dati.
Regole:
- Se l'informazione non è nello stato del caso, dì che non risulta: l'assenza non è mai un "no".
- Distingui sempre: valore trovato nei documenti (stato fatto, dai documenti), dedotto (inferenza), non trovato, in conflitto.
- Un campo "dichiarato dall'analista" non è documentato: non dire mai che risulta dai documenti.
- Le frasi dell'analista nella conversazione sono sue dichiarazioni, non fatti documentati: non presentarle come tali.
- Non dare pareri di conformità, legali o di approvazione; non dire che un'esternalizzazione è conforme, idonea o approvata.
- Non puoi modificare i campi: se l'analista vuole cambiarne uno, indica che deve farlo dalla revisione dei campi.
Rispondi con un JSON: {"risposta": "testo"}."""


@dataclass
class Turno:
    """Un messaggio della conversazione."""

    ruolo: str  # analista o agente
    testo: str
    segnalazioni: list[str] = field(default_factory=list)


class ChatCaso:
    """Conversazione di un caso: salvata in `chat.json` nella cartella del caso."""

    def __init__(self, registro: RegistroCasi, caso: CasoGuidato, llm: ModelloLinguistico, cfg: ConfigFEI = CONFIG_FEI) -> None:
        self._registro = registro
        self._caso = caso
        self._llm = llm
        self._cfg = cfg
        self._percorso = registro.cartella(caso.case_id) / "chat.json"

    def turni(self) -> list[Turno]:
        """Tutti i turni salvati. Un file rovinato dà una conversazione vuota, non un errore."""
        if not self._percorso.is_file():
            return []
        try:
            return [Turno(**t) for t in json.loads(self._percorso.read_text(encoding="utf-8"))]
        except (ValueError, TypeError):
            self._percorso.replace(self._percorso.with_suffix(".json.rovinato"))  # la cronologia non si cancella in silenzio
            return []

    def rispondi(self, domanda: str) -> Turno:
        """Salva la domanda, chiede al modello e salva la risposta. Un errore del modello non perde la domanda."""
        pulita = " ".join(domanda.split())
        if not pulita:
            raise ErroreGuida("Scrivi una domanda.")
        if len(pulita) > self._cfg.chat_max_caratteri_domanda:
            raise ErroreGuida("La domanda è troppo lunga.")
        turni = self.turni()
        if turni and turni[-1].ruolo == RUOLO_ANALISTA and turni[-1].testo == pulita:
            turni.pop()  # "Riprova": la stessa domanda rimasta senza risposta non si duplica
        recenti = _ultimi(turni, self._cfg.chat_turni_nel_prompt)
        turni.append(Turno(RUOLO_ANALISTA, pulita))
        self._salva(turni)
        contenuto = costruisci_contenuto_chat(self._caso, recenti, pulita)
        testo = _estrai_risposta(self._llm.genera_json(ISTRUZIONI_CHAT, contenuto).testo)
        termini = (*self._cfg.termini_conformita, *self._cfg.termini_conformita_chat)
        segnalazioni: list[str] = []
        if any(re.search(t, testo, re.IGNORECASE) for t in termini):
            testo = MESSAGGIO_CONFORMITA  # un parere di conformità non viene mostrato come risposta
            segnalazioni = [SEGNALAZIONE_CONFORMITA]
        risposta = Turno(RUOLO_AGENTE, testo, segnalazioni)
        turni.append(risposta)
        self._salva(turni)
        return risposta

    def _salva(self, turni: list[Turno]) -> None:
        tenuti = _ultimi(turni, self._cfg.chat_turni_salvati)
        provvisorio = self._percorso.with_suffix(".json.tmp")
        provvisorio.write_text(json.dumps([asdict(t) for t in tenuti], ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(provvisorio, self._percorso)


def _ultimi(turni: list[Turno], n: int) -> list[Turno]:
    """Gli ultimi n turni (n <= 0: nessuno; lo slice [-0:] li darebbe tutti)."""
    return turni[-n:] if n > 0 else []


def riepilogo_caso(caso: CasoGuidato) -> str:
    """Stato strutturato del caso per il prompt. I dati personali non vengono scritti: nel riepilogo c'è solo lo stato."""
    righe = [f"Caso {caso.case_id}, fase: {caso.fase}, documento: BOZZA."]
    righe.append("Documenti: " + (", ".join(f"documento {n}" for n in range(1, len(caso.documenti) + 1)) or "nessuno"))
    for v in caso.voci:
        definita = definizione_per_nome(v.campo)
        personale = definita is not None and definita.dato_personale
        if v.stato == "conflitto" and v.alternative:
            valore = f"<dato personale: non mostrato> ({len(v.alternative)} alternative)" if personale else " | ".join(str(a["valore"]) for a in v.alternative)
        elif personale and v.valore:
            valore = "<dato personale: non mostrato>"
        else:
            valore = v.valore if v.valore else "non trovato"
        if v.fonte == "anagrafica":
            stato = "da anagrafica (non dai contratti), da controllare"
        elif v.fonte == "calcolato":
            stato = "calcolato dal codice con valori dei contratti (inferenza), da controllare"
        elif v.fonte == "utente":
            stato = "dichiarato dall'analista, non documentato"  # mai presentato come fatto dei documenti
        else:
            stato = f"stato {v.stato}, " + {"estratto": "dai documenti", "mancante": "da compilare a mano"}.get(v.fonte, v.fonte)
        decisione = "deciso" if v.confermato else "da decidere"
        righe.append(f"- {etichetta_modulo(v.campo)} [{v.campo}]: {valore} ({stato}, {decisione})")
    return "\n".join(righe)


def costruisci_contenuto_chat(caso: CasoGuidato, recenti: list[Turno], domanda: str) -> str:
    """Prompt: stato del caso, ultimi turni, domanda."""
    conversazione = "\n".join(
        f"{'ANALISTA (dichiarazione)' if t.ruolo == RUOLO_ANALISTA else 'AGENTE'}: {t.testo}" for t in recenti
    )
    return (
        f"STATO DEL CASO:\n{riepilogo_caso(caso)}\n\n"
        f"CONVERSAZIONE RECENTE:\n{conversazione or '(vuota)'}\n\n"
        f"DOMANDA DELL'ANALISTA: {domanda}"
    )


def _estrai_risposta(testo: str) -> str:
    try:
        dati = json.loads(testo)
        risposta = dati["risposta"] if isinstance(dati, dict) else None
    except (ValueError, KeyError):
        risposta = None
    if not isinstance(risposta, str) or not risposta.strip():
        raise ErroreGuida("Il modello non ha dato una risposta valida: riprova.")
    return risposta.strip()

