"""Controllo di un JSON OCR, anche reale, senza stampare il testo del documento.

Stampa solo esito, conteggi, campi e codici di errore. Con --indicizza costruisce anche l'indice
con il modello di embedding reale (serve internet alla prima esecuzione).

Uso dalla cartella del progetto, con .venv attivo:
    python -m eval.controlla_reale data/real/ocrtest.json
    python -m eval.controlla_reale data/real/ocrtest.json --indicizza
"""

import argparse
import json
from pathlib import Path
from typing import Any

from core.config import ConfigArchivio, ConfigEmbedding
from core.embedding import EmbedderSentenceTransformers
from core.indice import indicizza_pratica
from core.input import ErroreInputPratica, analizza_pratica, valida_pratica
from core.storage import ArchivioLocale


def controlla_formato(dati: Any) -> tuple[bool, str]:
    """Esito della validazione: (valido, riga da stampare). Non stampa il testo."""
    try:
        _, avvisi = valida_pratica(analizza_pratica(dati))
    except ErroreInputPratica as errore:
        return False, "ERRORI: " + str([(d.campo, d.codice) for d in errore.dettagli])
    return True, f"OK. Avvisi: {len(avvisi)} {[a.codice for a in avvisi]}"


def indicizza(dati: Any) -> str:
    """Costruisce e salva l'indice con il modello reale; restituisce il riepilogo."""
    embedder = EmbedderSentenceTransformers(ConfigEmbedding())
    risposta = indicizza_pratica(dati, embedder, ArchivioLocale(ConfigArchivio()))
    return (
        f"Indice: documenti {risposta.documenti}, chunk {risposta.chunk}, "
        f"modello {risposta.modello_embedding}, avvisi {[a.codice for a in risposta.avvisi]}"
    )


def main() -> None:
    """Legge il file, controlla il formato e, se richiesto, indicizza."""
    parser = argparse.ArgumentParser(description="Controlla un JSON OCR senza stampare il testo.")
    parser.add_argument("file", type=Path, help="percorso del JSON OCR")
    parser.add_argument("--indicizza", action="store_true", help="costruisce anche l'indice")
    args = parser.parse_args()

    dati = json.loads(args.file.read_text(encoding="utf-8"))
    valido, riga = controlla_formato(dati)
    print(riga)
    if args.indicizza and valido:
        print(indicizza(dati))


if __name__ == "__main__":
    main()
