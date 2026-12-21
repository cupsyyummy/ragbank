"""Contratti SINTETICI (PDF e Word) per provare l'agente FEI, con i valori attesi.

Tutto inventato: nessun nome reale. Sei contratti normali, uno con campi assenti, uno con fonti
in conflitto. I file sono generati in una cartella a scelta, senza dipendenze nuove (il PDF è
scritto a mano: testo semplice, un font standard).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import docx

PAGINA_RIGHE = 20  # righe per pagina nel PDF


@dataclass(frozen=True)
class Caso:
    """Un caso sintetico: documenti (nome, formato, paragrafi) e valori attesi."""

    numero: int
    etichetta: str
    documenti: tuple[tuple[str, str, tuple[str, ...]], ...]
    atteso: dict[str, dict[str, object]] = field(default_factory=dict)


SEDE_COMUNE = "Via Immaginaria 10, Milano"  # sede del Committente nel testo comune del contratto
RIEMPITIVO = (
    "Il presente contratto ha durata di trentasei mesi dalla data di sottoscrizione e si rinnova tacitamente per periodi di dodici mesi.",
    "Il corrispettivo è fatturato trimestralmente e pagato entro sessanta giorni dal ricevimento della fattura.",
    "Le parti si impegnano a mantenere riservate le informazioni scambiate per tutta la durata del contratto e per cinque anni dopo la cessazione.",
    "Il Fornitore risponde dei danni diretti causati da dolo o colpa grave, nei limiti del corrispettivo annuo.",
    "Per ogni controversia è competente in via esclusiva il Foro di Milano.",
)


def _articolo(numero: int, titolo: str, testo: tuple[str, ...]) -> tuple[str, ...]:
    return (f"{numero}. {titolo.upper()}", *testo)


def _contratto(cliente: str, servizi: tuple[str, ...]) -> tuple[str, ...]:
    """Contratto principale: premesse, riempitivo e un articolo sul servizio.

    Il preavviso di recesso non è nel testo comune: lo dicono gli allegati, o `_dati_accordo` nei casi 7 e 9
    (prova del 16/12: il contratto non contraddice l'allegato e il gold è completo).
    """
    return (
        "CONTRATTO DI APPALTO DI SERVIZI",
        f"Tra {cliente}, con sede legale in {SEDE_COMUNE} (di seguito il Committente) e Fornitore Esempio S.r.l. (di seguito il Fornitore).",
        *_articolo(1, "Oggetto", ("Il Fornitore eroga al Committente servizi applicativi in ambito cloud, come descritti nel presente articolo.",)),
        *_articolo(2, "Descrizione del servizio", servizi),
        *_articolo(3, "Durata e recesso", RIEMPITIVO[:1]),
        *_articolo(4, "Corrispettivi", RIEMPITIVO[1:2]),
        *_articolo(5, "Riservatezza e responsabilità", (RIEMPITIVO[2], RIEMPITIVO[3])),
        *_articolo(6, "Foro competente", RIEMPITIVO[4:]),
    )


def _nomina(cliente: str, dati: tuple[str, ...]) -> tuple[str, ...]:
    """Allegato di nomina a responsabile del trattamento."""
    return (
        "ALLEGATO - NOMINA A RESPONSABILE DEL TRATTAMENTO",
        f"{cliente} (Titolare) nomina Fornitore Esempio S.r.l. responsabile del trattamento dei dati personali trattati per il servizio.",
        *_articolo(1, "Dati trattati e luoghi del trattamento", dati),
        *_articolo(2, "Misure di sicurezza", ("Il Responsabile adotta misure tecniche e organizzative adeguate, tra cui cifratura e registrazione degli accessi.",)),
    )


def casi() -> tuple[Caso, ...]:
    """I nove casi con tutte le famiglie: cloud, criticità, contatti, parti, date e valutazioni."""
    from fei_agent.campi import DEFINIZIONI_TUTTE

    risultato = []
    for caso in (*_casi_cloud(), _caso_saas()):
        caso = _con_clausole(_con_parti_e_date(_con_altre_famiglie(caso)))
        atteso = dict(caso.atteso)
        atteso["valutazione_cloud"] = {"stato": "fatto", "valore": "sì"}  # ogni contratto sintetico descrive un servizio cloud
        # la frase di riempitivo (art. 3) dice che si rinnova tacitamente per periodi di dodici mesi, in ogni caso
        atteso["rinnovo_automatico"] = {"stato": "fatto", "valore": "sì"}
        atteso["durata_rinnovo"] = {"stato": "fatto", "valore": "dodici mesi"}
        if caso.numero in (7, 9):  # senza allegati, ma il testo del contratto dichiara parti, preavviso e sede
            cliente = {7: "Cliente Eta S.p.A.", 9: "Cliente Iota S.p.A."}[caso.numero]
            for campo, valore in {
                "istituzione_notificante": cliente, "entita_firmatarie": cliente, "fornitore_denominazione": "Fornitore Esempio S.r.l.",
                "preavviso_uscita_istituzione_giorni": "180", "preavviso_uscita_fornitore_giorni": "180",
                "indirizzo": SEDE_COMUNE,  # la sede del Committente basta (Stefano, 16/12)
            }.items():
                atteso[campo] = {"stato": "fatto", "valore": valore}
        for d in DEFINIZIONI_TUTTE:  # tutto il resto, se non dichiarato, è non trovato
            atteso.setdefault(d.campo.value, {"stato": "non_trovato"})
        risultato.append(Caso(caso.numero, caso.etichetta, caso.documenti, atteso))
    return tuple(risultato)


def _caso_saas() -> Caso:
    """Caso SaaS: il cloud ha evidenza, l'esternalizzazione e la criticità no (assenza di evidenza non è "no")."""
    n = "Contratto di Appalto di Servizi Fornitore Esempio.{}"
    a = "Nomina a responsabile del trattamento.{}"
    return Caso(9, "Cliente Iota", (
        (n, "docx", _contratto("Cliente Iota S.p.A.", (
            "Il servizio è erogato come Software as a Service (SaaS) su cloud pubblico, in abbonamento mensile.",
            "Il servizio è prestato dall'Italia.",
            "Qualificazione come servizio ICT: sì.",
        ) + _dati_accordo("Cliente Iota S.p.A."))),
        (a, "pdf", _nomina("Cliente Iota S.p.A.", (
            "I dati sono conservati e trattati nel data center situato in Italia.",
        ))),
    ), {
        "SERVICE_COUNTRIES": {"stato": "fatto", "valore": "Italia"}, "DATA_LOCATIONS": {"stato": "fatto", "valore": "Italia"},
        "CLOUD_SERVICE_MODELS": {"stato": "fatto", "valore": "SaaS"}, "CLOUD_DEPLOYMENT_MODELS": {"stato": "fatto", "valore": "public"},
        "SENSITIVE_DATA_TRANSFER": {"stato": "fatto", "valore": "sì"}, "valutazione_ict": {"stato": "fatto", "valore": "sì"},
    })


def _casi_cloud() -> tuple[Caso, ...]:
    """I sei casi normali, il caso con campi assenti e il caso con fonti in conflitto (solo cloud)."""
    n = "Contratto di Appalto di Servizi Fornitore Esempio.{}"
    a = "Nomina a responsabile del trattamento.{}"
    fatto = lambda v: {"stato": "fatto", "valore": v}  # noqa: E731
    assente = {"stato": "non_trovato"}
    return (
        Caso(1, "Cliente Alfa", (
            (n, "pdf", _contratto("Cliente Alfa S.p.A.", (
                "Il servizio è erogato in modalità Software as a Service (SaaS) su infrastruttura di cloud pubblico.",
                "Il servizio è prestato dal Fornitore dai propri uffici in Italia.",
            ))),
            (a, "pdf", _nomina("Cliente Alfa S.p.A.", (
                "I dati sono conservati e trattati nei data center del Fornitore situati in Italia. Il sito di disaster recovery si trova in Irlanda.",
                "Non è previsto alcun trasferimento di dati verso paesi fuori dall'Unione Europea o dallo Spazio Economico Europeo e nessun accesso da tali paesi.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Italia"), "DATA_LOCATIONS": fatto("Italia; Irlanda"),
            "CLOUD_SERVICE_MODELS": fatto("SaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("public"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
        Caso(2, "Cliente Beta", (
            (n, "docx", _contratto("Cliente Beta S.r.l.", (
                "Il Fornitore mette a disposizione una piattaforma di tipo Platform as a Service (PaaS) in un cloud privato dedicato al Committente.",
                "Il servizio è erogato dall'Italia; l'assistenza di secondo livello è prestata dalla Spagna.",
            ))),
            (a, "docx", _nomina("Cliente Beta S.r.l.", (
                "I dati sono conservati nel data center primario di Francoforte (Germania); la replica di backup è mantenuta nei Paesi Bassi.",
                "Il personale di supporto con sede in India può accedere da remoto ai dati personali dei clienti del Committente.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Italia; Spagna"), "DATA_LOCATIONS": fatto("Germania; Paesi Bassi"),
            "CLOUD_SERVICE_MODELS": fatto("PaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("private"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
        Caso(3, "Cliente Gamma", (
            (n, "pdf", _contratto("Cliente Gamma S.p.A.", (
                "Il Fornitore eroga capacità di calcolo e archiviazione come Infrastructure as a Service (IaaS) in un'architettura di cloud ibrido.",
                "Le attività sono svolte dalla sede operativa in Francia.",
            ))),
            (a, "docx", _nomina("Cliente Gamma S.p.A.", (
                "I dati risiedono esclusivamente in data center situati in Francia, anche per backup e ripristino.",
                "I dati non lasciano lo Spazio Economico Europeo e non sono accessibili da paesi terzi.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Francia"), "DATA_LOCATIONS": fatto("Francia"),
            "CLOUD_SERVICE_MODELS": fatto("IaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("hybrid"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
        Caso(4, "Cliente Delta", (
            (n, "docx", _contratto("Cliente Delta S.p.A.", (
                "Il servizio comprende un'applicazione SaaS e una piattaforma PaaS per lo sviluppo, erogate in cloud di comunità riservato agli enti finanziari.",
                "Il servizio è erogato dalle sedi del Fornitore in Italia.",
            ))),
            (a, "pdf", _nomina("Cliente Delta S.p.A.", (
                "I dati sono trattati nel data center di Roma (Italia); il sito di disaster recovery è a Torino (Italia).",
                "Nessun trasferimento verso paesi terzi è consentito senza autorizzazione scritta del Titolare e al momento non ne è previsto alcuno.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Italia"), "DATA_LOCATIONS": fatto("Italia"),
            "CLOUD_SERVICE_MODELS": fatto("SaaS; PaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("community"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
        Caso(5, "Cliente Epsilon", (
            (n, "pdf", _contratto("Cliente Epsilon S.r.l.", (
                "Il servizio è fornito come Software as a Service (SaaS) su cloud pubblico di un grande operatore internazionale.",
                "Il servizio è prestato dai Paesi Bassi e dalla Germania.",
            ))),
            (a, "pdf", _nomina("Cliente Epsilon S.r.l.", (
                "I dati sono conservati nella regione cloud dei Paesi Bassi.",
                "Un sub-responsabile con sede negli Stati Uniti accede ai dati per attività di manutenzione: il trasferimento è regolato dalle clausole contrattuali standard.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Paesi Bassi; Germania"), "DATA_LOCATIONS": fatto("Paesi Bassi"),
            "CLOUD_SERVICE_MODELS": fatto("SaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("public"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
        Caso(6, "Cliente Zeta", (
            (n, "docx", _contratto("Cliente Zeta S.p.A.", (
                "Il Fornitore eroga infrastruttura come servizio (Infrastructure as a Service, IaaS) in un cloud privato.",
                "Il servizio è erogato dalla Spagna.",
            ))),
            (a, "docx", _nomina("Cliente Zeta S.p.A.", (
                "I dati sono conservati in Spagna; la copia di backup è custodita in Portogallo.",
                "I dati sono trattati esclusivamente all'interno dell'Unione Europea; sono vietati trasferimenti verso paesi terzi.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Spagna"), "DATA_LOCATIONS": fatto("Spagna; Portogallo"),
            "CLOUD_SERVICE_MODELS": fatto("IaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("private"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
        # Campi assenti: il testo parla solo del modello di servizio; tace su luoghi, deployment, trasferimenti.
        Caso(7, "Cliente Eta", (
            (n, "pdf", _contratto("Cliente Eta S.p.A.", (
                "Il servizio è erogato in modalità Software as a Service (SaaS).",
            ) + _dati_accordo("Cliente Eta S.p.A."))),
        ), {
            "SERVICE_COUNTRIES": assente, "DATA_LOCATIONS": assente,
            "CLOUD_SERVICE_MODELS": fatto("SaaS"), "CLOUD_DEPLOYMENT_MODELS": assente,
            "SENSITIVE_DATA_TRANSFER": assente,
        }),
        # Fonti in conflitto: contratto e allegato indicano luoghi dei dati diversi.
        Caso(8, "Cliente Theta", (
            (n, "docx", _contratto("Cliente Theta S.r.l.", (
                "Il servizio è erogato come Software as a Service (SaaS) su cloud pubblico.",
                "Il servizio è prestato dall'Italia.",
                "I dati del Committente sono conservati esclusivamente in data center situati in Italia.",
            ))),
            (a, "pdf", _nomina("Cliente Theta S.r.l.", (
                "I dati sono conservati e trattati nel data center situato in Irlanda.",
            ))),
        ), {
            "SERVICE_COUNTRIES": fatto("Italia"),
            "DATA_LOCATIONS": {"stato": "conflitto", "alternative": ["Italia", "Irlanda"]},
            "CLOUD_SERVICE_MODELS": fatto("SaaS"), "CLOUD_DEPLOYMENT_MODELS": fatto("public"),
            "SENSITIVE_DATA_TRANSFER": fatto("sì"),
        }),
    )


# ---------------------------------------------------------------- criticità e contatti (dati inventati)

ETICHETTE_CRITICITA = {
    "tipo_notifica_bce": "Tipo di notifica",
    "funzione_critica_importante": "Funzione critica o importante",
    "data_valutazione_criticita": "Data della valutazione di criticità",
    "motivi_criticita": "Motivi della classificazione",
    "servizio_non_core": "Qualificazione non core",
    "time_critical": "Operazioni time-critical",
    "risk_rating": "Rating di rischio",
    "sostituibilita_exit": "Sostituibilità ed exit strategy",
    "obblighi_regolamentari": "Obblighi regolamentari",
}
ETICHETTE_CONTATTI = {
    "nome_cognome": "Referente",
    "ruolo": "Ruolo del referente",
    "telefono": "Telefono del referente",
    "email": "Email del referente",
    "indirizzo": "Indirizzo della sede del Committente",
}

CRITICITA: dict[int, dict[str, str]] = {
    1: {"tipo_notifica_bce": "Nuovo accordo pianificato di funzione critica o importante", "funzione_critica_importante": "sì",
        "data_valutazione_criticita": "14/03/2026",
        "motivi_criticita": "interruzione con impatto diretto sui clienti e forte dipendenza operativa",
        "servizio_non_core": "il servizio non è di supporto non core", "time_critical": "sì", "risk_rating": "medio",
        "sostituibilita_exit": "fornitore sostituibile con piano di uscita di dodici mesi",
        "obblighi_regolamentari": "audit e ispezioni dell'autorità consentiti, sub-outsourcing previa autorizzazione"},
    2: {"tipo_notifica_bce": "Modifiche materiali all'accordo esistente", "funzione_critica_importante": "no",
        "data_valutazione_criticita": "02/11/2025", "motivi_criticita": "impatto limitato e facile sostituzione del fornitore",
        "servizio_non_core": "servizio di supporto non core ai sensi dell'articolo 1(17)", "time_critical": "no",
        "risk_rating": "basso", "sostituibilita_exit": "fornitori alternativi disponibili sul mercato",
        "obblighi_regolamentari": "diritti di audit e di accesso delle autorità di vigilanza"},
    3: {"tipo_notifica_bce": "La funzione ha o avrà carattere critico o importante", "funzione_critica_importante": "sì",
        "data_valutazione_criticita": "30/06/2026", "motivi_criticita": "dipendenza operativa elevata e impatto regolamentare",
        "servizio_non_core": "il servizio non è non core", "time_critical": "sì", "risk_rating": "alto",
        "sostituibilita_exit": "sostituzione difficile, exit plan in fase di definizione",
        "obblighi_regolamentari": "ispezioni delle autorità e notifica dei subappalti"},
    4: {"tipo_notifica_bce": "Eventi gravi relativi all'accordo", "funzione_critica_importante": "sì",
        "data_valutazione_criticita": "21/01/2026", "motivi_criticita": "servizio essenziale per i pagamenti dei clienti",
        "servizio_non_core": "il servizio non è non core", "time_critical": "sì", "risk_rating": "medio",
        "sostituibilita_exit": "reinternalizzazione possibile entro diciotto mesi",
        "obblighi_regolamentari": "audit annuale e accesso delle autorità garantiti"},
    5: {"tipo_notifica_bce": "Nuovo accordo pianificato di funzione critica o importante", "funzione_critica_importante": "no",
        "data_valutazione_criticita": "09/09/2026", "motivi_criticita": "funzione di supporto senza impatto sui clienti",
        "servizio_non_core": "servizio di supporto non core", "time_critical": "no", "risk_rating": "basso",
        "sostituibilita_exit": "facilmente sostituibile, nessuna exit strategy richiesta",
        "obblighi_regolamentari": "diritti di audit standard"},
    6: {"tipo_notifica_bce": "Modifiche materiali all'accordo esistente", "funzione_critica_importante": "sì",
        "data_valutazione_criticita": "15/12/2025", "motivi_criticita": "concentrazione su un solo fornitore",
        "servizio_non_core": "il servizio non è non core", "time_critical": "no", "risk_rating": "medio",
        "sostituibilita_exit": "sostituzione possibile con exit plan annuale",
        "obblighi_regolamentari": "audit, ispezioni e controllo del sub-outsourcing"},
}
CRITICITA[8] = {**CRITICITA[1], "data_valutazione_criticita": "14/03/2026"}  # il contratto indica un'altra data
DATA_IN_CONFLITTO = "20/05/2026"

CONTATTI: dict[int, dict[str, str]] = {
    1: {"nome_cognome": "Mario Esempio", "ruolo": "Responsabile Servizi Gestiti",
        "telefono": "+39 000 0000001; +39 000 0000002", "email": "m.esempio@fornitore-fittizio.example",
        "indirizzo": "Via del Committente 3, 00000 Città Fittizia (XX)"},
    2: {"nome_cognome": "Anna Prova", "ruolo": "Direttore Operazioni", "telefono": "+39 000 0000003",
        "email": "a.prova@fornitore-fittizio.example", "indirizzo": "Via Campione 10, 11111 Borgo Finto (YY)"},
    3: {"nome_cognome": "Luca Finto", "ruolo": "Responsabile Contratti", "telefono": "+39 000 0000004; +39 000 0000005",
        "email": "l.finto@fornitore-fittizio.example; contratti@fornitore-fittizio.example",
        "indirizzo": "Piazza Demo 1, 22222 Villa Inventata (ZZ)"},
    4: {"nome_cognome": "Sara Demo", "ruolo": "Service Delivery Manager", "telefono": "+39 000 0000006",
        "email": "s.demo@fornitore-fittizio.example", "indirizzo": "Via Modello 7, 33333 Città Esempio (WW)"},
    5: {"nome_cognome": "Paolo Modello", "ruolo": "Responsabile Sicurezza", "telefono": "+39 000 0000007",
        "email": "p.modello@fornitore-fittizio.example", "indirizzo": "Corso Prova 22, 44444 Paese Fittizio (VV)"},
    6: {"nome_cognome": "Elena Campione", "ruolo": "Account Manager", "telefono": "+39 000 0000008",
        "email": "e.campione@fornitore-fittizio.example", "indirizzo": "Via Inventata 5, 55555 Borgo Esempio (UU)"},
}
CONTATTI[8] = CONTATTI[2]


ETICHETTE_CLAUSOLE = {
    "legge_applicabile": "Legge applicabile",
    "costo_annuo_stimato_eur": "Costo annuo stimato in EUR",
    "clausole_rischi_specifici": "Clausole sui rischi specifici",
    "contratto_standard_fornitore": "Contratto standard del fornitore",
    "sicurezza_requisiti": "Requisiti di sicurezza",
    "subappalto_contrattuale": "Subappalto",
    "parti_materiali_subappaltate": "Parti materiali subappaltate",
    "diritti_audit_accesso": "Diritti di audit e accesso",
    "sla_definiti": "Livelli di servizio definiti",
    "obblighi_reporting": "Obblighi di reporting del fornitore",
    "diritto_monitoraggio": "Diritto di monitoraggio",
    "strumenti_monitoraggio": "Strumenti di monitoraggio",
    "sostituibilita_esito": "Esito della sostituibilità",
    "fornitori_alternativi": "Fornitori alternativi",
    "continuita_operativa": "Piani di continuità operativa",
    "strategia_uscita": "Strategia di uscita",
    "obblighi_transizione": "Obblighi di transizione",
    "diritti_recesso_istituzione": "Casi di recesso della Banca",
}
ETICHETTE_ALTRE = {
    "istituzione_notificante": "Istituzione notificante",
    "entita_coperte": "Entità coperte dall'accordo",
    "fornitore_denominazione": "Denominazione del fornitore",
    "capogruppo_fornitore": "Capogruppo del fornitore",
    "subfornitori": "Subfornitori",
    "data_stipula": "Data di stipula",
    "data_decorrenza": "Data di decorrenza",
    "data_scadenza": "Data di scadenza",
    "entita_firmatarie": "Entità firmatarie",
    "fornitore_paese_sede": "Paese della sede del fornitore",
    "capogruppo_paese": "Paese della capogruppo",
    "preavviso_uscita_istituzione_giorni": "Preavviso più breve di uscita della Banca in giorni",
    "preavviso_uscita_fornitore_giorni": "Preavviso più breve di uscita del fornitore in giorni",
    "categoria_funzione": "Categoria della funzione",
    "descrizione_funzione": "Descrizione della funzione",
    "descrizione_modifiche_materiali": "Descrizione delle modifiche materiali",
    "descrizione_eventi_gravi": "Descrizione degli eventi gravi",
    "riferimento_interno": "Riferimento interno",
    "valutazione_outsourcing": "Qualificazione come esternalizzazione",
    "valutazione_ict": "Qualificazione come servizio ICT",
    "valutazione_criticita_importanza": "Funzione critica o importante",  # come nella scheda di valutazione
    "valutazione_applicabilita_normativa": "Normativa applicabile",
}
SOCIETA = {1: "Cliente Alfa S.p.A.", 2: "Cliente Beta S.r.l.", 3: "Cliente Gamma S.p.A.", 4: "Cliente Delta S.p.A.",
           5: "Cliente Epsilon S.r.l.", 6: "Cliente Zeta S.p.A.", 8: "Cliente Theta S.r.l."}
OUTSOURCING = {1: "sì", 2: "sì", 3: "sì", 4: "sì", 5: "no", 6: "sì", 8: "sì"}  # il caso 5 lo esclude esplicitamente
NORMATIVA = {1: "DORA; GDPR", 2: "DORA", 3: "DORA; GDPR; Orientamenti EBA sull'esternalizzazione", 4: "GDPR",
             5: "DORA", 6: "DORA; GDPR", 8: "DORA; GDPR"}


def _valori_parti_e_date(n: int) -> dict[str, str]:
    """Valori inventati di parti, date, preavvisi e qualificazioni di un caso (alcuni mancano di proposito)."""
    breve = SOCIETA[n].split()[1]
    valori = {
        "istituzione_notificante": SOCIETA[n],
        "entita_coperte": f"{SOCIETA[n]}; {breve} Leasing S.p.A.",
        "fornitore_denominazione": "Fornitore Esempio S.r.l.",
        "entita_firmatarie": SOCIETA[n], "fornitore_paese_sede": "Italia",
        "data_stipula": f"{10 + n:02d}/01/2027", "data_decorrenza": "01/02/2027", "data_scadenza": f"31/01/{2029 + n % 3}",
        "preavviso_uscita_istituzione_giorni": "60",
        "categoria_funzione": "Servizi applicativi", "descrizione_funzione": "Gestione applicativa e hosting della piattaforma",
        "valutazione_outsourcing": OUTSOURCING[n], "valutazione_ict": "sì", "valutazione_applicabilita_normativa": NORMATIVA[n],
    }
    if n % 2:
        valori["capogruppo_fornitore"] = "Holding Esempio S.A."
        valori["capogruppo_paese"] = "Lussemburgo"
    if n % 3 == 0:
        valori["subfornitori"] = "Cloud Fittizio S.r.l."
    if n in (1, 3):
        valori["preavviso_uscita_fornitore_giorni"] = "180"
    if n % 2 == 0:
        valori["preavviso_uscita_fornitore_giorni"] = "30"
    if n == 2:
        valori["descrizione_modifiche_materiali"] = "ampliamento del perimetro dei servizi"
    if n == 4:
        valori["descrizione_eventi_gravi"] = "interruzione del servizio di pagamento per due ore"
    if n in (1, 2, 3):
        valori["riferimento_interno"] = f"ID-P-{n:04d}"
    return valori


def _valori_clausole(n: int) -> dict[str, str]:
    """Valori inventati delle clausole del contratto (alcuni mancano di proposito, uno è un "no" esplicito)."""
    valori = {
        "legge_applicabile": "Legge italiana", "costo_annuo_stimato_eur": f"{100000 + n * 25000}",
        "clausole_rischi_specifici": "sì", "contratto_standard_fornitore": "sì" if n % 2 else "no",
        "sicurezza_requisiti": "Appropriate IT security standards; Data protection laws and regulations applicable to the institution",
        "subappalto_contrattuale": ("generally permitted", "generally prohibited", "permitted for certain activities")[n % 3],
        "parti_materiali_subappaltate": "no",
        "diritti_audit_accesso": "The supervised institution and any other person appointed by the institution; "
                                 "Competent authorities (incl. resolution authorities) and any other person appointed by such authorities",
        "sla_definiti": "sì", "obblighi_reporting": "sì", "diritto_monitoraggio": "sì",
        "strumenti_monitoraggio": "Performance reports from the service provider; Key performance indicators",
        "diritti_recesso_istituzione": "Breach of law, regulations or contractual provisions; "
                                       "Upon instruction by the institution's competent authority",
    }
    if n == 1:
        valori["sostituibilita_esito"] = "Easy"
    if n % 2:
        valori["continuita_operativa"] = "sì"
    if n in (1, 4):
        valori["strategia_uscita"] = "sì"
    if n in (1, 3):
        valori["obblighi_transizione"] = "sì"
    return valori


def _con_clausole(caso: Caso) -> Caso:
    """Aggiunge l'allegato con le clausole del contratto (non per i casi 7 e 9)."""
    if caso.numero in (7, 9):
        return caso
    valori = _valori_clausole(caso.numero)
    allegato = ("ALLEGATO - CLAUSOLE DEL CONTRATTO", *_frasi_etichettate(valori, ETICHETTE_CLAUSOLE))
    atteso = dict(caso.atteso)
    for campo, valore in valori.items():
        atteso[campo] = {"stato": "fatto", "valore": valore}
    formato = "pdf" if caso.numero % 2 else "docx"
    return Caso(caso.numero, caso.etichetta, (*caso.documenti, ("Allegato Clausole del Contratto.{}", formato, allegato)), atteso)


def _con_parti_e_date(caso: Caso) -> Caso:
    """Aggiunge l'allegato con parti, date, preavvisi e qualificazioni (non per i casi 7 e 9, senza questi dati)."""
    if caso.numero in (7, 9):
        return caso
    valori = _valori_parti_e_date(caso.numero)
    allegato = ("ALLEGATO - PARTI, DATE E QUALIFICAZIONE", *_frasi_etichettate(valori, ETICHETTE_ALTRE))
    atteso = dict(caso.atteso)
    for campo, valore in valori.items():
        atteso[campo] = {"stato": "fatto", "valore": valore}
    formato = "docx" if caso.numero % 2 else "pdf"
    return Caso(caso.numero, caso.etichetta, (*caso.documenti, ("Allegato Parti Date e Qualificazione.{}", formato, allegato)), atteso)


def _dati_accordo(cliente: str) -> tuple[str, ...]:
    """Parti, preavvisi e sede dichiarati nel contratto stesso (casi 7 e 9, che non hanno allegati)."""
    return (
        *_frasi_etichettate({
            "istituzione_notificante": cliente, "entita_firmatarie": cliente, "fornitore_denominazione": "Fornitore Esempio S.r.l.",
            "preavviso_uscita_istituzione_giorni": "180", "preavviso_uscita_fornitore_giorni": "180",
        }, ETICHETTE_ALTRE),
        *_frasi_etichettate({"indirizzo": SEDE_COMUNE}, ETICHETTE_CONTATTI),  # la sede del Committente basta
    )


def _frasi_etichettate(valori: dict[str, str], etichette: dict[str, str]) -> tuple[str, ...]:
    return tuple(f"{etichette[campo]}: {valore}." for campo, valore in valori.items())


def _con_altre_famiglie(caso: Caso) -> Caso:
    """Aggiunge a un caso la scheda di valutazione e l'allegato di governance (o le assenze, caso 7)."""
    n = caso.numero
    if n in (7, 9):  # assenti: nessun documento in più
        atteso = {**caso.atteso, **{c: {"stato": "non_trovato"} for c in (*ETICHETTE_CRITICITA, *ETICHETTE_CONTATTI)}}
        return Caso(n, caso.etichetta, caso.documenti, atteso)
    formato = "pdf" if n % 2 else "docx"
    scheda = ("SCHEDA DI VALUTAZIONE DELL'ESTERNALIZZAZIONE", *_frasi_etichettate(CRITICITA[n], ETICHETTE_CRITICITA))
    governance = ("ALLEGATO - OVERSIGHT GOVERNANCE", *_frasi_etichettate(CONTATTI[n], ETICHETTE_CONTATTI))
    # la sede del Committente è la stessa in tutto il caso: il contratto dice quella dell'allegato (nessuna contraddizione)
    sede = CONTATTI[n]["indirizzo"]
    principali = [(nome, fmt, tuple(r.replace(SEDE_COMUNE, sede) for r in righe)) for nome, fmt, righe in caso.documenti]
    documenti = [*principali,
                 ("Scheda valutazione outsourcing.{}", formato, scheda),
                 ("Allegato Oversight Governance.{}", "docx" if n % 2 else "pdf", governance)]
    atteso = dict(caso.atteso)
    for campo, valore in CRITICITA[n].items():
        atteso[campo] = {"stato": "fatto", "valore": valore}
    # la valutazione separata legge la stessa dichiarazione dai documenti, ma con le sue ricerche
    atteso["valutazione_criticita_importanza"] = {"stato": "fatto", "valore": CRITICITA[n]["funzione_critica_importante"]}
    for campo, valore in CONTATTI[n].items():
        atteso[campo] = {"stato": "fatto", "valore": valore}
    if n == 8:
        atteso["data_valutazione_criticita"] = {"stato": "conflitto", "alternative": ["14/03/2026", DATA_IN_CONFLITTO]}
        principale = documenti[0]
        documenti[0] = (principale[0], principale[1],
                        (*principale[2], f"{ETICHETTE_CRITICITA['data_valutazione_criticita']}: {DATA_IN_CONFLITTO}."))
    return Caso(n, caso.etichetta, tuple(documenti), atteso)


def genera(cartella: Path) -> dict[int, list[Path]]:
    """Scrive i file di tutti i casi in cartella/caso_N e il gold in cartella/gold.json."""
    percorsi: dict[int, list[Path]] = {}
    gold: dict[str, dict[str, object]] = {}
    for caso in casi():
        sotto = cartella / f"caso_{caso.numero}"
        sotto.mkdir(parents=True, exist_ok=True)
        percorsi[caso.numero] = []
        for modello_nome, formato, paragrafi in caso.documenti:
            percorso = sotto / modello_nome.format(formato)
            (_scrivi_pdf if formato == "pdf" else _scrivi_word)(percorso, paragrafi)
            percorsi[caso.numero].append(percorso)
        gold[str(caso.numero)] = caso.atteso
    (cartella / "gold.json").write_text(json.dumps(gold, ensure_ascii=False, indent=1), encoding="utf-8")
    return percorsi


def prepara(cartella: Path) -> None:
    """Prepara una cartella per `python -m fei_agent.esegui_reali`: caso_N/ con i file e gold.json con chiavi caso_N."""
    genera(cartella)
    gold = json.loads((cartella / "gold.json").read_text(encoding="utf-8"))
    (cartella / "gold.json").write_text(
        json.dumps({f"caso_{n}": v for n, v in gold.items()}, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def _scrivi_word(percorso: Path, paragrafi: tuple[str, ...]) -> None:
    documento = docx.Document()
    for testo in paragrafi:
        documento.add_paragraph(testo)
    documento.save(str(percorso))


def _a_capo(testo: str, larghezza: int = 90) -> list[str]:
    righe: list[str] = []
    corrente = ""
    for parola in testo.split():
        if corrente and len(corrente) + 1 + len(parola) > larghezza:
            righe.append(corrente)
            corrente = parola
        else:
            corrente = f"{corrente} {parola}".strip()
    return [*righe, corrente]


def _scrivi_pdf(percorso: Path, paragrafi: tuple[str, ...]) -> None:
    """PDF minimo con Helvetica (WinAnsi): una riga per riga visiva, pagine da PAGINA_RIGHE righe."""
    righe: list[str] = []
    for testo in paragrafi:
        righe.extend(_a_capo(testo))
    pagine = [righe[i : i + PAGINA_RIGHE] for i in range(0, len(righe), PAGINA_RIGHE)] or [[]]
    oggetti: list[bytes] = []

    def aggiungi(corpo: bytes) -> int:
        oggetti.append(corpo)
        return len(oggetti)

    aggiungi(b"")  # catalogo, riempito dopo
    aggiungi(b"")  # elenco pagine, riempito dopo
    font = aggiungi(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    ids_pagine: list[int] = []
    for pagina in pagine:
        comandi = ["BT", "/F1 10 Tf", "13 TL", "50 700 Td"]
        for riga in pagina:
            sicura = riga.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            comandi.append(f"({sicura}) Tj T*")
        comandi.append("ET")
        flusso = "\n".join(comandi).encode("cp1252", errors="replace")
        contenuto = aggiungi(b"<< /Length %d >>\nstream\n" % len(flusso) + flusso + b"\nendstream")
        ids_pagine.append(
            aggiungi(
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
                % (font, contenuto)
            )
        )
    oggetti[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    figli = b" ".join(b"%d 0 R" % i for i in ids_pagine)
    oggetti[1] = b"<< /Type /Pages /Kids [" + figli + b"] /Count %d >>" % len(ids_pagine)
    uscita = bytearray(b"%PDF-1.4\n")
    offset: list[int] = []
    for numero, corpo in enumerate(oggetti, start=1):
        offset.append(len(uscita))
        uscita += b"%d 0 obj\n" % numero + corpo + b"\nendobj\n"
    inizio_xref = len(uscita)
    uscita += b"xref\n0 %d\n0000000000 65535 f \n" % (len(oggetti) + 1)
    for o in offset:
        uscita += b"%010d 00000 n \n" % o
    uscita += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(oggetti) + 1, inizio_xref)
    percorso.write_bytes(bytes(uscita))


if __name__ == "__main__":
    import sys

    prepara(Path(sys.argv[1]))
    print(f"Contratti sintetici e gold.json scritti in {sys.argv[1]}")
