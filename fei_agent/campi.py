"""Definizione dei cinque campi cloud: istruzioni per l'agente e query di ricerca.

Le query sono generiche (nessun nome reale). Ogni campo è un gruppo della ricerca, così una
sola chiamata a `core.ricerca.cerca` serve tutti gli agenti.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from core.famiglie import CatalogoFamiglie, Famiglia, crea_catalogo
from fei_agent.schemi import Campo, CampoCloud, CampoContatti, CampoCriticita


class Confronto(StrEnum):
    """Come si confrontano due valori equivalenti (valutazione) e che forma ha il valore."""

    PAESI = "paesi"  # elenco di paesi o città
    MODELLI = "modelli"  # nomi dell'infrastruttura (SaaS, public...)
    SINO = "sino"  # sì / no
    TESTO = "testo"  # breve descrizione
    DATA = "data"
    TELEFONI = "telefoni"
    EMAIL = "email"


@dataclass(frozen=True)
class DefinizioneCampo:
    """Un campo da compilare: cosa chiedere al modello e cosa cercare nei documenti."""

    campo: Campo
    descrizione: str
    formato: str  # formato del valore atteso (da confermare con l'utente)
    regola_assenza: str  # quando il campo è "non trovato"
    query: tuple[str, ...]
    confronto: Confronto = Confronto.TESTO
    famiglia: str = "cloud_data_location"
    tipi_attesi: tuple[str, ...] = (
        "contratto di appalto di servizi",
        "nomina a responsabile del trattamento",
    )


DEFINIZIONI_CLOUD: tuple[DefinizioneCampo, ...] = (
    DefinizioneCampo(
        CampoCloud.SERVICE_COUNTRIES,
        "Paesi da cui il servizio è erogato, supportato o gestito dal fornitore e dai subfornitori.",
        "elenco di paesi separati da punto e virgola (es. \"Italia; Spagna\")",
        "Se il testo non dice da quali paesi si eroga il servizio, il campo è non_trovato. "
        "Non dedurre il paese dalla sede legale del fornitore.",
        (
            "paese e località di erogazione del servizio: service location, place of performance, luogo di esecuzione, sede operativa, centro di supporto",
            "supporto tecnico e assistenza prestati da altri paesi, follow the sun, subfornitori e sub-responsabili con sede in paesi esteri",
        ),
        Confronto.PAESI,
    ),
    DefinizioneCampo(
        CampoCloud.DATA_LOCATIONS,
        "Paesi, regioni o data center in cui i dati sono conservati e trattati, compresi backup e disaster recovery.",
        "elenco di paesi separati da punto e virgola, con il ruolo tra parentesi se noto (es. \"Italia (primario); Irlanda (DR)\")",
        "Se il testo non dice dove stanno i dati, il campo è non_trovato.",
        (
            "localizzazione dei dati: data center, cloud region, availability zone, paese in cui i dati sono conservati e trattati, storage location, processing location, data residency",
            "backup e disaster recovery: backup location, disaster recovery site, replica dei dati, data center secondario, paese del sito di ripristino",
        ),
        Confronto.PAESI,
    ),
    DefinizioneCampo(
        CampoCloud.CLOUD_SERVICE_MODELS,
        "Modello di servizio cloud erogato.",
        "uno o più tra SaaS, PaaS, IaaS separati da punto e virgola",
        "Se il testo non indica il modello di servizio (anche con parole equivalenti come \"Software as a Service\"), è non_trovato.",
        (
            "modello di servizio cloud del fornitore: Software as a Service SaaS, Platform as a Service PaaS, Infrastructure as a Service IaaS, cloud provider, hosting",
        ),
        Confronto.MODELLI,
    ),
    DefinizioneCampo(
        CampoCloud.CLOUD_DEPLOYMENT_MODELS,
        "Modello di deployment del cloud.",
        "uno o più tra private, public, hybrid, community separati da punto e virgola",
        "Se il testo non indica il modello di deployment, è non_trovato.",
        (
            "modello di deployment cloud: private cloud, public cloud, hybrid cloud, community cloud, cloud dedicato o condiviso, virtual private cloud VPC, infrastruttura logicamente isolata",
        ),
        Confronto.MODELLI,
    ),
    DefinizioneCampo(
        CampoCloud.SENSITIVE_DATA_TRANSFER,
        "Se dati sensibili o personali sono trasferiti o accessibili da paesi fuori dall'UE/SEE.",
        "\"sì\" o \"no\", seguito da un breve dettaglio solo nelle note",
        "\"no\" solo se il testo lo afferma esplicitamente (es. divieto di trasferimento fuori UE/SEE "
        "o dati solo in UE senza accessi extra-UE). Se il testo tace, è non_trovato, MAI \"no\".",
        (
            "categorie di dati trattati: dati personali, dati sensibili, dati riservati, confidential data, dati dei clienti, dati dei dipendenti, informazioni bancarie e finanziarie, credenziali",
            "trasferimento internazionale dei dati verso paesi terzi fuori dall'Unione Europea: international transfer, cross-border transfer, third country",
            "accesso remoto ai dati da un altro paese, modifica dei luoghi di trattamento e conservazione, sub-responsabili e sub-processor del fornitore cloud",
        ),
        Confronto.SINO,
    ),
)


DEFINIZIONI = DEFINIZIONI_CLOUD  # nome storico: la prima famiglia implementata


def _d(campo: Campo, famiglia: str, descrizione: str, formato: str, assenza: str, query: tuple[str, ...],
       confronto: Confronto, tipi: tuple[str, ...]) -> DefinizioneCampo:
    return DefinizioneCampo(campo, descrizione, formato, assenza, query, confronto, famiglia, tipi)


_TIPI_CRITICITA = (
    "inherent risk questionnaire", "control assessment questionnaire", "outsourcing determination",
    "compliance determination", "notifica bce",
)
_NON_VALUTARE = " Riporta SOLO ciò che i documenti dichiarano: non valutare tu la criticità né il rischio."
_DESCRIZIONE = "una breve descrizione (una frase)"

DEFINIZIONI_CRITICITA: tuple[DefinizioneCampo, ...] = (
    _d(CampoCriticita.TIPO_NOTIFICA_BCE, "regulatory_criticality",
       "Tipo dell'evento che determina la notifica BCE (nuovo accordo, modifica materiale, rinnovo...).",
       _DESCRIZIONE, "Se i documenti non dicono il tipo di notifica, è non_trovato." + _NON_VALUTARE,
       ("notifica BCE scope of outsourcing notification tipo di notifica notification type nuovo accordo pianificato new planned outsourcing modifica materiale material change rinnovo trasferimento",),
       Confronto.TESTO, _TIPI_CRITICITA),
    _d(CampoCriticita.FUNZIONE_CRITICA_IMPORTANTE, "regulatory_criticality",
       "La funzione esternalizzata è dichiarata critica o importante (FEI) nei documenti.",
       "\"sì\" o \"no\"", "\"no\" solo se un documento dichiara che NON è critica o importante; il silenzio è non_trovato, MAI \"no\"." + _NON_VALUTARE,
       ("funzione critica o importante critical or important function FEI classificazione criticità materialità material outsourcing esternalizzazione materiale confermata preliminare",),
       Confronto.SINO, _TIPI_CRITICITA),
    _d(CampoCriticita.DATA_VALUTAZIONE_CRITICITA, "regulatory_criticality",
       "Data dell'ultima valutazione di criticità o importanza.",
       "una data gg/mm/aaaa", "Se nessun documento riporta la data della valutazione, è non_trovato." + _NON_VALUTARE,
       ("data valutazione criticità criticality assessment date date of last assessment materiality assessment __data__",),
       Confronto.DATA, _TIPI_CRITICITA),
    _d(CampoCriticita.MOTIVI_CRITICITA, "regulatory_criticality",
       "Motivazioni della classificazione di criticità riportate nei documenti.",
       _DESCRIZIONE, "Se i documenti non riportano i motivi, è non_trovato." + _NON_VALUTARE,
       ("motivi della criticità criticality reasons assessment reasons impatto interruzione dipendenza operativa impatto clienti impatto regolamentare",),
       Confronto.TESTO, _TIPI_CRITICITA),
    _d(CampoCriticita.SERVIZIO_NON_CORE, "regulatory_criticality",
       "Qualificazione come non-core support service (art. 1(17) Decisione BCE 2019/322) riportata nei documenti.",
       _DESCRIZIONE, "Se i documenti non dicono nulla sul servizio non core, è non_trovato." + _NON_VALUTARE,
       ("non-core support service servizio di supporto non core articolo 1(17) article 1(17) decisione BCE 2019/322",),
       Confronto.TESTO, _TIPI_CRITICITA),
    _d(CampoCriticita.TIME_CRITICAL, "regulatory_criticality",
       "La funzione supporta operazioni time-critical o richiede disponibilità permanente, come dichiarato nei documenti.",
       "\"sì\" o \"no\"", "\"no\" solo se un documento lo esclude; il silenzio è non_trovato, MAI \"no\"." + _NON_VALUTARE,
       ("time critical operazioni critiche nel tempo permanent availability disponibilità permanente tolleranza all'interruzione",),
       Confronto.SINO, _TIPI_CRITICITA),
    _d(CampoCriticita.RISK_RATING, "regulatory_criticality",
       "Rating di rischio dell'accordo riportato nei documenti (alto, medio, basso o testo).",
       _DESCRIZIONE, "Se i documenti non riportano un rating, è non_trovato." + _NON_VALUTARE,
       ("risk rating alto medio basso valutazione del rischio inherent risk questionnaire IRQ control assessment questionnaire outsourcing determination compliance determination approving body management body",),
       Confronto.TESTO, _TIPI_CRITICITA),
    _d(CampoCriticita.SOSTITUIBILITA_EXIT, "regulatory_criticality",
       "Sostituibilità del fornitore ed eventuale exit strategy descritte nei documenti.",
       _DESCRIZIONE, "Se i documenti non ne parlano, è non_trovato." + _NON_VALUTARE,
       ("sostituibilità substitutability exit strategy exit plan reinternalizzazione fornitore alternativo",),
       Confronto.TESTO, _TIPI_CRITICITA),
    _d(CampoCriticita.OBBLIGHI_REGOLAMENTARI, "regulatory_criticality",
       "Obblighi regolamentari previsti dall'accordo (audit, ispezioni, accesso delle autorità, sub-outsourcing).",
       _DESCRIZIONE, "Se i documenti non ne parlano, è non_trovato." + _NON_VALUTARE,
       ("obblighi regolamentari audit ispezioni diritti di accesso autorità di vigilanza sub-outsourcing",),
       Confronto.TESTO, _TIPI_CRITICITA),
)

_TIPI_CONTATTI = ("governance",)
_Q_CONTATTI = (
    "oversight governance referente responsabile nome cognome ruolo",
    "persona di contatto referente operativo funzione referente",
    "responsabile dell'azienda appaltatrice nominativo e ruolo aziendale",
)
_ASSENZA_CONTATTI = "Se il documento non lo riporta, è non_trovato. Non inventare dati di contatto."

DEFINIZIONI_CONTATTI: tuple[DefinizioneCampo, ...] = (
    _d(CampoContatti.NOME_COGNOME, "contacts", "Nome e cognome del responsabile dell'azienda appaltata (il fornitore).",
       "nome e cognome", _ASSENZA_CONTATTI, _Q_CONTATTI, Confronto.TESTO, _TIPI_CONTATTI),
    _d(CampoContatti.RUOLO, "contacts", "Ruolo del responsabile nell'azienda appaltata.",
       "testo breve", _ASSENZA_CONTATTI, _Q_CONTATTI[:1] + _Q_CONTATTI[2:], Confronto.TESTO, _TIPI_CONTATTI),
    _d(CampoContatti.TELEFONO, "contacts", "Recapiti telefonici del responsabile; possono essere più di uno.",
       "uno o più numeri con prefisso +39, separati da punto e virgola", _ASSENZA_CONTATTI,
       ("recapito telefonico telefono cellulare del referente __telefono__",), Confronto.TELEFONI, _TIPI_CONTATTI),
    _d(CampoContatti.EMAIL, "contacts", "Indirizzi email del responsabile; possono essere più di uno.",
       "uno o più indirizzi email separati da punto e virgola", _ASSENZA_CONTATTI,
       ("indirizzo e-mail casella e-mail del referente __email__",), Confronto.EMAIL, _TIPI_CONTATTI),
    _d(CampoContatti.INDIRIZZO, "contacts", "Indirizzo di business: la sede del committente (il cliente), non del fornitore.",
       "via, numero civico, CAP, città", _ASSENZA_CONTATTI,
       ("indirizzo della sede del committente contatto per le notifiche",), Confronto.TESTO, _TIPI_CONTATTI),
)

DEFINIZIONI_TUTTE: tuple[DefinizioneCampo, ...] = (*DEFINIZIONI_CLOUD, *DEFINIZIONI_CRITICITA, *DEFINIZIONI_CONTATTI)


def definizione(campo: Campo) -> DefinizioneCampo:
    """Definizione del campo."""
    return next(d for d in DEFINIZIONI_TUTTE if d.campo is campo)


def definizione_per_nome(nome: str) -> DefinizioneCampo | None:
    """Definizione dal nome del campo (come salvato nei casi), None se sconosciuto."""
    return next((d for d in DEFINIZIONI_TUTTE if d.campo.value == nome), None)


def catalogo(definizioni: Sequence[DefinizioneCampo]) -> CatalogoFamiglie:
    """Catalogo per `core`: un gruppo per campo, con i tipi di documento attesi."""
    return crea_catalogo([Famiglia(d.campo.value, d.query, d.tipi_attesi) for d in definizioni])


def catalogo_cloud() -> CatalogoFamiglie:
    """Catalogo dei soli campi cloud."""
    return catalogo(DEFINIZIONI_CLOUD)
