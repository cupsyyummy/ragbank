"""Schemi dell'agente FEI: campi, stati, citazioni e risultato di un caso."""

from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

NON_TROVATO = "non trovato"  # valore scritto nel form quando il campo non è nei documenti


class CampoCloud(StrEnum):
    """I cinque campi della famiglia cloud della notifica BCE (S14)."""

    SERVICE_COUNTRIES = "SERVICE_COUNTRIES"
    DATA_LOCATIONS = "DATA_LOCATIONS"
    CLOUD_SERVICE_MODELS = "CLOUD_SERVICE_MODELS"
    CLOUD_DEPLOYMENT_MODELS = "CLOUD_DEPLOYMENT_MODELS"
    SENSITIVE_DATA_TRANSFER = "SENSITIVE_DATA_TRANSFER"


class CampoCriticita(StrEnum):
    """Campi della famiglia regulatory_criticality (scheda approvata; formati confermati da Stefano)."""

    TIPO_NOTIFICA_BCE = "tipo_notifica_bce"
    FUNZIONE_CRITICA_IMPORTANTE = "funzione_critica_importante"
    DATA_VALUTAZIONE_CRITICITA = "data_valutazione_criticita"
    MOTIVI_CRITICITA = "motivi_criticita"
    SERVIZIO_NON_CORE = "servizio_non_core"
    TIME_CRITICAL = "time_critical"
    RISK_RATING = "risk_rating"
    SOSTITUIBILITA_EXIT = "sostituibilita_exit"
    OBBLIGHI_REGOLAMENTARI = "obblighi_regolamentari"


class CampoContatti(StrEnum):
    """Campi S21 della famiglia contacts (gli S41 sono solo l'elenco dei documenti e si ignorano)."""

    NOME_COGNOME = "nome_cognome"
    RUOLO = "ruolo"
    TELEFONO = "telefono"
    EMAIL = "email"
    INDIRIZZO = "indirizzo"


class CampoParti(StrEnum):
    """Campi della famiglia corporate_parties (nomi di aziende); gli ultimi sei non sono nei contratti."""

    ISTITUZIONE_NOTIFICANTE = "istituzione_notificante"
    ENTITA_FIRMATARIE = "entita_firmatarie"
    ENTITA_COPERTE = "entita_coperte"
    FORNITORE_DENOMINAZIONE = "fornitore_denominazione"
    FORNITORE_PAESE_SEDE = "fornitore_paese_sede"
    CAPOGRUPPO_FORNITORE = "capogruppo_fornitore"
    CAPOGRUPPO_PAESE = "capogruppo_paese"
    SUBFORNITORI = "subfornitori"
    # Non sono nei contratti (Stefano, 15/12): "non trovato" senza chiamare il modello
    ENTITA_FIRMATARIA_NON_ELENCATA = "entita_firmataria_non_elencata"
    ORGANO_DECISIONALE = "organo_decisionale"
    FORNITORE_LEI = "fornitore_lei"
    FORNITORE_REGISTRAZIONE = "fornitore_registrazione"
    FORNITORE_AUTORITA = "fornitore_autorita"
    RELAZIONE_GRUPPO = "relazione_gruppo"


class CampoContratto(StrEnum):
    """Campi della famiglia contract_date_notice: date, preavvisi in giorni e riferimento interno."""

    DATA_STIPULA = "data_stipula"
    DATA_DECORRENZA = "data_decorrenza"
    DATA_SCADENZA = "data_scadenza"
    PREAVVISO_USCITA_ISTITUZIONE_GIORNI = "preavviso_uscita_istituzione_giorni"  # il più breve, in giorni
    PREAVVISO_USCITA_FORNITORE_GIORNI = "preavviso_uscita_fornitore_giorni"  # il più breve, in giorni
    CATEGORIA_FUNZIONE = "categoria_funzione"
    DESCRIZIONE_FUNZIONE = "descrizione_funzione"
    DESCRIZIONE_MODIFICHE_MATERIALI = "descrizione_modifiche_materiali"
    DESCRIZIONE_EVENTI_GRAVI = "descrizione_eventi_gravi"
    RIFERIMENTO_INTERNO = "riferimento_interno"  # codice identificativo di una persona (dato personale)
    RINNOVO_AUTOMATICO = "rinnovo_automatico"  # di supporto al calcolo della data di prossimo rinnovo (non è nel modulo)
    DURATA_RINNOVO = "durata_rinnovo"  # di supporto al calcolo della data di prossimo rinnovo (non è nel modulo)
    DATA_PROSSIMO_RINNOVO = "data_prossimo_rinnovo"  # calcolata dal codice (guida.py) dai tre campi precedenti, mai dal modello


