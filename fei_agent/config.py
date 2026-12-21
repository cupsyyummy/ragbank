"""Parametri dell'agente FEI. Nessun numero nel codice: tutto qui."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RegolaCoerenza:
    """Un confronto tra campi già decisi (anche di famiglie diverse). Segnala, non corregge mai.

    Tipi: `data_non_dopo` (campi: a, b -> a <= b); `giorni_entro_durata` (campi: giorni, inizio, fine -> i giorni
    non superano la durata fine-inizio); `valori_incompatibili` (campi: a, b; `valori`: va, vb -> segnala se a
    contiene va e b contiene vb).
    """

    nome: str
    tipo: str
    campi: tuple[str, ...]
    messaggio: str
    valori: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConfigFEI:
    """Parametri del caricamento, del modello linguistico e della revisione."""

    # Caricamento Word: i .docx non hanno pagine, si raggruppano i paragrafi in pagine virtuali
    paragrafi_per_pagina: int = 25
    margine_alto: float = 0.12  # le righe restano fuori dalle fasce di intestazione/piè di pagina
    margine_basso: float = 0.88
    sinistra_riga_word: float = 0.1
    larghezza_riga_word: float = 0.8
    altezza_riga_word_rapporto: float = 0.5  # altezza della riga sintetica rispetto al passo
    timeout_llm_ms: int = 60_000
    lunghezza_min_estratto: int = 8  # un estratto più corto non è una citazione utile
    campi_riferimento_soglia: int = 30  # la soglia 25 vale per 5 campi x 6 contratti
    # Modello linguistico
    modello_llm: str = field(default_factory=lambda: os.environ.get("FEI_MODELLO_GEMINI", "gemini-3.5-flash"))
    temperatura: float = 0.0
    tentativi_llm: int = 2  # secondo tentativo se il JSON non è valido (gli errori del servizio non si ritentano qui)
    ritenti_campi_mancanti: int = 1  # chiamate in più, solo per i campi che mancano o non sono validi in una risposta di gruppo
    campi_per_chiamata: int = 10  # massimo di campi di una famiglia estratti con una sola chiamata al modello
    # Eccezioni per famiglia: contract_date_notice ha 12 campi estratti (10 + 2 di supporto al calcolo del rinnovo) e resta in una chiamata
    campi_per_chiamata_famiglia: dict[str, int] = field(default_factory=lambda: {"contract_date_notice": 12})
    prezzo_ingresso_milione: float = 0.0  # da impostare col listino approvato; 0 = solo token
    prezzo_uscita_milione: float = 0.0
    # Retrieval classico: una sola ricerca. Agentico (opzionale): al massimo `max_ricerche_agentiche`
    # ricerche aggiuntive per caso, solo per i campi ancora "non trovato"
    max_ricerche_agentiche: int = 10
    max_ricerche_per_campo: int = 2
    # campi estratti in contemporanea (1 = in sequenza); env FEI_CHIAMATE_PARALLELE
    chiamate_parallele: int = field(default_factory=lambda: int(os.environ.get("FEI_CHIAMATE_PARALLELE", "1")))
    # Affidabilità delle chiamate (piano gratuito: circa 5 richieste al minuto, 503/504 frequenti)
    pausa_minima_chiamate_s: float = field(default_factory=lambda: float(os.environ.get("FEI_PAUSA_CHIAMATE_S", "13")))
    tentativi_errori_servizio: int = 4  # in tutto, per gli errori 429/500/503/504
    attesa_iniziale_errori_s: float = 10.0  # raddoppia a ogni tentativo; se il servizio indica l'attesa, si usa quella
    attesa_massima_errori_s: float = 90.0
    codici_errore_ritentabili: tuple[int, ...] = (429, 500, 503, 504)
    # Errori di rete senza codice HTTP (timeout, connessione caduta): si riconoscono dal nome della classe
    # dell'errore o di una sua classe madre (senza importare librerie di rete); stessi tentativi e attese dei codici
    nomi_errori_rete_ritentabili: tuple[str, ...] = ("timeout", "connecterror", "connectionerror", "remoteprotocolerror")
    # soglia tau della ricerca "form" solo per l'agente FEI (taratura sui contratti sintetici: va
    # ricontrollata sui contratti veri); None = usa quella di core/config.py
    tau_form: float | None = 0.81
    max_caratteri_query: int = 300
    max_parole_query: int = 25
    # Guida e taratura
    estensioni_documento: tuple[str, ...] = (".pdf", ".docx")
    radice_casi: Path = Path("data/fei_casi")  # ignorata da git: nomi di clienti e percorsi
    risposte_si_no: tuple[str, ...] = ("sì", "si", "no")  # risposte accettate per SENSITIVE_DATA_TRANSFER
    # Chat per caso (memoria piccola): ultimi turni nel prompt, tutti salvati fino al massimo
    chat_turni_nel_prompt: int = 8
    chat_turni_salvati: int = 200
    chat_max_caratteri_domanda: int = 2000
    # Pagina web locale: solo questo computer
    web_indirizzo: str = "127.0.0.1"
    web_porta: int = 8765
    web_max_byte_documento: int = 50 * 1024 * 1024
    web_max_byte_json: int = 1024 * 1024
    web_timeout_socket_s: float = 60.0
    web_attesa_ms: int = 3000  # ogni quanto la pagina riguarda lo stato di un'analisi in corso
    analista_max_caratteri: int = 100
    # Anagrafica (fase A): valori che non vengono dai contratti
    organo_decisionale_predefinito: str = "Management Board"  # decisione quasi sempre statica; l'analista conferma o cambia
    etichetta_intragruppo: str = "Intragruppo"
    etichetta_fuori_gruppo: str = "Fuori dal gruppo"
    etichetta_ips: str = "IPS"  # solo a mano: l'analista la sceglie, il calcolo non la produce
    campi_anagrafica: tuple[str, ...] = (
        "organo_decisionale", "relazione_gruppo", "fornitore_lei", "fornitore_registrazione", "fornitore_autorita",
    )
    # Ricerca del LEI su GLEIF (nessuna chiave: API pubblica)
    gleif_url: str = "https://api.gleif.org/api/v1/lei-records"
    gleif_fonte: str = "GLEIF (api.gleif.org)"
    gleif_timeout_s: float = 15.0
    gleif_max_risultati: int = 20
    gleif_registro_non_indicato: str = "registro non indicato"
    gleif_ricerca_fallita_motivo: str = "ricerca su GLEIF non riuscita: da compilare a mano o riprovare"
    segnalazione_lei_ambiguo: str = "lei_ambiguo"
    segnalazione_ricerca_non_riuscita: str = "ricerca_lei_non_riuscita"
    gleif_max_byte_risposta: int = 2 * 1024 * 1024
    elenco_gruppo_max_righe: int = 5000
    elenco_gruppo_max_byte: int = 1024 * 1024
    elenco_gruppo_intestazioni: tuple[str, ...] = ("denominazione", "nome", "societa", "azienda", "ragione sociale", "name", "company")
    forme_giuridiche: tuple[str, ...] = (
        "spa", "srl", "sas", "snc", "srls", "scarl", "scpa", "sapa", "ag", "gmbh", "sa", "sl", "nv", "bv", "plc", "ltd", "llc", "inc", "se",
    )
    # Campi cercati online dall'analista: il valore si accetta solo se dichiara il nome della fonte
    campi_con_fonte_obbligatoria: tuple[str, ...] = ("fornitore_lei", "fornitore_registrazione", "fornitore_autorita")
    fonte_max_caratteri: int = 100
    valore_max_caratteri: int = 300
    ordine_confidenza: tuple[str, ...] = ("bassa", "media", "alta")
    confidenza_tetto_dedotto: str = "media"  # un valore dedotto o segnalato non supera questo livello
    confidenza_predefinita: str = "media"  # se il modello non la indica
    segnalazioni_da_rivedere: tuple[str, ...] = (
        "citazioni_non_verificate_scartate", "risposta_llm_non_valida", "recuperato_con_agentico",
        "linguaggio_di_conformita_nel_valore", "linguaggio_di_conformita_nelle_note", "conflitto_ridotto_a_una_alternativa",
        "formato_non_conforme_al_modulo", "opzione_fuori_modulo", "convertito_in_giorni", "citazione_non_pertinente",
    )
    # Coerenza tra famiglie (dopo analisi e rianalisi): le regole segnalano, i valori già decisi non cambiano
    regole_coerenza: tuple[RegolaCoerenza, ...] = (
        RegolaCoerenza("decorrenza_dopo_scadenza", "data_non_dopo", ("data_decorrenza", "data_scadenza"),
                       "la data di decorrenza è successiva alla scadenza"),
        RegolaCoerenza("stipula_dopo_scadenza", "data_non_dopo", ("data_stipula", "data_scadenza"),
                       "la data di stipula è successiva alla scadenza"),
        RegolaCoerenza("preavviso_istituzione_oltre_durata", "giorni_entro_durata",
                       ("preavviso_uscita_istituzione_giorni", "data_decorrenza", "data_scadenza"),
                       "il preavviso della banca supera la durata del contratto"),
        RegolaCoerenza("preavviso_fornitore_oltre_durata", "giorni_entro_durata",
                       ("preavviso_uscita_fornitore_giorni", "data_decorrenza", "data_scadenza"),
                       "il preavviso del fornitore supera la durata del contratto"),
        RegolaCoerenza("modello_servizio_non_cloud_ma_valutazione_cloud", "valori_incompatibili",
                       ("CLOUD_SERVICE_MODELS", "valutazione_cloud"), "il modello di servizio è \"Not applicable\" ma la valutazione dice cloud",
                       ("not applicable", "sì")),
        RegolaCoerenza("deployment_non_cloud_ma_valutazione_cloud", "valori_incompatibili",
                       ("CLOUD_DEPLOYMENT_MODELS", "valutazione_cloud"), "il modello di deployment è \"Not applicable\" ma la valutazione dice cloud",
                       ("not applicable", "sì")),
        RegolaCoerenza("criticita_si_ma_valutazione_no", "valori_incompatibili",
                       ("funzione_critica_importante", "valutazione_criticita_importanza"),
                       "la funzione è dichiarata critica o importante in un campo e non critica nell'altro", ("sì", "no")),
        RegolaCoerenza("criticita_no_ma_valutazione_si", "valori_incompatibili",
                       ("funzione_critica_importante", "valutazione_criticita_importanza"),
                       "la funzione è dichiarata non critica in un campo e critica o importante nell'altro", ("no", "sì")),
    )
    prefisso_incoerenza: str = "incoerenza:"
    # unità dei preavvisi (radice della parola -> giorni); il mese vale 30 giorni
    giorni_per_unita: dict[str, int] = field(default_factory=lambda: {
        "giorn": 1, "day": 1, "settiman": 7, "week": 7, "mes": 30, "month": 30, "ann": 365, "year": 365,
    })
    # Rinnovo: unità -> (mesi di calendario, giorni); numeri scritti in lettere; tetto ai periodi aggiunti
    unita_rinnovo: dict[str, tuple[int, int]] = field(default_factory=lambda: {
        "mes": (1, 0), "month": (1, 0), "trimestr": (3, 0), "quarter": (3, 0), "semestr": (6, 0), "ann": (12, 0), "year": (12, 0),
        "giorn": (0, 1), "day": (0, 1), "settiman": (0, 7), "week": (0, 7),
    })
    numeri_in_lettere: dict[str, int] = field(default_factory=lambda: {
        "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9,
        "dieci": 10, "dodici": 12, "diciotto": 18, "ventiquattro": 24, "trentasei": 36, "sessanta": 60,
    })
    rinnovo_max_periodi: int = 1000
    soglia_testo: float = 0.6  # somiglianza minima (Jaccard sulle parole) per considerare uguali due descrizioni
    risposte_si_no_positive: tuple[str, ...] = ("sì", "si", "yes", "true")
    k_griglia: tuple[int, ...] = (2, 3, 4)
    tau_griglia: tuple[float, ...] = (-1.0, 0.80, 0.82, 0.84, 0.85, 0.86, 0.87, 0.88, 0.89, 0.90)
    margine_tau: float = 0.01  # sotto il tau più alto che mantiene il recall pieno
    caratteri_per_token: int = 4  # stima grossolana
    frase_comune_min_caratteri: int = 40  # un testo più corto, ripetuto in più campi, non vale la sigla
    frase_comune_min_ripetizioni: int = 2  # nel prompt di gruppo, un testo uguale in 2+ campi si scrive una volta
    token_istruzioni_estrazione: int = 400  # istruzioni e intestazione del prompt di ogni campo
    # Valutazione: soglia sul gold set cloud (valori corretti su 30 = 5 campi x 6 contratti)
    soglia_corretti: int = 25
    # Revisore
    termini_conformita: tuple[str, ...] = (
        r"\bconform\w*", r"\bnon conform\w*", r"\bcomplian\w*", r"\bapprovat\w*", r"\bapprova\w*",
        r"\bin linea con (la )?normativa", r"\brispett\w+ (la |il )?(normativa|DORA|GDPR)",
        r"\bparere legale", r"\bnulla osta\b", r"\bautorizzat\w*", r"\bidone\w*",
    )
    # in più, solo per le risposte della chat (parole di valutazione che non deve usare)
    termini_conformita_chat: tuple[str, ...] = (r"\badeguat\w*", r"\ba norma\b", r"\blegittim\w*", r"\bcompatibil\w*", r"\bregolare\b")
    valori_assenza_vietati: tuple[str, ...] = (
        "non applicabile", "n/a", "na", "nd", "n.d.", "nessuno", "-", "—", "non specificato",
        "non indicato", "sconosciuto", "unknown",
    )


# Sinonimi per confrontare valori equivalenti nella valutazione (paesi, città, modelli cloud)
SINONIMI_PAESI: dict[str, str] = {
    "italia": "italia", "italy": "italia", "roma": "italia", "milano": "italia", "torino": "italia",
    "spagna": "spagna", "spain": "spagna", "madrid": "spagna",
    "francia": "francia", "france": "francia", "parigi": "francia",
    "germania": "germania", "germany": "germania", "francoforte": "germania", "frankfurt": "germania",
    "paesi bassi": "paesi bassi", "olanda": "paesi bassi", "netherlands": "paesi bassi", "amsterdam": "paesi bassi",
    "irlanda": "irlanda", "ireland": "irlanda", "dublino": "irlanda", "dublin": "irlanda",
    "portogallo": "portogallo", "portugal": "portogallo", "lisbona": "portogallo",
    "india": "india", "stati uniti": "stati uniti", "usa": "stati uniti", "united states": "stati uniti",
    "svizzera": "svizzera", "switzerland": "svizzera", "regno unito": "regno unito", "uk": "regno unito",
    "united kingdom": "regno unito", "belgio": "belgio", "belgium": "belgio", "austria": "austria",
    "polonia": "polonia", "poland": "polonia", "lussemburgo": "lussemburgo", "luxembourg": "lussemburgo",
}
SINONIMI_MODELLI: dict[str, str] = {
    "saas": "saas", "software as a service": "saas", "paas": "paas", "platform as a service": "paas",
    "iaas": "iaas", "infrastructure as a service": "iaas",
    "public": "public", "pubblico": "public", "private": "private", "privato": "private",
    "hybrid": "hybrid", "ibrido": "hybrid", "community": "community", "comunità": "community",
    "other": "other", "altro": "other", "not applicable": "not applicable",
}
MESI: dict[str, int] = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7,
    "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
}
MESI_INGLESI: tuple[str, ...] = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
)

CONFIG_FEI = ConfigFEI()
