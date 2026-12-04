"""Tre pratiche sintetiche (A33): valori tutti inventati, nessun nome reale.

1. normale: moduli etichetta-valore, rinnovo tacito, tutti i campi presenti;
2. layout diversi: tabelle, testo libero, date in lettere, classificazione in due stati;
3. senza allegato di governance né exit plan, con molti campi ASSENTE.
"""

from dataclasses import dataclass
from enum import StrEnum


class LayoutContatti(StrEnum):
    """Forma dell'allegato di governance."""

    MODULO = "modulo"
    TABELLA = "tabella"
    ASSENTE = "assente"


@dataclass(frozen=True)
class Subfornitore:
    """Subfornitore del fornitore principale."""

    nome: str
    citta: str
    paese: str
    ruolo: str


@dataclass(frozen=True)
class Scenario:
    """Valori di una pratica; None = campo assente nella pratica."""

    set_id: str
    seme: str
    # parti
    banca: str
    banca_sede: str
    banca_piva: str
    gruppo_banca: tuple[str, ...]
    entita_coperte: tuple[str, ...]
    fornitore: str
    fornitore_sede: str
    fornitore_paese: str
    fornitore_piva: str
    lei: str | None
    capogruppo: str | None
    autorita: str | None
    intragruppo: bool
    organo: str
    data_delibera: str
    subfornitore: Subfornitore | None
    firmatario_banca: str
    firmatario_fornitore: str
    notifica_in_modulo: bool
    # regolamentare
    tipo_notifica: str | None
    fei: str
    stati_fei: tuple[str, ...]  # stato per documento: IRQ, poi Outsourcing Determination
    data_valutazione: str | None
    motivi: str
    non_core: str | None
    time_critical: str | None
    risk_rating: str
    exit_plan: bool
    # cloud
    modello_servizio: str
    deployment: str
    erogazione: str
    dati_primario: str
    dati_dr: str
    categorie: tuple[str, ...]
    trasferimento: str
    paese_trasferimento: str | None
    accesso_remoto_da: str | None
    # contatti
    contatti: LayoutContatti
    referente: str
    ruolo: str
    telefoni: tuple[str, ...]
    email: str
    sede_committente: str
    # contratto
    riferimento: str | None
    descrizione: str
    funzione: str
    data_prevista_firma: str | None
    stipula: str | None
    stipula_testo: str | None
    decorrenza: str
    decorrenza_testo: str
    durata: str
    scadenza: str
    scadenza_testo: str
    rinnovo: str | None  # "sì", "no" o None se il contratto tace
    durata_rinnovo: str | None
    prossimo_rinnovo: str | None
    proroga: str | None
    disdetta_banca: str | None
    disdetta_fornitore: str | None
    recesso_banca: str | None
    recesso_fornitore: str | None
    assistenza_uscita: str | None


BANCA = "Banca Esempio S.p.A."
GRUPPO = ("Esempio Leasing S.p.A.", "Esempio Fiduciaria S.p.A.", "Esempio Factoring S.p.A.")

