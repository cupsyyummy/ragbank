"""Definizione dei cinque campi cloud: istruzioni per l'agente e query di ricerca.

Le query sono generiche (nessun nome reale). Ogni campo è un gruppo della ricerca, così una
sola chiamata a `core.ricerca.cerca` serve tutti gli agenti.
"""

from dataclasses import dataclass

from core.famiglie import CatalogoFamiglie, Famiglia, crea_catalogo
from fei_agent.schemi import CampoCloud


@dataclass(frozen=True)
class DefinizioneCampo:
    """Un campo da compilare: cosa chiedere al modello e cosa cercare nei documenti."""

    campo: CampoCloud
    descrizione: str
    formato: str  # formato del valore atteso (da confermare con l'utente)
    regola_assenza: str  # quando il campo è "non trovato"
    query: tuple[str, ...]
    tipi_attesi: tuple[str, ...] = (
        "contratto di appalto di servizi",
        "nomina a responsabile del trattamento",
    )


DEFINIZIONI: tuple[DefinizioneCampo, ...] = (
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
    ),
    DefinizioneCampo(
        CampoCloud.CLOUD_SERVICE_MODELS,
        "Modello di servizio cloud erogato.",
        "uno o più tra SaaS, PaaS, IaaS separati da punto e virgola",
        "Se il testo non indica il modello di servizio (anche con parole equivalenti come \"Software as a Service\"), è non_trovato.",
        (
            "modello di servizio cloud del fornitore: Software as a Service SaaS, Platform as a Service PaaS, Infrastructure as a Service IaaS, cloud provider, hosting",
        ),
    ),
    DefinizioneCampo(
        CampoCloud.CLOUD_DEPLOYMENT_MODELS,
        "Modello di deployment del cloud.",
        "uno o più tra private, public, hybrid, community separati da punto e virgola",
        "Se il testo non indica il modello di deployment, è non_trovato.",
        (
            "modello di deployment cloud: private cloud, public cloud, hybrid cloud, community cloud, cloud dedicato o condiviso, virtual private cloud VPC, infrastruttura logicamente isolata",
        ),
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
    ),
)


def definizione(campo: CampoCloud) -> DefinizioneCampo:
    """Definizione del campo."""
    return next(d for d in DEFINIZIONI if d.campo is campo)


def catalogo_cloud() -> CatalogoFamiglie:
    """Catalogo per `core`: un gruppo per campo, con i tipi di documento attesi."""
    return crea_catalogo([Famiglia(d.campo.value, d.query, d.tipi_attesi) for d in DEFINIZIONI])
