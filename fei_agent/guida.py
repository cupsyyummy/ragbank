"""Guida alla creazione di un caso FEI: logica a fasi, senza interfaccia (terminale, chat o web).

Fasi: documenti -> revisione campo per campo -> bozza. Il caso ha un nome unico assegnato da noi
(FEI-0001, FEI-0002... più l'etichetta del cliente). L'utente conferma, corregge o lascia "non
trovato" ogni campo; scegliere tra fonti in conflitto tocca a lui. Il risultato è sempre una BOZZA:
nessuna approvazione, nessun giudizio di conformità. Ogni caso vive in una cartella sua.
"""

import json
import os
import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any

from core.embedding import Embedder
from fei_agent.anagrafica import (
    ErroreAnagrafica, RicercaFornitore, leggi_elenco_gruppo, relazione_gruppo, valida_valore_anagrafica,
)
from fei_agent.campi import DEFINIZIONI_TUTTE, Confronto, DefinizioneCampo, definizione_per_nome
from fei_agent.coerenza import controlla_coerenza, valori_decisi
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.llm import ModelloLinguistico
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.revisore import risultato_non_nei_contratti
from fei_agent.rinnovo import calcola_rinnovo
from fei_agent.schemi import NON_TROVATO, CampoContratto, CampoParti, EsitoCaso, RisultatoCampo, Stato

_NESSUNA = type("NessunaDefinizione", (), {"non_nei_contratti": False})()
STATO_DOCUMENTO = "BOZZA"  # mai approvato: nemmeno un file modificato a mano lo cambia

NOME_ELENCO_GRUPPO = "elenco_gruppo.csv"  # nella cartella del caso

RE_NOME_CASO = re.compile(r"FEI-(\d{4})", re.ASCII)


class ErroreGuida(ValueError):
    """Operazione non permessa nella fase corrente o valore non valido. Il messaggio è per l'utente."""


class Fase(StrEnum):
    """Fase del caso."""

    DOCUMENTI = "documenti"
    REVISIONE = "revisione"
    BOZZA = "bozza"


class Fonte(StrEnum):
    """Da dove viene il valore di un campo."""

    ESTRATTO = "estratto"  # trovato nei documenti
    UTENTE = "utente"  # scritto o scelto dall'utente
    ANAGRAFICA = "anagrafica"  # non dai contratti: elenco del gruppo o valore predefinito (vedi `fonte_dettaglio`)
    CALCOLATO = "calcolato"  # calcolato dal codice con valori letti nei contratti (vedi `fonte_dettaglio`)
    MANCANTE = "mancante"  # l'utente lo lascia "non trovato": lo compila a mano fuori da qui


@dataclass
class VoceCampo:
    """Stato di un campo durante la guida."""

    campo: str
    stato: str  # fatto, inferenza, non_trovato, conflitto
    valore: str | None
    citazioni: list[dict[str, str]] = field(default_factory=list)
    alternative: list[dict[str, Any]] = field(default_factory=list)
    segnalazioni: list[str] = field(default_factory=list)
    fonte: str = Fonte.ESTRATTO.value
    fonte_dettaglio: str = ""  # da dove viene il valore se non sta nei documenti (elenco, valore predefinito, fonte indicata)
    confermato: bool = False
    confidenza: str = ""  # alta/media/bassa secondo l'agente
    richiede_revisione: bool = True
    motivi_revisione: list[str] = field(default_factory=list)


@dataclass
class CasoGuidato:
    """Caso FEI in lavorazione."""

    case_id: str
    etichetta: str
    analista: str = ""  # chi lavora il caso: si mostra accanto al Case ID per non confondere i casi
    fase: str = Fase.DOCUMENTI.value
    documenti: list[str] = field(default_factory=list)  # percorsi locali
    voci: list[VoceCampo] = field(default_factory=list)
    token: dict[str, int] = field(default_factory=dict)
    stato_documento: str = STATO_DOCUMENTO


