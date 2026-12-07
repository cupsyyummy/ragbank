"""Parametri di configurazione del servizio."""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

PERCORSO_STOPWORD = Path(__file__).parent / "risorse" / "stopword_it.txt"


@dataclass(frozen=True)
class ConfigInput:
    """Parametri della validazione dell'input OCR."""

    coordinata_min: float = 0.0
    coordinata_max: float = 1.0
    tolleranza_riquadro: float = 0.01  # margine per riquadri OCR appena oltre il bordo
    numero_pagina_max: int = 100_000


@dataclass(frozen=True)
class ConfigChunking:
    """Parametri del chunking. Soglie provvisorie, da tarare sul gold set."""

    # Dimensioni
    max_token: int = 500
    min_token: int = 80
    fattore_token: float = 1.3  # token stimati per parola
    # Intestazioni e piè di pagina
    fascia_alta: float = 0.10
    fascia_bassa: float = 0.90
    min_ripetizioni_intestazione: int = 2
    quota_ripetizione_intestazione: float = 0.5
    min_ripetizioni_cifre_variabili: int = 3
    max_cifre_confrontabili: int = 9
    # Paragrafi
    fattore_spazio_verticale: float = 1.8
    spazio_verticale_min: float = 0.005
    abbreviazioni: tuple[str, ...] = (
        "art.", "artt.", "sig.", "sig.ra", "sigg.", "dott.", "dott.ssa", "avv.", "ing.",
        "prof.", "n.", "nr.", "pag.", "pagg.", "c.c.", "s.p.a.", "s.r.l.", "s.n.c.", "s.a.s.",
        "ecc.", "es.", "cfr.", "co.", "lett.", "d.lgs.", "d.l.", "l.",
    )
    # Parole che, a fine riga, lasciano la frase in sospeso
    parole_sospese: tuple[str, ...] = (
        "a", "ad", "al", "alla", "alle", "agli", "ai", "che", "con", "da", "dal", "dalla",
        "dalle", "dai", "dagli", "dei", "del", "della", "delle", "degli", "di", "e", "ed",
        "gli", "i", "il", "in", "la", "le", "lo", "nel", "nella", "nelle", "nei", "negli",
        "o", "per", "su", "sul", "sulla", "sulle", "sui", "tra", "fra", "un", "una", "uno",
    )
    # Indice del documento
    min_righe_indice: int = 3
    max_righe_interruzione_indice: int = 1
    coda_voce_indice: int = 40  # caratteri finali in cui cercare puntini e pagina
    # Titoli
    max_lunghezza_titolo: int = 100
    min_parole_titolo_maiuscolo: int = 2
    max_righe_titolo: int = 3
    # Titolo breve anche se il testo sotto prosegue in minuscolo (decisione A18)
    max_parole_titolo_breve: int = 3
    parole_inizio_frase: tuple[str, ...] = (
        "il", "lo", "la", "i", "gli", "le", "l'", "un", "uno", "una", "un'", "questo",
        "questa", "questi", "queste", "quello", "quella", "quelli", "quelle", "esso", "essa",
        "essi", "esse", "egli", "ella", "ciò", "chi", "che", "si", "ci", "ne", "tale", "tali",
        "detto", "detta", "ogni", "nessuno", "nessuna", "di", "a", "da", "in", "con", "per",
        "su", "tra", "fra", "del", "dello", "della", "dei", "degli", "delle", "dell'", "al",
        "allo", "alla", "ai", "agli", "alle", "all'", "dal", "dallo", "dalla", "dai", "dagli",
        "dalle", "dall'", "nel", "nello", "nella", "nei", "negli", "nelle", "nell'", "sul",
        "sullo", "sulla", "sui", "sugli", "sulle", "sull'", "col", "coi",
        # congiunzioni e parole di inizio clausola (decisione del 24/11/2026)
        "qualora", "se", "ove", "laddove", "salvo", "fermo", "entro", "ciascuno", "ciascuna",
        "eventuali", "tutti", "tutte", "non", "è", "e'", "sono", "qualsiasi", "qualunque",
        "nonché", "ovvero", "inoltre", "pertanto", "previo", "decorso", "trascorso", "resta",
        "restano", "può", "possono", "deve", "devono", "sarà", "saranno", "viene", "vengono",
        "quest'", "quell'", "nessun", "alcun", "alcuna", "e", "ed", "o",
    )
    min_lettere_maiuscole: int = 3
    parole_unita: tuple[str, ...] = ("euro", "eur", "€", "%", "lire", "giorni", "mesi", "anni")
    # Etichette e valori
    min_lettere_etichetta: int = 2
    max_righe_etichetta: int = 3
    max_parole_continuazione_valore: int = 4
    max_parole_domanda_breve: int = 6  # riga breve sopra le caselle, anche senza "?"
    parole_etichetta_composta: tuple[str, ...] = (
        "codice", "partita", "data", "luogo", "numero", "ragione", "sede",
    )
    # Tabelle
    tolleranza_top_tabella: float = 0.005
    tolleranza_colonna_tabella: float = 0.02
    min_righe_tabella: int = 2
    max_parole_cella: int = 6
    # Layout
    min_quota_etichette: float = 0.5
    # Testo indicizzato: per ora i marcatori di pagina restano fuori (punto A5 del piano)
    marcatori_in_indice: bool = False


