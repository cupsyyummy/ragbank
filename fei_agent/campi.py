"""Definizione dei cinque campi cloud: istruzioni per l'agente e query di ricerca.

Le query sono generiche (nessun nome reale). Ogni campo è un gruppo della ricerca, così una
sola chiamata a `core.ricerca.cerca` serve tutti gli agenti.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from core.famiglie import CatalogoFamiglie, Famiglia, crea_catalogo
from fei_agent.schemi import (
    Campo, CampoClausola, CampoCloud, CampoContatti, CampoContratto, CampoCriticita, CampoInterno, CampoParti,
    CampoValutazione,
)


class Confronto(StrEnum):
    """Come si confrontano due valori equivalenti (valutazione) e che forma ha il valore."""

    PAESI = "paesi"  # elenco di paesi o città
    MODELLI = "modelli"  # nomi dell'infrastruttura (SaaS, public...)
    SINO = "sino"  # sì / no
    TESTO = "testo"  # breve descrizione
    DATA = "data"
    TELEFONI = "telefoni"
    EMAIL = "email"
    NOMI = "nomi"  # elenco di nomi di aziende
    GIORNI = "giorni"  # numero di giorni
    NUMERO = "numero"  # importo o quantità
    OPZIONI = "opzioni"  # una o più opzioni fisse del modulo, separate da punto e virgola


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
    # Campo che non sta nei contratti (indicazione dell'utente): sempre "non trovato", senza ricerca né modello
    non_nei_contratti: bool = False
    # Accettato solo se i documenti lo dichiarano esplicitamente (stato "fatto"): mai dedotto
    solo_dichiarato: bool = False
    # Espressioni (regex) di cui almeno una deve comparire in una citazione: senza, il valore non è documentato
    # per quel campo (es. la valutazione ICT non si accetta se la citazione non parla di ICT)
    termini_pertinenti: tuple[str, ...] = ()
    dato_personale: bool = False  # non si scrive nei riepiloghi di dettaglio
    chiamata_separata: bool = False  # estratto con una chiamata propria (le cinque valutazioni indipendenti)
    opzioni: tuple[str, ...] = ()  # opzioni ammesse dal modulo (campi a scelta fissa): il revisore le controlla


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
        "uno o più tra SaaS, PaaS, IaaS, Other separati da punto e virgola; \"Not applicable\" solo se il testo dice che il servizio non è cloud",
        "Se il testo non indica il modello di servizio (anche con parole equivalenti come \"Software as a Service\"), è non_trovato.",
        (
            "modello di servizio cloud del fornitore: Software as a Service SaaS, Platform as a Service PaaS, Infrastructure as a Service IaaS, cloud provider, hosting",
        ),
        Confronto.MODELLI,
    ),
    DefinizioneCampo(
        CampoCloud.CLOUD_DEPLOYMENT_MODELS,
        "Modello di deployment del cloud.",
        "uno o più tra private, public, hybrid, community separati da punto e virgola; \"Not applicable\" solo se il testo dice che il servizio non è cloud",
        "Se il testo non indica il modello di deployment, è non_trovato.",
        (
            "modello di deployment cloud: private cloud, public cloud, hybrid cloud, community cloud, cloud dedicato o condiviso, virtual private cloud VPC, infrastruttura logicamente isolata",
        ),
        Confronto.MODELLI,
    ),
    DefinizioneCampo(
        CampoCloud.SENSITIVE_DATA_TRANSFER,
        "Dati riservati, personali o comunque sensibili saranno trasferiti fuori dai locali dell'istituzione "
        "che esternalizza (campo 21 del modulo BCE: non riguarda l'UE/SEE ma i locali della banca).",
        "\"sì\" o \"no\", seguito da un breve dettaglio solo nelle note",
        "\"sì\" se il testo dice che il fornitore o un subfornitore conserva, tratta o accede ai dati fuori dai locali "
        "della banca (data center del fornitore, cloud, hosting, accesso remoto). \"no\" solo se il testo afferma "
        "esplicitamente che i dati restano nei locali della banca. Se il testo tace, è non_trovato, MAI \"no\". "
        "Non dedurre \"sì\" dal solo fatto che il servizio è in cloud: serve una frase sui dati.",
        (
            "categorie di dati trattati: dati personali, dati sensibili, dati riservati, confidential data, dati dei clienti, dati dei dipendenti, informazioni bancarie e finanziarie, credenziali",
            "dati conservati e trattati dal fornitore fuori dai locali della banca: data center del fornitore, hosting, cloud, trasferimento dei dati, accesso remoto ai dati da parte del fornitore o dei subfornitori",
            "i dati restano presso i locali del committente, installazione on premise, dati non trasferiti all'esterno",
        ),
        Confronto.SINO,
        solo_dichiarato=True,  # anche "sì": una deduzione (es. da "in ambito cloud") non basta (prova del 16/12)
    ),
)


DEFINIZIONI = DEFINIZIONI_CLOUD  # nome storico: la prima famiglia implementata


def _d(campo: Campo, famiglia: str, descrizione: str, formato: str, assenza: str, query: tuple[str, ...],
       confronto: Confronto, tipi: tuple[str, ...], **extra: object) -> DefinizioneCampo:
    return DefinizioneCampo(campo, descrizione, formato, assenza, query, confronto, famiglia, tipi, **extra)  # type: ignore[arg-type]


_TIPI_CRITICITA = (
    "inherent risk questionnaire", "control assessment questionnaire", "outsourcing determination",
    "compliance determination", "notifica bce",
)
_NON_VALUTARE = " Riporta SOLO ciò che i documenti dichiarano: non valutare tu la criticità né il rischio."
_DESCRIZIONE = "una breve descrizione (una frase)"

DEFINIZIONI_CRITICITA: tuple[DefinizioneCampo, ...] = (
    _d(CampoCriticita.TIPO_NOTIFICA_BCE, "regulatory_criticality",
       "Ambito della notifica BCE: una delle quattro opzioni del modulo.",
       "una sola tra: \"Nuovo accordo pianificato di funzione critica o importante\"; \"La funzione ha o avrà carattere critico o "
       "importante\"; \"Modifiche materiali all'accordo esistente\"; \"Eventi gravi relativi all'accordo\"", "Se i documenti non dicono il tipo di notifica, è non_trovato." + _NON_VALUTARE,
       ("notifica BCE scope of outsourcing notification tipo di notifica notification type nuovo accordo pianificato new planned outsourcing modifica materiale material change rinnovo trasferimento",),
       Confronto.TESTO, _TIPI_CRITICITA),
    _d(CampoCriticita.FUNZIONE_CRITICA_IMPORTANTE, "regulatory_criticality",
       "La funzione esternalizzata è dichiarata critica o importante (FEI) nei documenti.",
       "\"sì\" o \"no\"", "\"no\" solo se un documento dichiara che NON è critica o importante; il silenzio è non_trovato, MAI \"no\"." + _NON_VALUTARE,
       ("funzione critica o importante critical or important function FEI classificazione criticità materialità material outsourcing esternalizzazione materiale confermata preliminare",),
       Confronto.SINO, _TIPI_CRITICITA, solo_dichiarato=True),
    _d(CampoCriticita.DATA_VALUTAZIONE_CRITICITA, "regulatory_criticality",
       "Data dell'ultima valutazione di criticità o importanza.",
       "una data nel formato AAAA-MM-GG (come nel modulo BCE)", "Se nessun documento riporta la data della valutazione, è non_trovato." + _NON_VALUTARE,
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
       Confronto.SINO, _TIPI_CRITICITA, solo_dichiarato=True),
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

# ---------------------------------------------------------------- parti (corporate_parties)

_TIPI_PARTI = ("contratto di appalto di servizi", "notifica bce")
_NON_NEI_CONTRATTI = "Non è nei contratti (indicazione dell'utente): sempre non trovato, nessuna estrazione."
_NOME_AZIENDA = "denominazione legale dell'azienda (nome e forma giuridica)"
_ELENCO_AZIENDE = "denominazioni legali separate da punto e virgola"
_ASSENZA_PARTI = "Se il testo non nomina l'azienda richiesta con quel ruolo, è non_trovato. Non confondere i ruoli (banca, fornitore, subfornitore, gruppo)."


def _nn(campo: Campo, famiglia: str, descrizione: str) -> DefinizioneCampo:
    """Campo che non sta nei contratti: nessuna query, nessuna estrazione."""
    return _d(campo, famiglia, descrizione, "-", _NON_NEI_CONTRATTI, (), Confronto.TESTO, (), non_nei_contratti=True)


DEFINIZIONI_PARTI: tuple[DefinizioneCampo, ...] = (
    _d(CampoParti.ISTITUZIONE_NOTIFICANTE, "corporate_parties",
       "Banca che invia la notifica (istituzione notificante): la parte che nel contratto è la Banca, il Committente o il Cliente.",
       _NOME_AZIENDA, _ASSENZA_PARTI,
       ("parti del contratto: banca committente, Customer, Bank, istituzione notificante, submitting institution",),
       Confronto.NOMI, _TIPI_PARTI),
    _d(CampoParti.ENTITA_FIRMATARIE, "corporate_parties",
       "Entità che firmano l'accordo con il fornitore (lato banca).",
       _ELENCO_AZIENDE, _ASSENZA_PARTI + " Il blocco firme riporta persone: serve l'entità, non la persona.",
       ("firmatari del contratto: entità che sottoscrivono l'accordo con il fornitore, in persona del legale rappresentante",),
       Confronto.NOMI, _TIPI_PARTI),
    _d(CampoParti.ENTITA_COPERTE, "corporate_parties",
       "Entità vigilate che ricevono effettivamente il servizio (Legal Entity Receiving the Service). Un elenco di società del gruppo o di potenziali beneficiari NON basta.",
       _ELENCO_AZIENDE, _ASSENZA_PARTI,
       ("entità vigilate coperte dall'accordo, Legal Entity Receiving the Service, società beneficiarie, destinatari del servizio",),
       Confronto.NOMI, _TIPI_PARTI),
    _d(CampoParti.FORNITORE_DENOMINAZIONE, "corporate_parties",
       "Ragione sociale e forma giuridica del fornitore (service provider, appaltatore).",
       _NOME_AZIENDA, _ASSENZA_PARTI + " \"il Fornitore è la società indicata in epigrafe\" non contiene il nome.",
       ("fornitore, service provider, Supplier, appaltatore: denominazione legale, ragione sociale, forma giuridica S.p.A. S.r.l.",),
       Confronto.NOMI, _TIPI_PARTI),
    _d(CampoParti.FORNITORE_PAESE_SEDE, "corporate_parties",
       "Paese della sede (headquarters) del fornitore.",
       "nome del paese", _ASSENZA_PARTI,
       ("sede legale del fornitore, registered office, headquarters, paese della sede",),
       Confronto.PAESI, _TIPI_PARTI),
    _d(CampoParti.CAPOGRUPPO_FORNITORE, "corporate_parties",
       "Capogruppo (ultimate parent) del fornitore, se i documenti la indicano.",
       _NOME_AZIENDA, _ASSENZA_PARTI,
       ("capogruppo del fornitore, società controllante, ultimate parent undertaking, gruppo societario",),
       Confronto.NOMI, _TIPI_PARTI),
    _d(CampoParti.CAPOGRUPPO_PAESE, "corporate_parties",
       "Paese della capogruppo (ultimate parent) del fornitore, se i documenti la indicano.",
       "nome del paese", _ASSENZA_PARTI,
       ("capogruppo del fornitore, società controllante, ultimate parent, paese della capogruppo",),
       Confronto.PAESI, _TIPI_PARTI),
    _d(CampoParti.SUBFORNITORI, "corporate_parties",
       "Subfornitori o subappaltatori del fornitore indicati nei documenti (non il fornitore principale).",
       _ELENCO_AZIENDE, _ASSENZA_PARTI,
       ("subfornitori e subappaltatori, subcontractor, sub-provider: denominazione, sede, paese, ruolo nella fornitura",),
       Confronto.NOMI, _TIPI_PARTI),
    _nn(CampoParti.ENTITA_FIRMATARIA_NON_ELENCATA, "corporate_parties", "Entità firmataria non elencata tra quelle coperte."),
    _nn(CampoParti.ORGANO_DECISIONALE, "corporate_parties", "Organo che ha approvato l'accordo (decision body)."),
    _nn(CampoParti.FORNITORE_LEI, "corporate_parties", "LEI del fornitore."),
    _nn(CampoParti.FORNITORE_REGISTRAZIONE, "corporate_parties", "Numero di registrazione societaria del fornitore."),
    _nn(CampoParti.FORNITORE_AUTORITA, "corporate_parties", "Autorità competente sul fornitore."),
    _nn(CampoParti.RELAZIONE_GRUPPO, "corporate_parties", "Relazione di gruppo tra banca e fornitore (intragruppo o esterno)."),
)

# ---------------------------------------------------------------- date e preavvisi (contract_date_notice)

_TIPI_CONTRATTO = ("contratto di appalto di servizi",)
_ASSENZA_DATA = "Se il testo non riporta la data (scritta, non da calcolare), è non_trovato."
_GIORNI = "il solo numero di giorni (es. \"90\")"
_ASSENZA_GIORNI = (
    "Se il preavviso della parte indicata non è scritto, è non_trovato (il preavviso dell'altra parte non vale). "
    "Se il testo lo esprime in mesi o settimane, riporta il numero di giorni convertito (mese = 30 giorni) con stato "
    "\"inferenza\" e scrivi l'unità originale nelle note. Un termine di diffida o di risoluzione NON è un preavviso."
)

DEFINIZIONI_CONTRATTO: tuple[DefinizioneCampo, ...] = (
    _d(CampoContratto.DATA_STIPULA, "contract_date_notice", "Data di stipula (sottoscrizione) del contratto.",
       "una data nel formato AAAA-MM-GG (come nel modulo BCE)", _ASSENZA_DATA,
       ("durata e recesso del contratto stipulato in data __data__ data di inizio e data di fine __data__",),
       Confronto.DATA, _TIPI_CONTRATTO),
    _d(CampoContratto.DATA_DECORRENZA, "contract_date_notice", "Data di decorrenza: inizio dell'efficacia del contratto.",
       "una data nel formato AAAA-MM-GG (come nel modulo BCE)", _ASSENZA_DATA,
       ("il contratto decorre e ha efficacia dal __data__ fino alla scadenza del __data__",),
       Confronto.DATA, _TIPI_CONTRATTO),
    _d(CampoContratto.DATA_SCADENZA, "contract_date_notice", "Data di scadenza del periodo iniziale.",
       "una data nel formato AAAA-MM-GG (come nel modulo BCE)", _ASSENZA_DATA,
       ("il contratto decorre e ha efficacia dal __data__ fino alla scadenza del __data__",
        "durata del contratto e scadenza del periodo iniziale"),
       Confronto.DATA, _TIPI_CONTRATTO),
    _d(CampoContratto.PREAVVISO_USCITA_ISTITUZIONE_GIORNI, "contract_date_notice",
       "Preavviso più breve, in giorni, con cui la banca può terminare il contratto (tra disdetta e recesso).",
       _GIORNI, _ASSENZA_GIORNI + " Se ci sono più preavvisi per la banca (disdetta, recesso), riporta il più breve e cita tutte le clausole.",
       ("disdetta e mancato rinnovo del contratto con preavviso prima della scadenza",
        "recesso della Banca e del fornitore con preavviso di giorni o mesi"),
       Confronto.GIORNI, _TIPI_CONTRATTO),
    _d(CampoContratto.PREAVVISO_USCITA_FORNITORE_GIORNI, "contract_date_notice",
       "Preavviso più breve, in giorni, con cui il fornitore può terminare il contratto (tra disdetta e recesso).",
       _GIORNI, _ASSENZA_GIORNI + " Se ci sono più preavvisi per il fornitore (disdetta, recesso), riporta il più breve e cita tutte le clausole.",
       ("disdetta e mancato rinnovo del contratto con preavviso prima della scadenza",
        "recesso della Banca e del fornitore con preavviso di giorni o mesi"),
       Confronto.GIORNI, _TIPI_CONTRATTO),
    _d(CampoContratto.CATEGORIA_FUNZIONE, "contract_date_notice",
       "Categoria della funzione esternalizzata, che riflette la natura della funzione.",
       "testo breve", "Se i documenti non indicano la categoria o la natura della funzione, è non_trovato.",
       ("descrizione dei servizi forniti e della funzione esternalizzata, categoria della funzione",),
       Confronto.TESTO, _TIPI_CONTRATTO),
    _d(CampoContratto.DESCRIZIONE_FUNZIONE, "contract_date_notice",
       "Descrizione della funzione affidata al fornitore.",
       "una o due frasi", "Se i documenti non descrivono la funzione o il servizio, è non_trovato.",
       ("descrizione dei servizi forniti e della funzione esternalizzata",),
       Confronto.TESTO, _TIPI_CONTRATTO),
    _d(CampoContratto.DESCRIZIONE_MODIFICHE_MATERIALI, "contract_date_notice",
       "Descrizione delle modifiche materiali all'accordo esistente, solo se i documenti le riportano.",
       "una o due frasi", "Se i documenti non descrivono modifiche materiali all'accordo, è non_trovato.",
       ("modifiche materiali all'accordo esistente, variazione del contratto, addendum, modifica dei servizi",),
       Confronto.TESTO, _TIPI_CONTRATTO),
    _d(CampoContratto.DESCRIZIONE_EVENTI_GRAVI, "contract_date_notice",
       "Descrizione degli eventi gravi relativi all'accordo e del loro impatto sulla funzione, solo se i documenti li riportano.",
       "una o due frasi", "Se i documenti non descrivono eventi gravi, è non_trovato.",
       ("eventi gravi incidenti con impatto materiale sulla continuità della funzione esternalizzata",),
       Confronto.TESTO, _TIPI_CONTRATTO),
    _d(CampoContratto.RIFERIMENTO_INTERNO, "contract_date_notice",
       "Riferimento interno: codice identificativo di una persona (Engagement ID o simile). Numeri di articolo, pagina o protocollo NON lo sono.",
       "il codice così come scritto", "Se il codice non compare, è non_trovato. Non inventarlo.",
       ("numero e riferimento del contratto engagement ID riferimento interno codice identificativo della persona",),
       Confronto.TESTO, _TIPI_CONTRATTO, dato_personale=True),
    _nn(CampoContratto.DATA_PROSSIMO_RINNOVO, "contract_date_notice", "Data del prossimo rinnovo."),
)

# ---------------------------------------------------------------- clausole del contratto (seconda metà del modulo)

_TIPI_CLAUSOLE = ("contratto di appalto di servizi",)
_ASSENZA_CLAUSOLA = (
    "Se il contratto non tratta l'argomento, è non_trovato. \"no\" solo se il contratto afferma esplicitamente "
    "il contrario; il silenzio non è mai \"no\"."
)
_SINO_CLAUSOLA = "\"sì\" o \"no\"; la clausola nelle citazioni"


def _opzioni(*voci: str) -> str:
    return "una o più tra, separate da punto e virgola e scritte esattamente così: " + "; ".join(voci)


DEFINIZIONI_CLAUSOLE: tuple[DefinizioneCampo, ...] = (
    _d(CampoClausola.LEGGE_APPLICABILE, "contract_clauses", "Legge che regola l'accordo di esternalizzazione.",
       "nome della legge o dell'ordinamento", _ASSENZA_CLAUSOLA,
       ("legge applicabile al contratto, governing law, foro competente",), Confronto.TESTO, _TIPI_CLAUSOLE),
    _d(CampoClausola.COSTO_ANNUO_STIMATO_EUR, "contract_clauses", "Costo annuo stimato dell'accordo, in EUR.",
       "solo il numero in euro (es. \"125000\")", _ASSENZA_CLAUSOLA + " Non sommare né stimare: solo un importo annuo scritto.",
       ("corrispettivo annuo importo canone costo annuale del servizio in euro",), Confronto.NUMERO, _TIPI_CLAUSOLE),
    _d(CampoClausola.CLAUSOLE_RISCHI_SPECIFICI, "contract_clauses",
       "Il contratto contiene clausole che affrontano rischi specifici legati al fornitore.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("clausole sui rischi specifici del fornitore, rischio, responsabilità, garanzie, penali",), Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.CONTRATTO_STANDARD_FORNITORE, "contract_clauses",
       "Il contratto è un contratto standard predisposto dal fornitore.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("contratto standard predisposto dal fornitore, condizioni generali del fornitore, contratto non negoziato",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.SICUREZZA_REQUISITI, "contract_clauses",
       "Cosa il contratto garantisce in materia di sicurezza fisica e dei dati e dei sistemi.",
       _opzioni("Appropriate IT security standards", "Data and system security requirements as defined by the institution",
                "Data protection laws and regulations applicable to the institution", "Requirements for penetration testing",
                "Requirements to document operational and security incident handling procedures including escalation and reporting"),
       _ASSENZA_CLAUSOLA + " Scegli solo le opzioni che il contratto prevede esplicitamente.",
       ("sicurezza dei dati e dei sistemi: standard di sicurezza IT, penetration test, gestione degli incidenti di sicurezza, protezione dei dati personali",),
       Confronto.OPZIONI, _TIPI_CLAUSOLE),
    _d(CampoClausola.SUBAPPALTO_CONTRATTUALE, "contract_clauses", "Come il contratto regola il subappalto.",
       "una sola tra: generally permitted; generally prohibited; not clarified; permitted and prohibited for certain functions; "
       "permitted for certain activities; prohibited for certain activities",
       "Se il contratto non regola il subappalto, è non_trovato (non \"not clarified\", che richiede un testo ambiguo da citare).",
       ("subappalto e subfornitori: autorizzazione, divieto, subappalto consentito o vietato per alcune attività",),
       Confronto.OPZIONI, _TIPI_CLAUSOLE),
    _d(CampoClausola.PARTI_MATERIALI_SUBAPPALTATE, "contract_clauses",
       "Parti materiali dell'accordo sono subappaltate.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("parti materiali del servizio affidate a subappaltatori, subfornitori che eseguono attività essenziali",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.DIRITTI_AUDIT_ACCESSO, "contract_clauses",
       "A chi il contratto concede il diritto illimitato di ispezione, audit e accesso alle informazioni.",
       _opzioni("The supervised institution and any other person appointed by the institution",
                "Competent authorities (incl. resolution authorities) and any other person appointed by such authorities"),
       _ASSENZA_CLAUSOLA,
       ("diritti di audit, ispezione e accesso alle informazioni della banca e delle autorità di vigilanza presso il fornitore e i subfornitori",),
       Confronto.OPZIONI, _TIPI_CLAUSOLE),
    _d(CampoClausola.SLA_DEFINITI, "contract_clauses",
       "Il contratto definisce livelli di servizio (SLA) con obiettivi quantitativi e qualitativi precisi.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("livelli di servizio SLA obiettivi di performance quantitativi e qualitativi, penali per il mancato rispetto",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.OBBLIGHI_REPORTING, "contract_clauses",
       "Il contratto prevede obblighi di segnalazione del fornitore verso la banca (sviluppi rilevanti, incidenti gravi).",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("obblighi di comunicazione e reporting del fornitore alla banca su incidenti e sviluppi con impatto rilevante",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.DIRITTO_MONITORAGGIO, "contract_clauses",
       "Il contratto dà alla banca il diritto di monitorare le prestazioni del fornitore.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("diritto della banca di monitorare le prestazioni del fornitore, verifiche, controlli periodici",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.STRUMENTI_MONITORAGGIO, "contract_clauses",
       "Strumenti con cui la banca monitora il fornitore, se il contratto li prevede.",
       _opzioni("Performance reports from the service provider", "Key performance indicators", "Key control indicators",
                "Service delivery reports", "Self-certification", "Independent reviews", "Reports on business continuity measures",
                "Testing reports", "Other relevant information"),
       _ASSENZA_CLAUSOLA,
       ("strumenti di monitoraggio del fornitore: report sulle prestazioni, indicatori chiave KPI KCI, autocertificazione, verifiche indipendenti",),
       Confronto.OPZIONI, _TIPI_CLAUSOLE),
    _d(CampoClausola.SOSTITUIBILITA_ESITO, "contract_clauses",
       "Esito della valutazione di sostituibilità del fornitore, SOLO se un documento lo dichiara.",
       "una sola tra: Easy; Difficult; Impossible", _ASSENZA_CLAUSOLA + " È una valutazione: non dedurla dal contratto.",
       ("sostituibilità del fornitore: facile, difficile, impossibile da sostituire",),
       Confronto.OPZIONI, _TIPI_CLAUSOLE, solo_dichiarato=True),
    _d(CampoClausola.FORNITORI_ALTERNATIVI, "contract_clauses",
       "Fornitori alternativi indicati nei documenti.",
       _ELENCO_AZIENDE, "Se i documenti non nominano fornitori alternativi, è non_trovato.",
       ("fornitori alternativi sul mercato, altri fornitori in grado di prestare il servizio",),
       Confronto.NOMI, _TIPI_CLAUSOLE),
    _d(CampoClausola.CONTINUITA_OPERATIVA, "contract_clauses",
       "Banca e fornitore hanno piani di continuità operativa e di emergenza regolarmente testati.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("continuità operativa, business continuity, disaster recovery, piani di emergenza testati regolarmente",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.STRATEGIA_USCITA, "contract_clauses",
       "Il contratto prevede una strategia o un piano di uscita documentato.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("strategia di uscita, exit plan, piano di uscita, cessazione del contratto e reinternalizzazione",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.OBBLIGHI_TRANSIZIONE, "contract_clauses",
       "Il contratto fissa gli obblighi del fornitore e un periodo di transizione adeguato in caso di trasferimento del servizio.",
       _SINO_CLAUSOLA, _ASSENZA_CLAUSOLA,
       ("assistenza alla cessazione e uscita dal contratto con transizione dei servizi, periodo di transizione, restituzione dei dati",),
       Confronto.SINO, _TIPI_CLAUSOLE),
    _d(CampoClausola.DIRITTI_RECESSO_ISTITUZIONE, "contract_clauses",
       "Casi in cui il contratto dà alla banca il diritto di recedere.",
       _opzioni("Breach of law, regulations or contractual provisions", "In case of undue sub-contracting",
                "In case a sub-contractor has material effects on the function contracted to the third party provider or would lead to a material increase of risk",
                "Identification of impediments that could impair the performance of the service provider",
                "Material changes affecting the third party arrangement or the service provider",
                "Weaknesses in the management and security of data or information",
                "Upon instruction by the institution's competent authority"),
       _ASSENZA_CLAUSOLA + " Scegli solo i casi che il contratto prevede esplicitamente.",
       ("recesso e risoluzione per violazione di legge o del contratto, subappalto indebito, istruzione dell'autorità di vigilanza, debolezze nella sicurezza dei dati",),
       Confronto.OPZIONI, _TIPI_CLAUSOLE),
)

# Le opzioni ammesse si leggono da `formato` (unica fonte): il revisore controlla che il valore ne usi solo di valide
DEFINIZIONI_CLAUSOLE = tuple(
    replace(d, opzioni=tuple(d.formato.split(": ", 1)[1].split("; "))) if d.confronto is Confronto.OPZIONI else d
    for d in DEFINIZIONI_CLAUSOLE
)

# ---------------------------------------------------------------- valutazioni interne (non nei contratti)

DEFINIZIONI_INTERNE: tuple[DefinizioneCampo, ...] = (
    _nn(CampoInterno.VIGILANZA_CONDIZIONI, "valutazioni_interne", "Le condizioni di vigilanza si applicano alle funzioni e sono rispettate dal fornitore."),
    _nn(CampoInterno.TERMINI_CONTRATTO, "valutazioni_interne", "I termini del contratto sono stati rivisti e rispettano le norme (valutazione legale della banca)."),
    _nn(CampoInterno.RISCHI_VALUTATI, "valutazioni_interne", "I rischi sono stati valutati, documentati e comunicati all'organo decisionale."),
    _nn(CampoInterno.IMPATTO_RISCHIO_OPERATIVO, "valutazioni_interne", "L'impatto potenziale sul rischio operativo è stato valutato."),
    _nn(CampoInterno.ESITO_RISCHIO_NELLA_DECISIONE, "valutazioni_interne", "L'esito della valutazione del rischio è stato considerato nella decisione."),
    _nn(CampoInterno.SCENARI_RISCHIO, "valutazioni_interne", "La valutazione del rischio include scenari di eventi, anche operativi gravi."),
    _nn(CampoInterno.COSTI_BENEFICI, "valutazioni_interne", "La valutazione del rischio considera costi e benefici attesi."),
    _nn(CampoInterno.RISCHI_SUBAPPALTO, "valutazioni_interne", "I rischi di subappalto o di catena lunga e complessa sono riflessi nella valutazione."),
    _nn(CampoInterno.ASPETTATIVE_DATI_SISTEMI, "valutazioni_interne", "La valutazione del rischio identifica le aspettative su dati, sistemi e luogo del fornitore."),
    _nn(CampoInterno.VALUTAZIONE_RISCHIO_AGGIORNATA, "valutazioni_interne", "La valutazione del rischio è aggiornata e comunicata all'organo di gestione."),
    _nn(CampoInterno.CONFLITTI_INTERESSE, "valutazioni_interne", "La banca ha individuato conflitti di interesse rilevanti."),
    _nn(CampoInterno.SELEZIONE_FORNITORE, "valutazioni_interne", "Il processo di selezione e valutazione del fornitore è documentato e idoneo."),
    _nn(CampoInterno.DUE_DILIGENCE, "valutazioni_interne", "Descrizione delle aree e dei fattori considerati nella due diligence."),
    _nn(CampoInterno.MISURE_PROTEZIONE_DATI, "valutazioni_interne", "Il fornitore attua misure adeguate per proteggere i dati (valutazione della banca)."),
    _nn(CampoInterno.DATA_ULTIMO_AUDIT, "valutazioni_interne", "Data dell'ultimo audit sul fornitore (validata dall'Audit)."),
    _nn(CampoInterno.DATA_PROSSIMO_AUDIT, "valutazioni_interne", "Data del prossimo audit sul fornitore (validata dall'Audit)."),
    _nn(CampoInterno.DATA_ULTIMO_REPORT_MONITORAGGIO, "valutazioni_interne", "Data del più recente report di monitoraggio."),
)

# ---------------------------------------------------------------- cinque valutazioni separate
# Ogni valutazione ha le sue ricerche e il suo agente: nessuna vede la risposta di un'altra, né è usata
# come risposta automatica per un'altra. Riportano evidenze nei documenti, non pareri.

_TIPI_VALUTAZIONI = (*_TIPI_CRITICITA, "contratto di appalto di servizi")
_SOLO_EVIDENZE = (
    " Valuta SOLO da questa domanda e dai passaggi: non dedurre dalla risposta ad altre domande. L'assenza di evidenza "
    "è non_trovato, mai \"no\"; \"no\" solo se un documento lo afferma. Nessun parere di conformità."
)
_SINO_BREVE = "\"sì\" o \"no\"; il motivo in una frase nelle note"

DEFINIZIONI_VALUTAZIONI: tuple[DefinizioneCampo, ...] = (
    _d(CampoValutazione.OUTSOURCING, "valutazioni",
       "Evidenza che l'accordo sia una esternalizzazione (outsourcing): una funzione della banca affidata a un fornitore terzo.",
       _SINO_BREVE, "Se nei documenti non c'è evidenza di una funzione della banca affidata al fornitore, è non_trovato." + _SOLO_EVIDENZE,
       ("esternalizzazione outsourcing funzione della banca affidata a un fornitore terzo, qualificazione dell'accordo come outsourcing",
        "outsourcing determination: l'accordo costituisce una esternalizzazione, prestazione che la banca svolgerebbe internamente"),
       Confronto.SINO, _TIPI_VALUTAZIONI),
    _d(CampoValutazione.ICT, "valutazioni",
       "Evidenza che il servizio sia un servizio ICT (tecnologie dell'informazione e della comunicazione).",
       _SINO_BREVE, "Se nei documenti non c'è evidenza che il servizio sia ICT, è non_trovato." + _SOLO_EVIDENZE,
       ("servizio ICT tecnologie dell'informazione e della comunicazione servizi informatici applicativi infrastruttura digitale",),
       Confronto.SINO, _TIPI_VALUTAZIONI,
       termini_pertinenti=(r"\bICT\b", r"informatic", r"informazione e della comunicazione", r"information and communication")),
    _d(CampoValutazione.CLOUD, "valutazioni",
       "Evidenza che il servizio sia un servizio cloud.",
       _SINO_BREVE, "Se nei documenti non c'è evidenza che il servizio sia erogato in cloud, è non_trovato." + _SOLO_EVIDENZE,
       ("servizio erogato in cloud: Software as a Service SaaS, PaaS, IaaS, cloud pubblico privato ibrido, cloud provider, regione cloud",),
       Confronto.SINO, _TIPI_VALUTAZIONI),
    _d(CampoValutazione.CRITICITA_IMPORTANZA, "valutazioni",
       "Se i documenti dichiarano la funzione critica o importante. Non valutare tu la criticità: riporta solo la dichiarazione.",
       _SINO_BREVE, "Il silenzio è non_trovato: solo una dichiarazione esplicita dei documenti vale, mai una deduzione." + _SOLO_EVIDENZE,
       ("funzione critica o importante critical or important function FEI classificazione criticità materialità esternalizzazione materiale",),
       Confronto.SINO, _TIPI_VALUTAZIONI, solo_dichiarato=True),
    _d(CampoValutazione.APPLICABILITA_NORMATIVA, "valutazioni",
       "Norme che i documenti stessi dichiarano applicabili all'accordo (es. DORA, GDPR, orientamenti EBA).",
       "elenco di norme separate da punto e virgola (formato da confermare)",
       "Se i documenti non dichiarano quali norme si applicano, è non_trovato: non elencare norme per conoscenza tua." + _SOLO_EVIDENZE,
       ("normativa applicabile all'accordo: DORA Regolamento (UE) 2022/2554, GDPR, orientamenti EBA sull'esternalizzazione, disciplina applicabile",),
       Confronto.NOMI, _TIPI_VALUTAZIONI, solo_dichiarato=True),
)

# Le valutazioni restano indipendenti: ognuna ha la sua chiamata, mai raggruppata con altri campi
DEFINIZIONI_VALUTAZIONI = tuple(replace(d, chiamata_separata=True) for d in DEFINIZIONI_VALUTAZIONI)

DEFINIZIONI_CONTATTI = tuple(replace(d, dato_personale=True) for d in DEFINIZIONI_CONTATTI)  # dati personali

DEFINIZIONI_TUTTE: tuple[DefinizioneCampo, ...] = (
    *DEFINIZIONI_CLOUD, *DEFINIZIONI_CRITICITA, *DEFINIZIONI_CONTATTI, *DEFINIZIONI_PARTI, *DEFINIZIONI_CONTRATTO,
    *DEFINIZIONI_CLAUSOLE, *DEFINIZIONI_INTERNE, *DEFINIZIONI_VALUTAZIONI,
)


# Testo del campo nel modulo BCE ufficiale (foto del 15/12), mostrato nella bozza accanto al nome interno
ETICHETTE_MODULO: dict[str, str] = {
    "istituzione_notificante": "Name of the institution submitting the notification",
    "entita_firmatarie": "List of all entities that sign the Third Party arrangement",
    "entita_firmataria_non_elencata": "The entity signing the contract is not contained in the above dropdown menu",
    "organo_decisionale": "Decision-making body",
    "entita_coperte": "List of all supervised entities covered by the services",
    "fornitore_denominazione": "Service provider: Name",
    "fornitore_lei": "Legal Entity Identifier (LEI) code",
    "fornitore_registrazione": "Corporate registration number",
    "fornitore_paese_sede": "Country of service provider headquarters",
    "fornitore_autorita": "Name of competent authority supervising service provider",
    "capogruppo_fornitore": "Ultimate parent name",
    "capogruppo_paese": "Ultimate parent country",
    "data_decorrenza": "Contract start date",
    "data_prossimo_rinnovo": "Next contract renewal date",
    "tipo_notifica_bce": "Scope of this notification falling under the DORA regulation and/or the EBA guidelines on Outsourcing",
    "descrizione_modifiche_materiali": "Description of material changes to the existing third party arrangement",
    "descrizione_eventi_gravi": "Description of the severe events and their impact on the function(s) contracted to the third-party provider",
    "relazione_gruppo": "Intra-group third party arrangement",
    "riferimento_interno": "Internal reference number",
    "preavviso_uscita_istituzione_giorni": "Notice period (in days) for supervised institution to exit contract",
    "preavviso_uscita_fornitore_giorni": "Notice period (in days) for service provider to exit contract",
    "categoria_funzione": "Category of the outsourced function",
    "descrizione_funzione": "Description of the function contracted to the third party provider",
    "funzione_critica_importante": "Is the function contracted to the third party provider considered critical or important?",
    "data_valutazione_criticita": "Date of last assessment of criticality/importance",
    "motivi_criticita": "Reasons for assessment of criticality/importance",
    "SERVICE_COUNTRIES": "Country/countries where the service is to be performed",
    "DATA_LOCATIONS": "Location(s) of the data",
    "CLOUD_SERVICE_MODELS": "Cloud service model(s)",
    "CLOUD_DEPLOYMENT_MODELS": "Cloud deployment model(s)",
    "servizio_non_core": "The function pertains to a non-core support service (Article 1(17) of ECB Decision 2019/322)",
    "SENSITIVE_DATA_TRANSFER": "Confidential, personal or otherwise sensitive data will be transferred out of the premises of the outsourcing institution",
    "time_critical": "The function supports business operations that are time critical",
    "nome_cognome": "Contact person's full name",
    "ruolo": "Job title",
    "indirizzo": "Business address",
    "telefono": "Telephone number",
    "email": "E-mail address",
    "legge_applicabile": "14. Governing law of the outsourcing arrangement",
    "costo_annuo_stimato_eur": "15. Estimated annual budget costs",
    "clausole_rischi_specifici": "16. The contract contains clauses to address specific risks relating to the third party provider",
    "contratto_standard_fornitore": "17. The contract is a standard contract established by the service provider",
    "sicurezza_requisiti": "18. The contractual agreement ensures that the service provider complies with",
    "subappalto_contrattuale": "19. Sub-outsourcing is contractually",
    "parti_materiali_subappaltate": "20. Material parts of the third-party arrangement are sub-contracted",
    "diritti_audit_accesso": "21. The contractual agreement explicitly grants the unrestricted right to inspect, audit... This right is granted to",
    "sla_definiti": "24. The contractual agreement defines service level agreements",
    "obblighi_reporting": "25. The contractual agreement includes the reporting obligations of the service provider",
    "diritto_monitoraggio": "26. The contractual agreement grants the supervised institution the right to monitor the performance",
    "strumenti_monitoraggio": "27. The institution monitors the service provider on an ongoing basis using",
    "sostituibilita_esito": "28. Outcome of the assessment of the service provider's substitutability",
    "fornitori_alternativi": "29. Alternative service providers",
    "continuita_operativa": "30. Business continuity and contingency plans in place and regularly tested",
    "strategia_uscita": "31. The institution has established a documented exit strategy",
    "obblighi_transizione": "32. Obligations of the service provider and transition period in the event of a transfer",
    "diritti_recesso_istituzione": "33. The contractual agreement gives the institution the right to terminate in the following situations",
}


def etichetta_modulo(nome: str) -> str:
    """Testo ufficiale del campo nel modulo BCE, o il nome interno se non è nel modulo."""
    return ETICHETTE_MODULO.get(nome, nome)


def definizione(campo: Campo) -> DefinizioneCampo:
    """Definizione del campo."""
    return next(d for d in DEFINIZIONI_TUTTE if d.campo is campo)


def definizione_per_nome(nome: str) -> DefinizioneCampo | None:
    """Definizione dal nome del campo (come salvato nei casi), None se sconosciuto."""
    return next((d for d in DEFINIZIONI_TUTTE if d.campo.value == nome), None)


def catalogo(definizioni: Sequence[DefinizioneCampo]) -> CatalogoFamiglie:
    """Catalogo per `core`: un gruppo per campo, con i tipi di documento attesi."""
    return crea_catalogo([Famiglia(d.campo.value, d.query, d.tipi_attesi) for d in definizioni if not d.non_nei_contratti])


def catalogo_cloud() -> CatalogoFamiglie:
    """Catalogo dei soli campi cloud."""
    return catalogo(DEFINIZIONI_CLOUD)