class CampoClausola(StrEnum):
    """Seconda metà del modulo BCE: clausole del contratto (quasi tutte rispondibili dal contratto)."""

    LEGGE_APPLICABILE = "legge_applicabile"
    COSTO_ANNUO_STIMATO_EUR = "costo_annuo_stimato_eur"
    CLAUSOLE_RISCHI_SPECIFICI = "clausole_rischi_specifici"
    CONTRATTO_STANDARD_FORNITORE = "contratto_standard_fornitore"
    SICUREZZA_REQUISITI = "sicurezza_requisiti"
    SUBAPPALTO_CONTRATTUALE = "subappalto_contrattuale"
    PARTI_MATERIALI_SUBAPPALTATE = "parti_materiali_subappaltate"
    DIRITTI_AUDIT_ACCESSO = "diritti_audit_accesso"
    SLA_DEFINITI = "sla_definiti"
    OBBLIGHI_REPORTING = "obblighi_reporting"
    DIRITTO_MONITORAGGIO = "diritto_monitoraggio"
    STRUMENTI_MONITORAGGIO = "strumenti_monitoraggio"
    SOSTITUIBILITA_ESITO = "sostituibilita_esito"
    FORNITORI_ALTERNATIVI = "fornitori_alternativi"
    CONTINUITA_OPERATIVA = "continuita_operativa"
    STRATEGIA_USCITA = "strategia_uscita"
    OBBLIGHI_TRANSIZIONE = "obblighi_transizione"
    DIRITTI_RECESSO_ISTITUZIONE = "diritti_recesso_istituzione"


class CampoInterno(StrEnum):
    """Valutazioni interne della banca e date di audit/monitoraggio: NON sono nei contratti, sempre "non trovato"."""

    VIGILANZA_CONDIZIONI = "int_condizioni_vigilanza_soddisfatte"
    TERMINI_CONTRATTO = "int_termini_contratto_rivisti"
    RISCHI_VALUTATI = "int_rischi_valutati_e_comunicati"
    IMPATTO_RISCHIO_OPERATIVO = "int_impatto_rischio_operativo"
    ESITO_RISCHIO_NELLA_DECISIONE = "int_esito_rischio_nella_decisione"
    SCENARI_RISCHIO = "int_scenari_di_rischio"
    COSTI_BENEFICI = "int_costi_e_benefici"
    RISCHI_SUBAPPALTO = "int_rischi_subappalto"
    ASPETTATIVE_DATI_SISTEMI = "int_aspettative_dati_sistemi_luogo"
    VALUTAZIONE_RISCHIO_AGGIORNATA = "int_valutazione_rischio_aggiornata"
    CONFLITTI_INTERESSE = "int_conflitti_di_interesse"
    SELEZIONE_FORNITORE = "int_selezione_fornitore"
    DUE_DILIGENCE = "int_due_diligence"
    MISURE_PROTEZIONE_DATI = "int_misure_protezione_dati_fornitore"
    DATA_ULTIMO_AUDIT = "int_data_ultimo_audit"
    DATA_PROSSIMO_AUDIT = "int_data_prossimo_audit"
    DATA_ULTIMO_REPORT_MONITORAGGIO = "int_data_ultimo_report_monitoraggio"


class CampoValutazione(StrEnum):
    """Le cinque valutazioni separate: ognuna ha le sue ricerche e non usa la risposta di un'altra."""

    OUTSOURCING = "valutazione_outsourcing"
    ICT = "valutazione_ict"
    CLOUD = "valutazione_cloud"
    CRITICITA_IMPORTANZA = "valutazione_criticita_importanza"
    APPLICABILITA_NORMATIVA = "valutazione_applicabilita_normativa"


Campo = (
    CampoCloud | CampoCriticita | CampoContatti | CampoParti | CampoContratto | CampoClausola | CampoInterno
    | CampoValutazione
)