class RegistroCasi:
    """Cartelle dei casi: una per Case ID, niente stato condiviso. Il progressivo viene dalle cartelle."""

    def __init__(self, radice: Path) -> None:
        self._radice = radice

    def nuovo(self, etichetta: str, analista: str = "") -> CasoGuidato:
        """Crea il caso col prossimo progressivo. L'etichetta (nome del cliente) non può essere vuota."""
        pulita = " ".join(etichetta.split())
        if not pulita:
            raise ErroreGuida("Serve il nome del cliente come etichetta del caso.")
        if len(" ".join(analista.split())) > CONFIG_FEI.analista_max_caratteri:
            raise ErroreGuida("Il nome dell'analista è troppo lungo.")
        self._radice.mkdir(parents=True, exist_ok=True)
        numeri = [int(m.group(1)) for p in self._radice.glob("FEI-*") if (m := RE_NOME_CASO.fullmatch(p.name))]
        numero = max(numeri, default=0) + 1
        while True:  # una cartella già presa (altro processo) non si sovrascrive mai
            caso = CasoGuidato(f"FEI-{numero:04d}", pulita, " ".join(analista.split()))
            try:
                (self._radice / caso.case_id).mkdir(exist_ok=False)
            except FileExistsError:
                numero += 1
                continue
            break
        self.salva(caso)
        return caso

    def cartella(self, case_id: str) -> Path:
        """Cartella del caso. Il nome deve essere FEI-NNNN: non può uscire dalla radice."""
        if not RE_NOME_CASO.fullmatch(case_id):
            raise ErroreGuida("Identificativo del caso non valido.")
        return self._radice / case_id

    def salva(self, caso: CasoGuidato) -> None:
        """Scrive il caso in modo atomico: un'interruzione non lascia un file a metà."""
        cartella = self.cartella(caso.case_id)
        cartella.mkdir(parents=True, exist_ok=True)
        provvisorio = cartella / "caso.json.tmp"
        provvisorio.write_text(json.dumps(asdict(caso), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(provvisorio, cartella / "caso.json")

    def carica(self, case_id: str) -> CasoGuidato:
        """Rilegge un caso salvato. Un file rovinato dà un errore chiaro, senza tracce con percorsi."""
        percorso = self.cartella(case_id) / "caso.json"
        if not percorso.is_file():
            raise ErroreGuida(f"Il caso {case_id} non esiste.")
        try:
            dati = json.loads(percorso.read_text(encoding="utf-8"))
            dati["voci"] = _con_campi_nuovi([VoceCampo(**v) for v in dati["voci"]], dati.get("fase", ""))
            dati["stato_documento"] = STATO_DOCUMENTO
            return CasoGuidato(**dati)
        except (ValueError, KeyError, TypeError):
            raise ErroreGuida(f"Il caso {case_id} non è leggibile.") from None

    def elenco(self) -> list[tuple[str, str, str]]:
        """(case_id, etichetta, fase) di tutti i casi; quelli illeggibili compaiono come tali."""
        risultato: list[tuple[str, str, str]] = []
        for percorso in sorted(self._radice.glob("FEI-*")):
            if not RE_NOME_CASO.fullmatch(percorso.name):
                continue
            try:
                caso = self.carica(percorso.name)
                risultato.append((caso.case_id, caso.etichetta, caso.fase))
            except ErroreGuida:
                risultato.append((percorso.name, "?", "illeggibile"))
        return risultato


class Guida:
    """Operazioni dell'utente su un caso. Ogni operazione salva il caso."""

    def __init__(
        self, registro: RegistroCasi, caso: CasoGuidato, cfg: ConfigFEI = CONFIG_FEI, ricerca: RicercaFornitore | None = None,
        oggi: Callable[[], date] = date.today,
    ) -> None:
        self._oggi = oggi  # data di riferimento del calcolo del rinnovo (sostituibile nei test)
        self._registro = registro
        self.caso = caso
        self._cfg = cfg
        self._ricerca = ricerca  # ricerca online del fornitore (GLEIF); None = il LEI lo scrive l'analista

    # ---- fase documenti

    def aggiungi_documenti(self, percorsi: list[Path]) -> list[str]:
        """Aggiunge i file leggibili; restituisce i messaggi sui file rifiutati (con numero, non il nome)."""
        self._serve_fase(Fase.DOCUMENTI)
        problemi: list[str] = []
        for numero, percorso in enumerate(percorsi, start=1):
            if percorso.suffix.lower() not in self._cfg.estensioni_documento:
                problemi.append(f"File n. {numero} ignorato: sono accettati solo PDF e Word (.docx).")
            elif not percorso.is_file():
                problemi.append(f"File n. {numero} ignorato: non esiste.")
            elif str(percorso.resolve()) not in self.caso.documenti:
                self.caso.documenti.append(str(percorso.resolve()))
        self._registro.salva(self.caso)
        return problemi

    def aggiungi_documento_da_byte(self, nome: str, contenuto: bytes) -> None:
        """Salva un documento caricato nella cartella del caso e lo aggiunge. Il nome è ripulito, mai sovrascritto."""
        self._serve_fase(Fase.DOCUMENTI)
        pulito = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(nome).name) or "documento"
        if Path(pulito).suffix.lower() not in self._cfg.estensioni_documento:
            raise ErroreGuida("Sono accettati solo PDF e Word (.docx).")
        if not contenuto:
            raise ErroreGuida("Il file è vuoto.")
        if len(contenuto) > self._cfg.web_max_byte_documento:
            raise ErroreGuida("Il file è troppo grande.")
        cartella = self.cartella_caso() / "documenti"
        cartella.mkdir(parents=True, exist_ok=True)
        percorso, numero = cartella / pulito, 1
        while percorso.exists():
            numero += 1
            percorso = cartella / f"{Path(pulito).stem}_{numero}{Path(pulito).suffix}"
        percorso.write_bytes(contenuto)
        problemi = self.aggiungi_documenti([percorso])
        if problemi:
            percorso.unlink(missing_ok=True)
            raise ErroreGuida(problemi[0])

    def analizza(
        self,
        embedder: Embedder,
        llm: ModelloLinguistico,
        agentico: bool = False,
        definizioni: Sequence[DefinizioneCampo] = DEFINIZIONI_TUTTE,
        famiglie: Sequence[str] | None = None,
        **opzioni: Any,
    ) -> EsitoCaso:
        """Legge i documenti, cerca e compila le voci. Passa alla revisione.

        Con `famiglie` analizza (e paga) solo quelle; gli altri campi restano "non trovato / non analizzato"
        e si possono analizzare dopo con `rianalizza`.
        """
        self._serve_fase(Fase.DOCUMENTI)
        if not self.caso.documenti:
            raise ErroreGuida("Aggiungi almeno un documento prima di analizzare il caso.")
        scelte = self._scelte(definizioni, famiglie)
        esito = self._esegui(scelte, embedder, llm, agentico, opzioni)
        per_nome = {r.campo.value: _voce_o_non_analizzato(r) for r in esito.campi}
        self.caso.voci = [
            per_nome.get(d.campo.value)
            or (_voce(risultato_non_nei_contratti(d.campo)) if d.non_nei_contratti else _non_analizzato(d.campo.value))
            for d in definizioni
        ]
        self.caso.token = {"ingresso": esito.costi.token_ingresso, "uscita": esito.costi.token_uscita}
        self.caso.fase = Fase.REVISIONE.value
        self._applica_anagrafica()
        self._segnala_incoerenze()
        self._registro.salva(self.caso)
        self.esporta_word("bozza_agente.docx")  # il risultato dell'agente, prima delle tue decisioni
        return esito

    def rianalizza(
        self,
        embedder: Embedder,
        llm: ModelloLinguistico,
        agentico: bool = False,
        famiglie: Sequence[str] | None = None,
        **opzioni: Any,
    ) -> EsitoCaso:
        """Rilancia l'analisi solo sui campi NON ancora decisi (di certe famiglie). I campi decisi non si toccano mai."""
        self._serve_fase(Fase.REVISIONE)
        aperti = {v.campo for v in self.caso.voci if not v.confermato}
        scelte = [d for d in self._scelte(DEFINIZIONI_TUTTE, famiglie) if d.campo.value in aperti and not d.non_nei_contratti]
        if not scelte:
            raise ErroreGuida("Non ci sono campi da rianalizzare: quelli già decisi non si toccano.")
        esito = self._esegui(scelte, embedder, llm, agentico, opzioni)
        nuove = {r.campo.value: _voce(r) for r in esito.campi if not _fallito(r)}  # i falliti restano com'erano: si riprova
        self.caso.voci = [nuove.get(v.campo) if v.campo in nuove and not v.confermato else v for v in self.caso.voci]
        self.caso.token = {
            "ingresso": self.caso.token.get("ingresso", 0) + esito.costi.token_ingresso,
            "uscita": self.caso.token.get("uscita", 0) + esito.costi.token_uscita,
        }
        self._applica_anagrafica()
        self._segnala_incoerenze()
        self._registro.salva(self.caso)
        return esito

    # ---- anagrafica (valori che non vengono dai contratti, senza modello)

    def carica_elenco_gruppo(self, contenuto: bytes) -> int:
        """Salva l'elenco delle società del gruppo nella cartella DEL CASO e ricalcola la relazione di gruppo.

        Restituisce il numero di società. L'elenco vale solo per questo caso (nessuno stato condiviso).
        """
        if self.caso.fase == Fase.BOZZA.value:
            raise ErroreGuida("La bozza è chiusa: l'elenco del gruppo non si cambia più.")
        try:
            nomi = leggi_elenco_gruppo(contenuto, self._cfg)
        except ErroreAnagrafica as errore:
            raise ErroreGuida(str(errore)) from None
        cartella = self.cartella_caso()
        cartella.mkdir(parents=True, exist_ok=True)
        (cartella / NOME_ELENCO_GRUPPO).write_text("\n".join(nomi) + "\n", encoding="utf-8")
        self._applica_anagrafica()
        self._registro.salva(self.caso)
        return len(nomi)

    def _elenco_gruppo(self) -> list[str] | None:
        percorso = self.cartella_caso() / NOME_ELENCO_GRUPPO
        if not percorso.is_file():
            return None
        return [riga for riga in percorso.read_text(encoding="utf-8").splitlines() if riga.strip()]

    def _applica_anagrafica(self) -> None:
        """Compila organo decisionale e relazione di gruppo per i campi NON ancora decisi. Zero chiamate al modello."""
        if not self.caso.voci:
            return
        per_nome = {v.campo: v for v in self.caso.voci}
        organo = per_nome.get(CampoParti.ORGANO_DECISIONALE.value)
        if organo is not None and not organo.confermato:
            self._riempi(organo, self._cfg.organo_decisionale_predefinito, Stato.FATTO, "media",
                         f"Valore predefinito di configurazione ({self._cfg.organo_decisionale_predefinito})",
                         "valore predefinito di configurazione: controllare che sia l'organo che ha deciso")
        self._applica_lei(per_nome)
        self._applica_rinnovo(per_nome)
        gruppo = per_nome.get(CampoParti.RELAZIONE_GRUPPO.value)
        if gruppo is None or gruppo.confermato:
            return
        fornitore = per_nome.get(CampoParti.FORNITORE_DENOMINAZIONE.value)
        elenco = self._elenco_gruppo()
        nome = fornitore.valore if fornitore is not None and fornitore.stato in (Stato.FATTO.value, Stato.INFERENZA.value) else None
        if elenco is None or not nome:
            if gruppo.fonte == Fonte.ANAGRAFICA.value:  # il calcolo precedente non regge più: torna da compilare a mano
                per_nome_nuova = _voce(risultato_non_nei_contratti(CampoParti.RELAZIONE_GRUPPO))
                self.caso.voci = [per_nome_nuova if v.campo == gruppo.campo else v for v in self.caso.voci]
            return
        esito = relazione_gruppo(nome, elenco, self._cfg)
        if esito.riga is not None:
            self._riempi(gruppo, esito.etichetta, Stato.FATTO, "alta",
                         f"Elenco società del gruppo ({NOME_ELENCO_GRUPPO}, riga {esito.riga} dell'elenco senza intestazione né righe vuote)",
                         "calcolato con l'elenco del gruppo: controllare")
        else:
            self._riempi(gruppo, esito.etichetta, Stato.INFERENZA, "media",
                         f"Elenco società del gruppo ({NOME_ELENCO_GRUPPO}): il fornitore non compare tra le {len(elenco)} società",
                         "dedotto dall'assenza del fornitore nell'elenco: controllare che l'elenco sia completo")

    def _applica_rinnovo(self, per_nome: dict[str, VoceCampo]) -> None:
        """Data del prossimo rinnovo calcolata da scadenza, rinnovo automatico e durata (regola in `rinnovo.py`).

        Inferenza da rivedere, con le citazioni dei campi usati. Se i dati non bastano resta "non trovato".
        """
        nome = CampoContratto.DATA_PROSSIMO_RINNOVO.value
        voce = per_nome.get(nome)
        if voce is None or voce.confermato:
            return
        if voce.fonte == Fonte.CALCOLATO.value:  # calcolo precedente: si rifà da zero
            voce = _voce(risultato_non_nei_contratti(CampoContratto.DATA_PROSSIMO_RINNOVO))
            self.caso.voci = [voce if v.campo == nome else v for v in self.caso.voci]
        def deciso(campo: CampoContratto) -> VoceCampo | None:
            v = per_nome.get(campo.value)
            return v if v is not None and v.stato in (Stato.FATTO.value, Stato.INFERENZA.value) and v.valore else None

        scadenza, rinnovo, durata = (deciso(c) for c in (CampoContratto.DATA_SCADENZA, CampoContratto.RINNOVO_AUTOMATICO, CampoContratto.DURATA_RINNOVO))
        oggi = self._oggi()
        esito = calcola_rinnovo(scadenza.valore if scadenza else None, rinnovo.valore if rinnovo else None,
                                durata.valore if durata else None, oggi, self._cfg)
        if esito.data is None:
            return
        self._riempi(voce, esito.data, Stato.INFERENZA, "media",
                     f"calcolato il {oggi.isoformat()}: {esito.spiegazione} (campi usati: data_scadenza, rinnovo_automatico, durata_rinnovo)",
                     "data calcolata dal contratto con la regola del rinnovo automatico: controllare", Fonte.CALCOLATO)
        usati = [v for v in (scadenza, rinnovo, durata) if v is not None]
        voce.citazioni = [c for v in usati for c in v.citazioni]

    def _applica_lei(self, per_nome: dict[str, VoceCampo]) -> None:
        """LEI e numero di registrazione da GLEIF, solo se la denominazione corrisponde a una sola società.

        Sono inferenze da rivedere (il nome può coincidere con un'altra società). Se la ricerca non riesce, o non
        c'è, i campi non cambiano; un valore cercato prima e ormai senza nome torna "da compilare a mano".
        L'autorità competente di vigilanza NON si cerca: il registro che GLEIF riporta è un'altra cosa.
        """
        lei = per_nome.get(CampoParti.FORNITORE_LEI.value)
        registrazione = per_nome.get(CampoParti.FORNITORE_REGISTRAZIONE.value)
        segnalazioni = (self._cfg.segnalazione_lei_ambiguo, self._cfg.segnalazione_ricerca_non_riuscita)
        for campo in (CampoParti.FORNITORE_LEI, CampoParti.FORNITORE_REGISTRAZIONE):
            voce = per_nome.get(campo.value)
            if voce is None or voce.confermato:
                continue
            voce.segnalazioni = [s for s in voce.segnalazioni if s not in segnalazioni]
            if voce.fonte == Fonte.ANAGRAFICA.value:  # valore di una ricerca precedente: si rifà da zero
                nuova = _voce(risultato_non_nei_contratti(campo))
                self.caso.voci = [nuova if v.campo == voce.campo else v for v in self.caso.voci]
                per_nome[campo.value] = nuova
        lei, registrazione = per_nome.get(CampoParti.FORNITORE_LEI.value), per_nome.get(CampoParti.FORNITORE_REGISTRAZIONE.value)
        da_cercare = [v for v in (lei, registrazione) if v is not None and not v.confermato]
        fornitore = per_nome.get(CampoParti.FORNITORE_DENOMINAZIONE.value)
        if not da_cercare or self._ricerca is None or fornitore is None or not fornitore.valore \
                or fornitore.stato not in (Stato.FATTO.value, Stato.INFERENZA.value):
            return
        try:
            esito = self._ricerca.cerca(fornitore.valore)
        except Exception:  # accessorio: nessun errore della ricerca deve far perdere l'analisi
            for v in da_cercare:
                v.segnalazioni.append(self._cfg.segnalazione_ricerca_non_riuscita)
                v.motivi_revisione = [self._cfg.gleif_ricerca_fallita_motivo]
            return
        trovata = "; ".join(esito.candidati)
        altro_lei = lei is not None and lei.confermato and esito.valori.get(CampoParti.FORNITORE_LEI.value) != lei.valore
        for voce in da_cercare:
            if altro_lei:  # il LEI deciso dall'analista non è quello trovato: il numero potrebbe essere di un'altra società
                break
            valore = esito.valori.get(voce.campo)
            if valore is not None:
                extra = ""
                if voce.campo == CampoParti.FORNITORE_REGISTRAZIONE.value:
                    extra = f"; registro: {esito.registro or self._cfg.gleif_registro_non_indicato}"
                self._riempi(voce, valore, Stato.INFERENZA, "media",
                             f"{esito.fonte}: cercato per denominazione del fornitore; {trovata}{extra}",
                             "valore trovato cercando la denominazione: controllare che sia la società del contratto")
            elif esito.candidati and voce is lei:
                voce.segnalazioni.append(self._cfg.segnalazione_lei_ambiguo)
                voce.motivi_revisione = [f"più società con questo nome su {esito.fonte}, scegli a mano: {trovata}"]
                voce.richiede_revisione = True

    def _ricalcola_derivati(self) -> None:
        """Dopo una decisione dell'analista: ricalcola i valori calcolati (rinnovo) dai campi ora decisi."""
        self._applica_rinnovo({v.campo: v for v in self.caso.voci})

    def _segnala_incoerenze(self) -> None:
        """Confronta i campi decisi tra famiglie e segnala le incoerenze (solo segnalazioni, valori mai toccati).

        Si rifà da zero a ogni chiamata: le segnalazioni di un confronto ormai superato spariscono.
        """
        prefisso = self._cfg.prefisso_incoerenza
        for v in self.caso.voci:
            v.segnalazioni = [s for s in v.segnalazioni if not s.startswith(prefisso)]
            rimasti = [m for m in v.motivi_revisione if not m.startswith("incoerenza tra campi:")]
            if rimasti != v.motivi_revisione and not rimasti:  # la revisione era dovuta solo all'incoerenza ormai superata
                v.richiede_revisione = False
            v.motivi_revisione = rimasti
        decisi = valori_decisi([(v.campo, v.stato, v.valore) for v in self.caso.voci])
        per_nome = {v.campo: v for v in self.caso.voci}
        for incoerenza in controlla_coerenza(decisi, self._cfg):
            for campo in incoerenza.campi:
                voce = per_nome[campo]
                voce.segnalazioni.append(incoerenza.segnalazione(self._cfg))
                voce.motivi_revisione.append(incoerenza.motivo())
                voce.richiede_revisione = True

    def _riempi(self, voce: VoceCampo, valore: str, stato: Stato, confidenza: str, dettaglio: str, motivo: str,
                fonte: Fonte = Fonte.ANAGRAFICA) -> None:
        voce.valore, voce.stato, voce.citazioni, voce.alternative = valore, stato.value, [], []
        voce.fonte, voce.fonte_dettaglio = fonte.value, dettaglio
        voce.segnalazioni = [s for s in voce.segnalazioni if s != "non_presente_nei_contratti"]
        voce.confidenza, voce.richiede_revisione, voce.motivi_revisione = confidenza, True, [motivo]

    def _scelte(self, definizioni: Sequence[DefinizioneCampo], famiglie: Sequence[str] | None) -> list[DefinizioneCampo]:
        if famiglie is None:
            return list(definizioni)
        sconosciute = set(famiglie) - {d.famiglia for d in DEFINIZIONI_TUTTE}
        if sconosciute or not famiglie:
            raise ErroreGuida("Famiglia di campi non valida.")
        return [d for d in definizioni if d.famiglia in famiglie]

    def _esegui(self, scelte: list[DefinizioneCampo], embedder: Embedder, llm: ModelloLinguistico, agentico: bool, opzioni: dict[str, Any]) -> EsitoCaso:
        """Analisi dei campi scelti. I campi riusciti si tengono; fallisce solo se il modello non ne ha dato nessuno."""
        numero = int(RE_NOME_CASO.fullmatch(self.caso.case_id).group(1))  # type: ignore[union-attr]
        richiesta = RichiestaCaso(numero, self.caso.etichetta, tuple(Path(p) for p in self.caso.documenti))
        esito = analizza_caso(richiesta, embedder, llm, self._cfg, agentico=agentico, definizioni=scelte, **opzioni)
        estratti = [r for r in esito.campi if not (definizione_per_nome(r.campo.value) or _NESSUNA).non_nei_contratti]
        if estratti and all(_fallito(r) for r in estratti):
            raise ErroreGuida(
                "Il modello non ha risposto per nessun campo (probabile quota di Gemini finita, limite di richieste "
                "al minuto o problema di rete). Il caso resta com'è: riprova più tardi."
            )
        return esito

    def famiglie(self) -> list[dict[str, Any]]:
        """Famiglie di campi estratti dai contratti: quanti campi e quanti ancora da decidere (per scegliere cosa analizzare)."""
        aperti = {v.campo for v in self.caso.voci if not v.confermato}
        risultato: dict[str, dict[str, Any]] = {}
        for d in DEFINIZIONI_TUTTE:
            if d.non_nei_contratti:
                continue  # niente da analizzare: non contano
            voce = risultato.setdefault(d.famiglia, {"nome": d.famiglia, "campi": 0, "da_decidere": 0})
            voce["campi"] += 1
            voce["da_decidere"] += d.campo.value in aperti
        return list(risultato.values())

    def riepilogo(self) -> dict[str, int]:
        """Conteggi per l'analista: quanti campi sono decisi, da dove vengono, quanti restano da compilare a mano."""
        voci = self.caso.voci
        decisi = [v for v in voci if v.confermato]
        return {
            "totale": len(voci),
            "decisi": len(decisi),
            "da_decidere": len(voci) - len(decisi),
            "dai_documenti": sum(1 for v in decisi if v.fonte == Fonte.ESTRATTO.value),
            "scritti_dall_analista": sum(1 for v in decisi if v.fonte == Fonte.UTENTE.value),
            "da_anagrafica": sum(1 for v in decisi if v.fonte == Fonte.ANAGRAFICA.value),
            "calcolati": sum(1 for v in decisi if v.fonte == Fonte.CALCOLATO.value),
            "da_compilare_a_mano": sum(1 for v in decisi if v.fonte == Fonte.MANCANTE.value),
            "dedotti": sum(1 for v in decisi if v.stato == Stato.INFERENZA.value),
            "con_segnalazioni": sum(1 for v in voci if v.segnalazioni),
        }

    # ---- fase revisione

    def prossimo(self) -> VoceCampo | None:
        """Il primo campo non ancora deciso dall'utente."""
        return next((v for v in self.caso.voci if not v.confermato), None)

    def conferma(self, campo: str) -> None:
        """L'utente accetta il valore proposto. Un conflitto non si conferma: si sceglie un valore."""
        voce = self._voce(campo)
        if voce.stato == Stato.CONFLITTO.value:
            raise ErroreGuida("Le fonti sono in conflitto: scegli un valore o scrivine uno.")
        if "non_analizzato" in voce.segnalazioni:
            raise ErroreGuida("Questo campo non è stato analizzato: rianalizzalo, scrivi un valore o lascialo non trovato.")
        voce.confermato = True
        if voce.stato == Stato.NON_TROVATO.value:
            voce.fonte = Fonte.MANCANTE.value
        self._ricalcola_derivati()
        self._segnala_incoerenze()
        self._registro.salva(self.caso)

    def scegli_alternativa(self, campo: str, numero: int) -> None:
        """Sceglie una delle fonti in conflitto (numerazione da 1)."""
        voce = self._voce(campo)
        if not 1 <= numero <= len(voce.alternative):
            raise ErroreGuida("Alternativa non valida.")
        scelta = voce.alternative[numero - 1]
        voce.valore, voce.citazioni, voce.alternative = scelta["valore"], list(scelta["citazioni"]), []
        voce.fonte_dettaglio = ""
        voce.stato, voce.fonte, voce.confermato = Stato.FATTO.value, Fonte.UTENTE.value, True
        voce.segnalazioni.append("conflitto_risolto_dall_utente")
        voce.confidenza, voce.richiede_revisione = self._cfg.confidenza_predefinita, True
        voce.motivi_revisione = ["scelto dall'utente tra fonti in conflitto"]
        self._ricalcola_derivati()
        self._segnala_incoerenze()
        self._registro.salva(self.caso)

    def correggi(self, campo: str, valore: str, fonte: str = "") -> None:
        """L'utente scrive il valore. SENSITIVE_DATA_TRANSFER accetta solo sì o no.

        `fonte` è il nome della fonte del valore (es. la banca dati consultata): obbligatoria per i campi
        cercati online (LEI, registrazione, autorità), facoltativa per gli altri.
        """
        voce = self._voce(campo)
        dichiarata = " ".join(fonte.split())
        if len(dichiarata) > self._cfg.fonte_max_caratteri:
            raise ErroreGuida("Il nome della fonte è troppo lungo.")
        if campo in self._cfg.campi_con_fonte_obbligatoria and not dichiarata:
            raise ErroreGuida("Per questo campo indica la fonte da cui hai preso il valore (es. la banca dati consultata).")
        pulito = " ".join(unicodedata.normalize("NFC", valore).split())
        if not pulito or pulito.casefold() in (*self._cfg.valori_assenza_vietati, NON_TROVATO):
            raise ErroreGuida("Valore vuoto o di assenza: per lasciarlo da compilare a mano usa 'lascia non trovato'.")
        definita = definizione_per_nome(campo)
        if definita is not None and definita.confronto is Confronto.SINO:
            if pulito.casefold() not in self._cfg.risposte_si_no:
                raise ErroreGuida("Per questo campo la risposta è sì oppure no.")
            pulito = "no" if pulito.casefold() == "no" else "sì"
        try:
            pulito = valida_valore_anagrafica(campo, pulito, self._cfg)
        except ErroreAnagrafica as errore:
            raise ErroreGuida(str(errore)) from None
        voce.valore, voce.citazioni, voce.alternative = pulito, [], []
        voce.fonte_dettaglio = dichiarata
        voce.stato, voce.fonte, voce.confermato = Stato.FATTO.value, Fonte.UTENTE.value, True
        voce.confidenza, voce.richiede_revisione = "", True  # nessuna fonte nei documenti: la sicurezza dell'agente non vale
        voce.motivi_revisione = ["valore scritto dall'utente, senza fonte nei documenti"]
        self._ricalcola_derivati()
        self._segnala_incoerenze()
        self._registro.salva(self.caso)

    def lascia_non_trovato(self, campo: str) -> None:
        """L'utente rinuncia al valore: resta "non trovato", da compilare a mano."""
        voce = self._voce(campo)
        voce.valore, voce.citazioni, voce.alternative = None, [], []
        voce.fonte_dettaglio = ""
        voce.stato, voce.fonte, voce.confermato = Stato.NON_TROVATO.value, Fonte.MANCANTE.value, True
        voce.confidenza, voce.richiede_revisione = "", True
        voce.motivi_revisione = ["non trovato: da compilare a mano"]
        self._ricalcola_derivati()
        self._segnala_incoerenze()
        self._registro.salva(self.caso)

    def cartella_caso(self) -> Path:
        """Cartella del caso (dove sta la bozza)."""
        return self._registro.cartella(self.caso.case_id)

    def esporta_word(self, nome: str = "bozza.docx") -> Path:
        """Scrive la bozza Word del caso nella sua cartella (utilizzabile in ogni fase dopo l'analisi)."""
        from fei_agent.bozza_word import scrivi_bozza_word  # python-docx serve solo qui

        percorso = self.cartella_caso() / nome
        scrivi_bozza_word(self.caso, percorso)
        return percorso

    # ---- bozza

    def chiudi_bozza(self) -> str:
        """Quando ogni campo è deciso, passa alla bozza e la restituisce. Resta BOZZA, mai approvata."""
        self._serve_fase(Fase.REVISIONE)
        mancanti = [v.campo for v in self.caso.voci if not v.confermato]
        if mancanti:
            raise ErroreGuida(f"Mancano {len(mancanti)} campi da decidere.")
        testo = self.testo_bozza()
        (self.cartella_caso() / "bozza.md").write_text(testo, encoding="utf-8")  # prima il file, poi la fase
        self.esporta_word("bozza.docx")
        self.caso.fase = Fase.BOZZA.value
        self._registro.salva(self.caso)
        return testo

    def testo_bozza(self) -> str:
        """Bozza leggibile: valori, fonte, citazioni, campi da compilare a mano."""
        righe = [
            f"# Caso {self.caso.case_id} - {self.caso.etichetta}",
            "**BOZZA: da revisionare da una persona. Non è un'approvazione né un parere di conformità.**",
            "",
        ]
        r = self.riepilogo()
        righe.append(
            f"Riepilogo: {r['decisi']} campi decisi su {r['totale']} ({r['dai_documenti']} dai documenti, "
            f"{r['scritti_dall_analista']} scritti dall'analista, {r['da_compilare_a_mano']} da compilare a mano)."
        )
        righe.append("")
        for v in self.caso.voci:
            valore = v.valore if v.valore else NON_TROVATO
            origine = {"estratto": "dai documenti", "utente": "scelto o scritto dall'utente", "mancante": "da compilare a mano",
                       "anagrafica": "da anagrafica: " + v.fonte_dettaglio, "calcolato": "calcolato: " + v.fonte_dettaglio}[v.fonte]
            if v.fonte == Fonte.UTENTE.value and v.fonte_dettaglio:
                origine += f" (fonte indicata: {v.fonte_dettaglio})"
            righe.append(f"- **{v.campo}**: {valore} ({v.stato}, {origine})")
            righe.extend(f"  - {c['documento']}, {c['posizione']}: \"{c['estratto']}\"" for c in v.citazioni)
            righe.extend(f"  - segnalazione: {s}" for s in v.segnalazioni)
        return "\n".join(righe) + "\n"

    # ---- interno

    def _serve_fase(self, fase: Fase) -> None:
        if self.caso.fase != fase.value:
            raise ErroreGuida(f"Operazione non disponibile: il caso è nella fase '{self.caso.fase}'.")

    def _voce(self, campo: str) -> VoceCampo:
        self._serve_fase(Fase.REVISIONE)
        for v in self.caso.voci:
            if v.campo == campo:
                return v
        raise ErroreGuida("Campo sconosciuto.")


def _con_campi_nuovi(voci: list[VoceCampo], fase: str) -> list[VoceCampo]:
    """Caso salvato prima di un campo nuovo (in revisione): il campo compare "non analizzato", da rianalizzare.

    Nell'ordine delle definizioni; le voci già presenti non cambiano. Nessuna aggiunta a una bozza chiusa.
    """
    if fase != Fase.REVISIONE.value or not voci:
        return voci
    presenti = {v.campo for v in voci}
    mancanti = [d for d in DEFINIZIONI_TUTTE if d.campo.value not in presenti]
    if not mancanti:
        return voci
    nuove = {
        d.campo.value: _voce(risultato_non_nei_contratti(d.campo)) if d.non_nei_contratti
        else _non_analizzato(d.campo.value, motivo="campo aggiunto dopo la creazione del caso: usa Rianalizza")
        for d in mancanti
    }
    per_nome = {v.campo: v for v in voci} | nuove
    ordine = [d.campo.value for d in DEFINIZIONI_TUTTE]
    return [per_nome[c] for c in ordine if c in per_nome] + [v for v in voci if v.campo not in ordine]


def _fallito(r: RisultatoCampo) -> bool:
    """Il modello non ha risposto per questo campo (errore del servizio): non è un "non trovato" vero."""
    return r.stato is Stato.NON_TROVATO and any(s.startswith("errore_llm") for s in r.segnalazioni)


def _non_analizzato(campo: str, segnalazioni: Sequence[str] = (), motivo: str = "campo non ancora analizzato") -> VoceCampo:
    """Campo non analizzato (famiglia non scelta o modello senza risposta): resta da decidere, mai "no"."""
    return VoceCampo(
        campo=campo, stato=Stato.NON_TROVATO.value, valore=None, segnalazioni=["non_analizzato", *segnalazioni],
        fonte=Fonte.MANCANTE.value, richiede_revisione=True, motivi_revisione=[motivo],
    )


def _voce_o_non_analizzato(r: RisultatoCampo) -> VoceCampo:
    if _fallito(r):
        return _non_analizzato(r.campo.value, r.segnalazioni, "il modello non ha risposto: usa Rianalizza")
    return _voce(r)


def _voce(r: RisultatoCampo) -> VoceCampo:
    return VoceCampo(
        campo=r.campo.value,
        stato=r.stato.value,
        valore=r.valore,
        citazioni=[asdict(c) for c in r.citazioni],
        alternative=[{"valore": a.valore, "citazioni": [asdict(c) for c in a.citazioni]} for a in r.alternative],
        segnalazioni=list(r.segnalazioni),
        fonte=Fonte.MANCANTE.value if r.stato is Stato.NON_TROVATO else Fonte.ESTRATTO.value,
        confidenza=r.confidenza,
        richiede_revisione=r.richiede_revisione,
        motivi_revisione=list(r.motivi_revisione),
    )