SCENARI = (
    Scenario(
        set_id="SINT-001", seme="sint-001",
        banca=BANCA, banca_sede="Via Immaginaria 10, 20121 Milano", banca_piva="98765432109",
        gruppo_banca=GRUPPO, entita_coperte=(BANCA, "Esempio Leasing S.p.A."),
        fornitore="Servizi Digitali Esempio S.r.l.", fornitore_sede="Via dell'Esempio 1, 20100 Milano",
        fornitore_paese="Italia", fornitore_piva="12345678901", lei="815600ABCDEF12345678",
        capogruppo="Holding Esempio S.A. - Lussemburgo", autorita=None, intragruppo=False,
        organo="Consiglio di Amministrazione", data_delibera="12/03/2026",
        subfornitore=Subfornitore("Cloud Fittizio S.r.l.", "Torino", "Italia", "hosting"),
        firmatario_banca="Giulia Inventata", firmatario_fornitore="Marco Immaginario",
        notifica_in_modulo=True,
        tipo_notifica="Nuovo accordo pianificato", fei="Sì", stati_fei=("Confermata", "Confermata"),
        data_valutazione="14/03/2026",
        motivi="L'interruzione del servizio avrebbe impatto diretto sui clienti e sulla continuità "
        "operativa; dipendenza elevata dal fornitore e difficoltà di sostituzione nel breve periodo.",
        non_core="No", time_critical="Sì", risk_rating="Medio", exit_plan=True,
        modello_servizio="SaaS", deployment="Virtual Private Cloud (VPC) su public cloud",
        erogazione="Italia (Torino)", dati_primario="Italia (Milano)", dati_dr="Irlanda",
        categorie=("dati personali identificativi dei clienti", "dati dei dipendenti del Committente",
                   "informazioni bancarie e finanziarie"),
        trasferimento="no", paese_trasferimento=None, accesso_remoto_da="Spagna",
        contatti=LayoutContatti.MODULO, referente="Mario Esempio", ruolo="Responsabile Servizi Gestiti",
        telefoni=("+39 000 0000001", "+39 000 0000002"), email="m.esempio@fornitore-fittizio.example",
        sede_committente="Via del Committente 3, 00000 Città Fittizia (XX)",
        riferimento="CTR-2027-0815",
        descrizione="gestione applicativa e hosting della piattaforma di simulazione finanziaria",
        funzione="gestione dei sistemi di simulazione finanziaria",
        data_prevista_firma=None, stipula="15/01/2027", stipula_testo="15/01/2027",
        decorrenza="01/02/2027", decorrenza_testo="01/02/2027", durata="36 mesi",
        scadenza="31/01/2030", scadenza_testo="31/01/2030", rinnovo="sì", durata_rinnovo="12 mesi",
        prossimo_rinnovo=None, proroga=None, disdetta_banca="90 giorni",
        disdetta_fornitore="180 giorni", recesso_banca="60 giorni", recesso_fornitore="6 mesi",
        assistenza_uscita="sì, 6 mesi",
    ),
    Scenario(
        set_id="SINT-002", seme="sint-002",
        banca=BANCA, banca_sede="Via Immaginaria 10, 20121 Milano", banca_piva="98765432109",
        gruppo_banca=GRUPPO, entita_coperte=(BANCA,),
        fornitore="Consulenze Immaginarie S.p.A.", fornitore_sede="Corso Inventato 25, 40100 Bologna",
        fornitore_paese="Italia", fornitore_piva="23456789012", lei=None,
        capogruppo="Gruppo Ipotetico N.V. - Paesi Bassi", autorita="Autorità di Vigilanza Fittizia", intragruppo=False,
        organo="Comitato Esecutivo", data_delibera="05/09/2026",
        subfornitore=Subfornitore("Data Center Inventato S.p.A.", "Bologna", "Italia", "data center"),
        firmatario_banca="Elena Fantasia", firmatario_fornitore="Luca Ipotetico",
        notifica_in_modulo=False,
        tipo_notifica="Modifica materiale di accordo esistente", fei="Sì",
        stati_fei=("Confermata", "Preliminare"), data_valutazione="02/09/2026",
        motivi="Il servizio supporta processi di pagamento con impatto regolamentare e finanziario "
        "rilevante; concentrazione elevata su un unico fornitore.",
        non_core=None, time_critical="No", risk_rating="Alto", exit_plan=True,
        modello_servizio="IaaS", deployment="private cloud dedicato",
        erogazione="Italia (Bologna)", dati_primario="Italia (Bologna)", dati_dr="Italia (Roma)",
        categorie=("dati personali dei clienti", "dati relativi ai pagamenti"),
        trasferimento="no", paese_trasferimento=None, accesso_remoto_da=None,
        contatti=LayoutContatti.TABELLA, referente="Paolo Fittizio", ruolo="Responsabile contratto",
        telefoni=("+39 000 2222222", "+39 000 3333333"), email="p.fittizio@fornitore-demo.example",
        sede_committente="Viale del Campione 12, 00000 Città di Prova",
        riferimento=None,
        descrizione="gestione dell'infrastruttura di elaborazione dei pagamenti e relativo supporto",
        funzione="gestione dei sistemi di pagamento",
        data_prevista_firma=None, stipula="03/03/2027", stipula_testo="3 marzo 2027",
        decorrenza="01/04/2027", decorrenza_testo="1° aprile 2027", durata="24 mesi",
        scadenza="31/03/2029", scadenza_testo="31 marzo 2029", rinnovo="sì", durata_rinnovo=None,
        prossimo_rinnovo="si rinnova tra 1 anno", proroga="6 mesi", disdetta_banca=None,
        disdetta_fornitore=None, recesso_banca="3 mesi", recesso_fornitore=None,
        assistenza_uscita="sì, 12 mesi",
    ),
    Scenario(
        set_id="SINT-003", seme="sint-003",
        banca=BANCA, banca_sede="Via Immaginaria 10, 20121 Milano", banca_piva="98765432109",
        gruppo_banca=GRUPPO, entita_coperte=(BANCA, "Esempio Factoring S.p.A."),
        fornitore="Software Esemplare S.r.l.", fornitore_sede="Piazza Fittizia 8, 00100 Roma",
        fornitore_paese="Italia", fornitore_piva="34567890123", lei=None, capogruppo=None,
        autorita=None, intragruppo=False, organo="Consiglio di Amministrazione",
        data_delibera="20/11/2026", subfornitore=None,
        firmatario_banca="Sara Esemplare", firmatario_fornitore="Andrea Supposto",
        notifica_in_modulo=True,
        tipo_notifica=None, fei="No", stati_fei=("Confermata", "Confermata"), data_valutazione=None,
        motivi="Impatto limitato in caso di interruzione; servizio facilmente sostituibile.",
        non_core="Sì", time_critical=None, risk_rating="Basso", exit_plan=False,
        modello_servizio="PaaS", deployment="public cloud condiviso",
        erogazione="Italia (Roma)", dati_primario="Germania (Francoforte)", dati_dr="Paesi Bassi",
        categorie=("dati anagrafici dei dipendenti", "dati di contatto dei fornitori"),
        trasferimento="sì", paese_trasferimento="Stati Uniti", accesso_remoto_da="Stati Uniti",
        contatti=LayoutContatti.ASSENTE, referente="", ruolo="", telefoni=(), email="",
        sede_committente="",
        riferimento="CTR-2027-1102",
        descrizione="licenza e manutenzione della piattaforma di gestione delle presenze",
        funzione="gestione amministrativa del personale",
        data_prevista_firma="20/05/2027", stipula=None, stipula_testo=None,
        decorrenza="01/06/2027", decorrenza_testo="01/06/2027", durata="12 mesi",
        scadenza="31/05/2028", scadenza_testo="31/05/2028", rinnovo="no", durata_rinnovo=None,
        prossimo_rinnovo=None, proroga=None, disdetta_banca=None, disdetta_fornitore=None,
        recesso_banca="30 giorni", recesso_fornitore="90 giorni", assistenza_uscita=None,
    ),
)

