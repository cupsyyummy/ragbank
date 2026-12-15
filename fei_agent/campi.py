"""Definizione dei cinque campi cloud: istruzioni per l'agente e query di ricerca.

Le query sono generiche (nessun nome reale). Ogni campo è un gruppo della ricerca, così una
sola chiamata a `core.ricerca.cerca` serve tutti gli agenti.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from core.famiglie import CatalogoFamiglie, Famiglia, crea_catalogo
from fei_agent.schemi import (
    Campo, CampoCloud, CampoContatti, CampoContratto, CampoCriticita, CampoParti, CampoValutazione,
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
    dato_personale: bool = False  # non si scrive nei riepiloghi di dettaglio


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
        "Dati riservati, personali o comunque sensibili saranno trasferiti fuori dai locali dell'istituzione "
        "che esternalizza (campo 21 del modulo BCE: non riguarda l'UE/SEE ma i locali della banca).",
        "\"sì\" o \"no\", seguito da un breve dettaglio solo nelle note",
        "\"sì\" se il testo dice che il fornitore o un subfornitore conserva, tratta o accede ai dati fuori dai locali "
        "della banca (data center del fornitore, cloud, hosting, accesso remoto). \"no\" solo se il testo afferma "
        "esplicitamente che i dati restano nei locali della banca. Se il testo tace, è non_trovato, MAI \"no\".",
        (
            "categorie di dati trattati: dati personali, dati sensibili, dati riservati, confidential data, dati dei clienti, dati dei dipendenti, informazioni bancarie e finanziarie, credenziali",
            "dati conservati e trattati dal fornitore fuori dai locali della banca: data center del fornitore, hosting, cloud, trasferimento dei dati, accesso remoto ai dati da parte del fornitore o dei subfornitori",
            "i dati restano presso i locali del committente, installazione on premise, dati non trasferiti all'esterno",
        ),
        Confronto.SINO,
    ),
)


DEFINIZIONI = DEFINIZIONI_CLOUD  # nome storico: la prima famiglia implementata


def _d(campo: Campo, famiglia: str, descrizione: str, formato: str, assenza: str, query: tuple[str, ...],
       confronto: Confronto, tipi: tuple[str, ...], **opzioni: bool) -> DefinizioneCampo:
    return DefinizioneCampo(campo, descrizione, formato, assenza, query, confronto, famiglia, tipi, **opzioni)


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
       Confronto.SINO, _TIPI_CRITICITA, solo_dichiarato=True),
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
    _d(CampoParti.CAPOGRUPPO_FORNITORE, "corporate_parties",
       "Capogruppo (ultimate parent) del fornitore, se i documenti la indicano.",
       _NOME_AZIENDA, _ASSENZA_PARTI,
       ("capogruppo del fornitore, società controllante, ultimate parent undertaking, gruppo societario",),
       Confronto.NOMI, _TIPI_PARTI),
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
       "una data gg/mm/aaaa", _ASSENZA_DATA,
       ("durata e recesso del contratto stipulato in data __data__ data di inizio e data di fine __data__",),
       Confronto.DATA, _TIPI_CONTRATTO),
    _d(CampoContratto.DATA_DECORRENZA, "contract_date_notice", "Data di decorrenza: inizio dell'efficacia del contratto.",
       "una data gg/mm/aaaa", _ASSENZA_DATA,
       ("il contratto decorre e ha efficacia dal __data__ fino alla scadenza del __data__",),
       Confronto.DATA, _TIPI_CONTRATTO),
    _d(CampoContratto.DATA_SCADENZA, "contract_date_notice", "Data di scadenza del periodo iniziale.",
       "una data gg/mm/aaaa", _ASSENZA_DATA,
       ("il contratto decorre e ha efficacia dal __data__ fino alla scadenza del __data__",
        "durata del contratto e scadenza del periodo iniziale"),
       Confronto.DATA, _TIPI_CONTRATTO),
    _d(CampoContratto.PREAVVISO_DISDETTA_BANCA_GIORNI, "contract_date_notice",
       "Preavviso di disdetta (mancato rinnovo) della Banca, in giorni.",
       _GIORNI, _ASSENZA_GIORNI,
       ("disdetta e mancato rinnovo del contratto con preavviso prima della scadenza",),
       Confronto.GIORNI, _TIPI_CONTRATTO),
    _d(CampoContratto.PREAVVISO_DISDETTA_FORNITORE_GIORNI, "contract_date_notice",
       "Preavviso di disdetta (mancato rinnovo) del fornitore, in giorni.",
       _GIORNI, _ASSENZA_GIORNI,
       ("disdetta e mancato rinnovo del contratto con preavviso prima della scadenza",),
       Confronto.GIORNI, _TIPI_CONTRATTO),
    _d(CampoContratto.PREAVVISO_RECESSO_BANCA_GIORNI, "contract_date_notice",
       "Preavviso di recesso anticipato della Banca, in giorni.",
       _GIORNI, _ASSENZA_GIORNI,
       ("recesso della Banca e del fornitore con preavviso di giorni o mesi",),
       Confronto.GIORNI, _TIPI_CONTRATTO),
    _d(CampoContratto.PREAVVISO_RECESSO_FORNITORE_GIORNI, "contract_date_notice",
       "Preavviso di recesso anticipato del fornitore, in giorni.",
       _GIORNI, _ASSENZA_GIORNI,
       ("recesso della Banca e del fornitore con preavviso di giorni o mesi",),
       Confronto.GIORNI, _TIPI_CONTRATTO),
    _d(CampoContratto.RIFERIMENTO_INTERNO, "contract_date_notice",
       "Riferimento interno: codice identificativo di una persona (Engagement ID o simile). Numeri di articolo, pagina o protocollo NON lo sono.",
       "il codice così come scritto", "Se il codice non compare, è non_trovato. Non inventarlo.",
       ("numero e riferimento del contratto engagement ID riferimento interno codice identificativo della persona",),
       Confronto.TESTO, _TIPI_CONTRATTO, dato_personale=True),
    _nn(CampoContratto.DATA_PROSSIMO_RINNOVO, "contract_date_notice", "Data del prossimo rinnovo."),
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
       Confronto.SINO, _TIPI_VALUTAZIONI),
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

DEFINIZIONI_CONTATTI = tuple(replace(d, dato_personale=True) for d in DEFINIZIONI_CONTATTI)  # dati personali

DEFINIZIONI_TUTTE: tuple[DefinizioneCampo, ...] = (
    *DEFINIZIONI_CLOUD, *DEFINIZIONI_CRITICITA, *DEFINIZIONI_CONTATTI, *DEFINIZIONI_PARTI, *DEFINIZIONI_CONTRATTO,
    *DEFINIZIONI_VALUTAZIONI,
)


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
