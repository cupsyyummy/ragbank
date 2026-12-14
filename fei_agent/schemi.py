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


@dataclass(frozen=True)
class Citazione:
    """Citazione verificata: l'estratto è stato ritrovato nei chunk recuperati."""

    documento: str
    posizione: str  # "pag. 3" per i PDF, "par. 4-12" per i Word
    estratto: str


@dataclass(frozen=True)
class Alternativa:
    """Valore in conflitto con le sue citazioni verificate."""

    valore: str
    citazioni: tuple[Citazione, ...]


@dataclass(frozen=True)
class RisultatoCampo:
    """Esito di un campo dopo la revisione."""

    campo: CampoCloud
    stato: Stato
    valore: str | None
    citazioni: tuple[Citazione, ...] = ()
    alternative: tuple[Alternativa, ...] = ()
    note: str | None = None
    segnalazioni: tuple[str, ...] = ()  # problemi trovati dal revisore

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