# Campi di ogni famiglia, come nelle schede: quelli senza valore nella pratica sono ASSENTE
CAMPI: dict[str, tuple[str, ...]] = {
    "corporate_parties": (
        "istituzione_notificante", "entita_firmataria", "entita_coperte", "fornitore_denominazione",
        "fornitore_sede", "fornitore_identificativi", "capogruppo_fornitore",
        "autorita_competente_fornitore", "relazione_intragruppo", "organo_approvativo", "subfornitori",
    ),
    "regulatory_criticality": (
        "tipo_notifica_bce", "funzione_critica_importante", "data_valutazione_criticita",
        "motivi_criticita", "servizio_non_core", "time_critical", "risk_rating",
        "sostituibilita_exit", "obblighi_regolamentari",
    ),
    "cloud_data_location": (
        "modello_servizio", "modello_deployment", "localita_erogazione", "localizzazione_dati",
        "categorie_dati", "trasferimento_internazionale", "accesso_remoto",
    ),
    "contacts": ("nome_cognome", "ruolo", "telefono", "email", "indirizzo"),
    "contract_date_notice": (
        "riferimento_contrattuale", "engagement_id", "descrizione_servizio", "funzione_esternalizzata",
        "data_prevista_firma", "data_stipula", "data_decorrenza", "durata", "data_scadenza", "rinnovo",
        "durata_rinnovo", "data_prossimo_rinnovo", "proroga", "preavviso_disdetta_banca",
        "preavviso_disdetta_fornitore", "preavviso_recesso_banca", "preavviso_recesso_fornitore",
        "assistenza_uscita",
    ),
}