class Stato(StrEnum):
    """Quattro stati: l'assenza non è mai un "no"."""

    FATTO = "fatto"  # dichiarato esplicitamente nel testo
    INFERENZA = "inferenza"  # dedotto dal testo, non dichiarato
    NON_TROVATO = "non_trovato"
    CONFLITTO = "conflitto"  # fonti diverse dicono cose diverse


class _Modello(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CitazioneLLM(_Modello):
    """Citazione proposta dal modello: documento ed estratto letterale."""

    documento: str = ""
    estratto: str = ""


class AlternativaLLM(_Modello):
    """Uno dei valori in conflitto con le sue citazioni."""

    valore: str = ""
    citazioni: list[CitazioneLLM] = Field(default_factory=list)


class RispostaCampoLLM(_Modello):
    """Risposta JSON attesa dal modello per un campo."""

    stato: Stato
    valore: str | None = None
    citazioni: list[CitazioneLLM] = Field(default_factory=list)
    alternative: list[AlternativaLLM] = Field(default_factory=list)
    note: str | None = None
    confidenza: str | None = None  # "alta", "media" o "bassa", dichiarata dal modello


@dataclass(frozen=True)
class Citazione:
    """Citazione verificata: l'estratto è stato ritrovato nei chunk recuperati."""

    documento: str
    posizione: str  # "pag. 3" per i PDF, "par. 4-12" per i Word
    estratto: str
    sezione: str = ""  # sezione del documento (titolo dell'articolo o del paragrafo), se nota


@dataclass(frozen=True)
class Alternativa:
    """Valore in conflitto con le sue citazioni verificate."""

    valore: str
    citazioni: tuple[Citazione, ...]


@dataclass(frozen=True)
class RisultatoCampo:
    """Esito di un campo dopo la revisione."""

    campo: Campo
    stato: Stato
    valore: str | None
    citazioni: tuple[Citazione, ...] = ()
    alternative: tuple[Alternativa, ...] = ()
    note: str | None = None
    segnalazioni: tuple[str, ...] = ()  # problemi trovati dal revisore
    confidenza: str = ""  # alta/media/bassa; vuota se non trovato
    richiede_revisione: bool = True
    motivi_revisione: tuple[str, ...] = ()

    @property
    def valore_form(self) -> str:
        """Testo da scrivere nel form: "non trovato" se manca; in conflitto elenca le alternative."""
        if self.stato is Stato.NON_TROVATO:
            return NON_TROVATO
        if self.stato is Stato.CONFLITTO:
            return " | ".join(a.valore for a in self.alternative) or NON_TROVATO
        return self.valore or NON_TROVATO


@dataclass
class Costi:
    """Token usati dal modello linguistico per un caso (metrica principale: costo per caso)."""

    token_ingresso: int = 0
    token_uscita: int = 0
    chiamate: int = 0
    ricerche: int = 0  # ricerche sull'indice (1 nella versione classica)
    ricerche_agentiche: int = 0  # ricerche aggiuntive del recupero agentico
    per_campo: dict[str, int] = field(default_factory=dict)  # token totali per campo

    def aggiungi(self, campo: str, ingresso: int, uscita: int) -> None:
        """Somma una chiamata."""
        self.token_ingresso += ingresso
        self.token_uscita += uscita
        self.chiamate += 1
        self.per_campo[campo] = self.per_campo.get(campo, 0) + ingresso + uscita

    def unisci(self, altri: "Costi") -> None:
        """Somma i costi di un altro contatore (usato per unire i campi elaborati in parallelo)."""
        self.token_ingresso += altri.token_ingresso
        self.token_uscita += altri.token_uscita
        self.chiamate += altri.chiamate
        self.ricerche += altri.ricerche
        self.ricerche_agentiche += altri.ricerche_agentiche
        for campo, token in altri.per_campo.items():
            self.per_campo[campo] = self.per_campo.get(campo, 0) + token


@dataclass(frozen=True)
class EsitoCaso:
    """Risultato di un caso FEI. Sempre BOZZA fino alla revisione umana."""

    case_id: str  # progressivo assegnato da noi
    etichetta: str  # nome del cliente
    campi: tuple[RisultatoCampo, ...]
    costi: Costi
    avvisi: tuple[str, ...] = ()
    stato_documento: str = "BOZZA"  # mai approvazioni, conformità o pareri legali
    esito_classico: "EsitoCaso | None" = None  # risultato prima del recupero agentico, per il confronto