@dataclass(frozen=True)
class ConfigTokenizzazione:
    """Parametri della tokenizzazione per BM25."""

    percorso_stopword: Path = PERCORSO_STOPWORD
    lingua_stemmer: str = "italian"
    # Testo usato per l'embedding quando una query contiene solo token di tipo (decisione A5)
    testo_sostitutivo_tipi: tuple[tuple[str, str], ...] = (
        ("__data__", "data"),
        ("__importo__", "importo"),
        ("__cf__", "codice fiscale"),
        ("__piva__", "partita iva"),
        ("__iban__", "iban"),
        ("__percentuale__", "percentuale"),
        ("__telefono__", "telefono"),
        ("__email__", "email"),
    )
    # Telefoni (A27-A31): numero italiano fisso (inizia con 0) o mobile (inizia con 3). Conta solo
    # con un indizio: il prefisso +39/0039 o un'etichetta di telefono come ultima parola prima.
    cifre_telefono_fisso: tuple[int, int] = (6, 11)
    cifre_telefono_mobile: tuple[int, int] = (9, 10)
    cifre_iniziali_fisso: str = "0"
    cifre_iniziali_mobile: str = "3"
    prefisso_telefono: str = "39"
    prefisso_internazionale: str = "00"  # "0041...": numero estero, escluso (A29)
    # spazio, punto, trattino, barra, spazio non separabile, spazio sottile e stretto
    separatori_telefono: str = " .-/   "
    # tolta dai bordi dell'etichetta ("tel.:"); le parole senza lettere né cifre si saltano
    punteggiatura_etichette: str = ".:,;()[]°-–"
    divisori_etichette: str = "/-."  # "tel./fax": parti provate una per una
    parole_etichetta_telefono: tuple[str, ...] = (
        "tel", "telef", "telefono", "telefonico", "telefonica", "cell", "cellulare", "mob",
        "mobile", "fax", "tel/fax", "telefax", "phone", "telephone", "recapito", "recapiti",
    )
    finestra_etichetta_telefono: int = 25  # caratteri prima del numero in cui cercare l'etichetta
    max_gruppi_telefono: int = 6  # gruppi di cifre in una sequenza, prefisso compreso
    max_cifre_parentesi_telefono: int = 3  # "(0)2", "(02) 1234567"
    # Lunghezza dell'IBAN per paese; i paesi non elencati non vengono riconosciuti
    lunghezze_iban: tuple[tuple[str, int], ...] = (
        ("IT", 27), ("SM", 27), ("VA", 22), ("DE", 22), ("FR", 27), ("ES", 24), ("AT", 20),
        ("BE", 16), ("CH", 21), ("GB", 22), ("NL", 18), ("PT", 25), ("LU", 20), ("IE", 22),
        ("MC", 27),
    )
    # Paesi per cui la sola struttura basta, anche con il codice di controllo errato
    paesi_iban_struttura: tuple[str, ...] = ("IT", "SM")
    # Errori OCR corretti nelle posizioni numeriche dell'IBAN italiano (decisione A20)
    correzioni_ocr_iban: tuple[tuple[str, str], ...] = (("O", "0"), ("I", "1"), ("l", "1"))
    max_spazi_iban: int = 2
    separatori_iban: str = " \t "  # spazio, tabulazione, spazio non separabile
    # Limiti degli importi: tengono lineare il tempo delle espressioni regolari
    max_gruppi_migliaia: int = 4
    max_cifre_importo: int = 15


@dataclass(frozen=True)
class ConfigBM25:
    """Parametri di BM25Plus; i valori sono quelli predefiniti di rank_bm25."""

    k1: float = 1.5
    b: float = 0.75
    delta: float = 1.0


@dataclass(frozen=True)
class ConfigEmbedding:
    """Modello di embedding. Granite R2 accetta fino a 32.768 token e non chiede prefissi."""

    modello: str = "ibm-granite/granite-embedding-311m-multilingual-r2"
    # Hash completo del commit del modello su Hugging Face (non un branch come "main"), fissato
    # dopo la prova del 24/11/2026: pesi aggiornati non cambiano i risultati in silenzio.
    # None: la versione più recente
    revisione: str | None = "44399559930365213510b1ee2eb15ded83374f0e"
    batch_size: int = 32
    # Granite è salvato in bfloat16, ma su CPU float32 è risultato 2,6 volte più veloce
    # con vettori equivalenti (prova del 24/11/2026). None: formato salvato nel modello
    tipo_dati: str | None = "float32"
    prompt_query: str | None = None  # la prova con "query: " ha peggiorato i risultati
    prompt_passaggi: str | None = None
    dispositivo: str | None = None  # None: lo sceglie sentence-transformers


