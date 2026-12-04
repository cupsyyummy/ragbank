"""Testo di riempimento verosimile e deterministico: articoli generici senza valori del gold.

Serve a dare ai documenti la lunghezza reale (10-20 pagine) e a creare distrattori per la taratura.
"""

import random

from eval.sintetico.blocchi import Blocco, Paragrafo, Titolo

SOGGETTI = (
    "Il Fornitore", "La Banca", "Ciascuna Parte", "Le Parti", "Il personale del Fornitore",
    "Il referente tecnico", "La funzione competente della Banca", "Il Committente",
)
AZIONI = (
    "si impegna a garantire", "assicura", "è tenuto a rispettare", "provvede a documentare",
    "si obbliga a mantenere", "verifica periodicamente", "comunica tempestivamente",
    "adotta ogni misura idonea a garantire",
)
OGGETTI = (
    "la corretta esecuzione delle attività previste dal presente documento",
    "il rispetto delle procedure interne e della normativa di settore applicabile",
    "la riservatezza delle informazioni acquisite nel corso del rapporto",
    "la tracciabilità delle operazioni svolte e la conservazione della relativa documentazione",
    "la qualità dei servizi resi secondo gli standard professionali di riferimento",
    "il coordinamento con le strutture organizzative interessate",
    "l'aggiornamento della documentazione tecnica e operativa",
    "la gestione delle segnalazioni ricevute dagli utenti",
    "l'adeguatezza delle risorse impiegate rispetto ai volumi di attività",
    "il rispetto dei principi di correttezza e buona fede nell'esecuzione del rapporto",
)
CODE = (
    "secondo quanto previsto dalle condizioni contrattuali",
    "nei limiti di quanto ragionevolmente esigibile",
    "anche mediante il ricorso a strumenti informatici adeguati",
    "fermo restando quanto disposto dagli altri articoli",
    "con le modalità concordate per iscritto tra le Parti",
    "dandone evidenza nei rapporti periodici di servizio",
    "senza oneri aggiuntivi a carico dell'altra Parte",
    "in conformità alle istruzioni impartite di volta in volta",
)
FRASI_LIBERE = (
    "Le comunicazioni operative sono scambiate tramite i canali concordati tra i referenti.",
    "Eventuali modifiche organizzative sono rese note con congruo anticipo.",
    "Le Parti collaborano in buona fede per la soluzione delle eventuali criticità.",
    "Restano salvi gli obblighi derivanti da disposizioni inderogabili di legge.",
    "La documentazione prodotta è conservata per il periodo previsto dalla normativa.",
    "Le attività sono svolte nel rispetto del codice etico adottato dalla Banca.",
    "I rapporti periodici riportano l'andamento delle attività e le azioni correttive.",
    "Le verifiche possono essere effettuate anche da soggetti terzi incaricati.",
)

ARTICOLI_CONTRATTO = (
    "Corrispettivi e fatturazione", "Obblighi generali delle parti", "Personale del Fornitore",
    "Proprietà intellettuale", "Responsabilità e manleva", "Penali", "Forza maggiore",
    "Cessione del contratto", "Codice etico e modello organizzativo", "Antiriciclaggio",
    "Continuità operativa", "Gestione degli incidenti", "Verifiche e collaudi",
    "Tracciabilità dei flussi finanziari", "Spese e oneri fiscali", "Legge applicabile",
    "Foro competente", "Clausola di salvaguardia", "Disposizioni finali", "Rapporti periodici",
)


def generatore(seme: str) -> random.Random:
    """Generatore deterministico: stesso seme, stesso testo."""
    return random.Random(seme)


def frase(casuale: random.Random) -> str:
    """Una frase generica di contratto."""
    if casuale.random() < 0.25:
        return casuale.choice(FRASI_LIBERE)
    return (
        f"{casuale.choice(SOGGETTI)} {casuale.choice(AZIONI)} {casuale.choice(OGGETTI)}, "
        f"{casuale.choice(CODE)}."
    )


def paragrafo(casuale: random.Random, frasi: int, rumore: bool = True) -> Paragrafo:
    """Paragrafo di più frasi generiche, con errori OCR leggeri se rumore."""
    return Paragrafo(" ".join(frase(casuale) for _ in range(frasi)), rumore=rumore)


def articoli(
    casuale: random.Random,
    titoli: tuple[str, ...],
    primo_numero: int,
    paragrafi_per_articolo: tuple[int, int] = (2, 4),
    maiuscolo: bool = True,
) -> list[Blocco]:
    """Articoli numerati di riempimento: titolo su due righe e commi "N.1", "N.2"."""
    blocchi: list[Blocco] = []
    for offset, titolo in enumerate(titoli):
        numero = primo_numero + offset
        blocchi.append(Titolo(titolo.upper() if maiuscolo else titolo, f"{numero}."))
        for comma in range(1, casuale.randint(*paragrafi_per_articolo) + 1):
            testo = " ".join(frase(casuale) for _ in range(casuale.randint(2, 4)))
            blocchi.append(Paragrafo(f"{numero}.{comma} {testo}", rumore=comma % 2 == 0))
    return blocchi
