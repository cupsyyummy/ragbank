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
    ENTITA_COPERTE = "entita_coperte"
    FORNITORE_DENOMINAZIONE = "fornitore_denominazione"
    CAPOGRUPPO_FORNITORE = "capogruppo_fornitore"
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
    PREAVVISO_DISDETTA_BANCA_GIORNI = "preavviso_disdetta_banca_giorni"
    PREAVVISO_DISDETTA_FORNITORE_GIORNI = "preavviso_disdetta_fornitore_giorni"
    PREAVVISO_RECESSO_BANCA_GIORNI = "preavviso_recesso_banca_giorni"
    PREAVVISO_RECESSO_FORNITORE_GIORNI = "preavviso_recesso_fornitore_giorni"
    RIFERIMENTO_INTERNO = "riferimento_interno"  # codice identificativo di una persona (dato personale)
    DATA_PROSSIMO_RINNOVO = "data_prossimo_rinnovo"  # non è nei contratti


class CampoValutazione(StrEnum):
    """Le cinque valutazioni separate: ognuna ha le sue ricerche e non usa la risposta di un'altra."""

    OUTSOURCING = "valutazione_outsourcing"
    ICT = "valutazione_ict"
    CLOUD = "valutazione_cloud"
    CRITICITA_IMPORTANZA = "valutazione_criticita_importanza"
    APPLICABILITA_NORMATIVA = "valutazione_applicabilita_normativa"


Campo = CampoCloud | CampoCriticita | CampoContatti | CampoParti | CampoContratto | CampoValutazione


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