@dataclass(frozen=True)
class ConfigArchivio:
    """Archivio degli indici e loro conservazione."""

    cartella: Path = Path("data/indici")  # coperta dal .gitignore
    versione_formato: int = 3  # 3: il campo del documento è documentID (2 aveva documentId; 1 aveva caseId)
    ttl_minuti: int = 30  # dall'ultima ricerca, o dalla creazione (decisione A11)
    # Cartelle senza indice attivo (salvataggio in corso o interrotto) cancellate solo dopo questo
    grazia_secondi: int = 300
    tentativi_lettura: int = 3  # se una reindicizzazione toglie la versione mentre la si legge
    tentativi_sostituzione: int = 5  # su Windows un file aperto da un lettore blocca la sostituzione
    attesa_tentativo_secondi: float = 0.05


@dataclass(frozen=True)
class ConfigIndice:
    """Parametri dell'indice di pratica."""

    input: ConfigInput = field(default_factory=ConfigInput)
    chunking: ConfigChunking = field(default_factory=ConfigChunking)
    tokenizzazione: ConfigTokenizzazione = field(default_factory=ConfigTokenizzazione)
    bm25: ConfigBM25 = field(default_factory=ConfigBM25)
    embedding: ConfigEmbedding = field(default_factory=ConfigEmbedding)
    archivio: ConfigArchivio = field(default_factory=ConfigArchivio)


CONFIG_INPUT = ConfigInput()
CONFIG_CHUNKING = ConfigChunking()
CONFIG_TOKENIZZAZIONE = ConfigTokenizzazione()
CONFIG_BM25 = ConfigBM25()
CONFIG_INDICE = ConfigIndice()


# ---------------------------------------------------------------- ricerca (Fase 5)

PERCORSO_FAMIGLIE = Path(__file__).parent.parent / "config" / "famiglie.json"


class Modalita(StrEnum):
    """Modalità di ricerca: compilazione del form o domanda dell'utente."""

    FORM = "form"
    DOMANDA = "domanda"


class Canali(StrEnum):
    """Canali di ricerca usati: per confrontare le varianti nella valutazione."""

    UNIONE = "unione"
    DENSO = "denso"
    BM25 = "bm25"


@dataclass(frozen=True)
class ConfigModalita:
    """Parametri di ricerca di una modalità (specifica sez. 8)."""

    k_denso: int
    k_bm25: int
    tau: float
    # Preferenza per i documenti del tipo atteso dal gruppo (A7): k più alto e tau più bassa,
    # mai esclusione degli altri documenti
    delta_k_tipo_atteso: int = 1
    delta_tau_tipo_atteso: float = 0.02  # valore tarato in Fase 5 (docs/taratura.md)
    canali: Canali = Canali.UNIONE
    tau_su_bm25: bool = True  # A1: tau vale anche per i candidati trovati da BM25
    # "form": confronto con le query ufficiali (B20); "domanda": mai, query_ufficiali falso (A14)
    verifica_query_ufficiali: bool = True

    def __post_init__(self) -> None:
        """Rifiuta valori che ridurrebbero k o alzerebbero tau per il tipo atteso (mai esclusione)."""
        if min(self.k_denso, self.k_bm25, self.delta_k_tipo_atteso) < 0 or self.delta_tau_tipo_atteso < 0:
            raise ValueError("k e preferenza per tipo devono essere non negativi")


@dataclass(frozen=True)
class ConfigTipiDocumento:
    """Confronto tra documentType e nomi di tipo attesi (A32)."""

    # "All. F", "Allegato 3", "All 12": la prima parola e la lettera/numero che la segue si tolgono
    parole_allegato: tuple[str, ...] = ("all", "allegato")
    max_caratteri_lettera_allegato: int = 3
    estensioni: tuple[str, ...] = ("pdf",)


@dataclass(frozen=True)
class ConfigRicerca:
    """Parametri comuni della ricerca."""

    percorso_famiglie: Path = PERCORSO_FAMIGLIE
    tipi_documento: ConfigTipiDocumento = field(default_factory=ConfigTipiDocumento)
    decimali_coseno: int = 4  # arrotondamento del coseno nell'output


# Tarati sul gold set sintetico il 25/11/2026 con Granite (A24, A26; eval/taratura.py). I coseni di
# Granite sono compressi (giusti ~0,89, sbagliati ~0,85 in "form"), quindi tau è alta. Scelta
# prudente: recall 100% in "form" con margine (cala da 0,88-0,89); in "domanda" tau conta poco.
# Da ritarare in Fase 7 sul gold set reale.
CONFIG: dict[Modalita, ConfigModalita] = {
    Modalita.FORM: ConfigModalita(
        k_denso=3, k_bm25=3, tau=0.87, delta_k_tipo_atteso=1, delta_tau_tipo_atteso=0.02
    ),
    Modalita.DOMANDA: ConfigModalita(
        k_denso=2, k_bm25=2, tau=0.80, delta_k_tipo_atteso=1, delta_tau_tipo_atteso=0.02,
        verifica_query_ufficiali=False,
    ),
}
CONFIG_RICERCA = ConfigRicerca()
