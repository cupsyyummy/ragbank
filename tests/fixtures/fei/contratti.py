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


RIEMPITIVO = (
    "Il presente contratto ha durata di trentasei mesi dalla data di sottoscrizione e si rinnova tacitamente per periodi di dodici mesi.",
    "Il corrispettivo è fatturato trimestralmente e pagato entro sessanta giorni dal ricevimento della fattura.",
    "Le parti si impegnano a mantenere riservate le informazioni scambiate per tutta la durata del contratto e per cinque anni dopo la cessazione.",
    "Ciascuna parte può recedere dal contratto con preavviso scritto di centottanta giorni, salvo i casi di inadempimento grave.",
    "Il Fornitore risponde dei danni diretti causati da dolo o colpa grave, nei limiti del corrispettivo annuo.",
    "Per ogni controversia è competente in via esclusiva il Foro di Milano.",
)


def _articolo(numero: int, titolo: str, testo: tuple[str, ...]) -> tuple[str, ...]:
    return (f"{numero}. {titolo.upper()}", *testo)


def _contratto(cliente: str, servizi: tuple[str, ...]) -> tuple[str, ...]:
    """Contratto principale: premesse, riempitivo e un articolo sul servizio."""
    return (
        "CONTRATTO DI APPALTO DI SERVIZI",
        f"Tra {cliente}, con sede legale in Via Immaginaria 10, Milano (di seguito il Committente) e Fornitore Esempio S.r.l. (di seguito il Fornitore).",
        *_articolo(1, "Oggetto", ("Il Fornitore eroga al Committente servizi applicativi in ambito cloud, come descritti nel presente articolo.",)),
        *_articolo(2, "Descrizione del servizio", servizi),
        *_articolo(3, "Durata e recesso", RIEMPITIVO[:1] + RIEMPITIVO[3:4]),
        *_articolo(4, "Corrispettivi", RIEMPITIVO[1:2]),
        *_articolo(5, "Riservatezza e responsabilità", (RIEMPITIVO[2], RIEMPITIVO[4])),
        *_articolo(6, "Foro competente", RIEMPITIVO[5:]),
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
    """I sei casi normali, il caso con campi assenti e il caso con fonti in conflitto."""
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
            "SENSITIVE_DATA_TRANSFER": fatto("no"),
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
            "SENSITIVE_DATA_TRANSFER": fatto("no"),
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
            "SENSITIVE_DATA_TRANSFER": fatto("no"),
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
            "SENSITIVE_DATA_TRANSFER": fatto("no"),
        }),
        # Campi assenti: il testo parla solo del modello di servizio; tace su luoghi, deployment, trasferimenti.
        Caso(7, "Cliente Eta", (
            (n, "pdf", _contratto("Cliente Eta S.p.A.", (
                "Il servizio è erogato in modalità Software as a Service (SaaS).",
            ))),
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
            "SENSITIVE_DATA_TRANSFER": assente,
        }),
    )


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
