"""Caso sintetico LUNGO (13 documenti, corti e lunghi) per misurare quanto filtra la ricerca.

Parte dai sei documenti del caso 1 (che portano tutti i valori del gold) e aggiunge sette documenti di
contorno, in parte molto lunghi, senza paesi, date, importi, nomi o recapiti: il gold del caso 1 resta valido.
Tutto inventato e deterministico (nessuna casualità).

Uso: python -m tests.fixtures.fei.caso_lungo <cartella>
"""

import json
import sys
from pathlib import Path

from tests.fixtures.fei.contratti import _scrivi_pdf, _scrivi_word, casi

ARGOMENTI = (
    "gestione degli accessi", "registrazione degli eventi", "gestione delle modifiche", "continuità del servizio",
    "gestione delle segnalazioni", "formazione del personale", "gestione delle configurazioni", "monitoraggio delle prestazioni",
    "gestione dei rilasci", "controllo della documentazione", "gestione dei fornitori di terze parti", "verifica periodica dei controlli",
)
SOGGETTI = ("Il Fornitore", "Il referente operativo", "Il gruppo di supporto", "Il responsabile del servizio", "Il comitato di gestione")
AZIONI = (
    "documenta le attività svolte", "verifica la coerenza delle procedure", "aggiorna il registro interno", "segnala le anomalie riscontrate",
    "conserva le evidenze per il periodo previsto", "riesamina i risultati con il Committente", "applica le istruzioni operative vigenti",
)
CONDIZIONI = (
    "secondo le procedure concordate tra le parti", "in modo continuativo durante l'erogazione del servizio",
    "con le modalità indicate nell'allegato operativo", "nel rispetto delle priorità stabilite", "senza pregiudizio per gli altri obblighi del contratto",
)


def _sezione(titolo: str, indice: int, paragrafi: int) -> tuple[str, ...]:
    """Una sezione di testo generico: frasi diverse tra loro, nessun dato che il gold possa contraddire."""
    righe = [f"{indice}. {titolo.upper()}"]
    for n in range(paragrafi):
        argomento = ARGOMENTI[(indice + n) % len(ARGOMENTI)]
        frasi = []
        for k in range(3):
            soggetto = SOGGETTI[(indice * 3 + n + k) % len(SOGGETTI)]
            azione = AZIONI[(indice + n * 2 + k) % len(AZIONI)]
            condizione = CONDIZIONI[(n + k * 2 + indice) % len(CONDIZIONI)]
            frasi.append(f"{soggetto} {azione} relativamente a {argomento}, {condizione}.")
        righe.append(f"{indice}.{n + 1} " + " ".join(frasi))
    return tuple(righe)


def _documento_lungo(titolo: str, sezioni: tuple[str, ...], paragrafi_per_sezione: int) -> tuple[str, ...]:
    testo: list[str] = [titolo.upper()]
    for i, sezione in enumerate(sezioni, 1):
        testo.extend(_sezione(sezione, i, paragrafi_per_sezione))
    return tuple(testo)


def documenti_aggiuntivi() -> tuple[tuple[str, str, tuple[str, ...]], ...]:
    """Sette documenti di contorno: (nome file, formato, paragrafi)."""
    return (
        ("Allegato_Tecnico_Servizio.{}", "pdf", _documento_lungo(
            "Allegato tecnico del servizio", ("Architettura funzionale", "Interfacce", "Gestione degli ambienti", "Prestazioni", "Rilasci", "Supporto"), 24)),
        ("Manuale_Operativo.{}", "docx", _documento_lungo(
            "Manuale operativo", ("Premessa", "Ruoli", "Procedure ordinarie", "Procedure straordinarie", "Registri", "Formazione", "Revisione"), 16)),
        ("Condizioni_Generali_di_Servizio.{}", "pdf", _documento_lungo(
            "Condizioni generali di servizio", ("Definizioni", "Ambito", "Obblighi delle parti", "Livelli di servizio generici", "Comunicazioni"), 14)),
        ("Politica_Sicurezza_Informazioni.{}", "docx", _documento_lungo(
            "Politica di sicurezza delle informazioni", ("Principi", "Responsabilità", "Controlli", "Gestione degli incidenti", "Riesame"), 12)),
        ("Rapporto_Verifica_Precedente.{}", "pdf", _documento_lungo(
            "Rapporto di verifica precedente", ("Ambito della verifica", "Metodo", "Osservazioni", "Azioni di miglioramento"), 9)),
        ("Verbale_Riunione_Avvio.{}", "docx", (
            "VERBALE DI RIUNIONE DI AVVIO",
            "Le parti hanno concordato il calendario delle attività preliminari e i referenti per le comunicazioni operative.",
            "È stato deciso di aggiornare il piano di lavoro dopo il primo ciclo di verifiche.",
        )),
        ("Lettera_di_Trasmissione.{}", "pdf", (
            "LETTERA DI TRASMISSIONE",
            "Si trasmette in allegato la documentazione relativa al servizio, per le verifiche di competenza.",
            "Si resta a disposizione per eventuali chiarimenti.",
        )),
    )


def genera_caso_lungo(cartella: Path) -> list[Path]:
    """Scrive i 13 documenti in cartella/documenti e il gold del caso 1 in cartella/gold.json."""
    base = next(c for c in casi() if c.numero == 1)
    sotto = cartella / "documenti"
    sotto.mkdir(parents=True, exist_ok=True)
    percorsi: list[Path] = []
    for nome, formato, paragrafi in (*base.documenti, *documenti_aggiuntivi()):
        percorso = sotto / nome.format(formato)
        (_scrivi_pdf if formato == "pdf" else _scrivi_word)(percorso, paragrafi)
        percorsi.append(percorso)
    (cartella / "gold.json").write_text(json.dumps({"caso_lungo": base.atteso}, ensure_ascii=False, indent=1), encoding="utf-8")
    return percorsi


if __name__ == "__main__":
    for p in genera_caso_lungo(Path(sys.argv[1])):
        print(p.name)
