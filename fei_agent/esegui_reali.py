"""Prova su contratti reali, in locale, con risultati AGGREGATI (nessun testo dei contratti).

Struttura della cartella (resta sul tuo computer, fuori dal repo):
    <cartella>/
        gold.json              valori attesi scritti da te (formato in fei_agent/valutazione.py)
        <nome_caso>/           una cartella per contratto/caso, con i suoi PDF e .docx

Uso, con .venv attivo, HF_HUB_OFFLINE=1 e GOOGLE_API_KEY impostata:
    python -m fei_agent.esegui_reali <cartella> [--agentico]

Stampa solo conteggi, nomi di campo, token e segnalazioni del revisore, con i casi indicati come
FEI-0001, FEI-0002... nell'ordine alfabetico delle cartelle. Non stampa valori estratti, citazioni,
nomi di file o cartelle, testi o traceback. Con --dettaglio-file scrive i valori estratti (per la tua
revisione) in un file JSON locale a tua scelta: non incollarlo in chat.
"""

import argparse
import json
from pathlib import Path

from core.config import ConfigEmbedding
from core.embedding import EmbedderSentenceTransformers
from fei_agent.llm import ModelloGemini
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.schemi import EsitoCaso
from fei_agent.valutazione import valuta


def main() -> None:
    """Analizza ogni caso della cartella e stampa il riepilogo aggregato."""
    parser = argparse.ArgumentParser(description="Prova aggregata su contratti reali (locale).")
    parser.add_argument("cartella", type=Path)
    parser.add_argument("--agentico", action="store_true",
                        help="dopo il classico, ricerche aggiuntive per i campi non trovati (max 10 per caso)")
    parser.add_argument("--dettaglio-file", type=Path, default=None, help="scrive i valori estratti in un JSON locale")
    args = parser.parse_args()

    gold = json.loads((args.cartella / "gold.json").read_text(encoding="utf-8"))
    cartelle = sorted(p for p in args.cartella.iterdir() if p.is_dir())
    if set(gold) != {p.name for p in cartelle}:
        raise SystemExit("i casi del gold e le cartelle non coincidono (stampo solo i conteggi): "
                         f"gold {len(gold)}, cartelle {len(cartelle)}")
    embedder = EmbedderSentenceTransformers(ConfigEmbedding())
    llm = ModelloGemini()
    esiti: dict[str, EsitoCaso] = {}
    gold_per_id: dict[str, dict[str, dict[str, object]]] = {}
    nomi_per_id: dict[str, str] = {}  # solo per il file di dettaglio locale
    for numero, cartella in enumerate(cartelle, start=1):
        file = tuple(p for p in cartella.iterdir() if p.suffix.lower() in (".pdf", ".docx"))
        richiesta = RichiestaCaso(numero, cartella.name, file)
        if not file:
            raise SystemExit(f"caso {richiesta.case_id}: nessun PDF o .docx")
        try:
            esiti[richiesta.case_id] = analizza_caso(richiesta, embedder, llm, agentico=args.agentico)
        except Exception as errore:  # niente traceback: potrebbe contenere nomi o testi
            raise SystemExit(f"caso {richiesta.case_id}: errore {type(errore).__name__}") from None
        gold_per_id[richiesta.case_id] = gold[cartella.name]
        nomi_per_id[richiesta.case_id] = cartella.name
        print(f"{richiesta.case_id} fatto ({numero}/{len(cartelle)})")
    if args.agentico:  # il risultato classico è nello stesso esito: un solo giro di chiamate
        classici = {cid: e.esito_classico for cid, e in esiti.items() if e.esito_classico}
        print("== CLASSICO ==")
        print(valuta(classici, gold_per_id).testo())
        print("== CON RECUPERO AGENTICO ==")
    print(valuta(esiti, gold_per_id).testo())
    if args.dettaglio_file:
        dettaglio = {
            nomi_per_id[cid]: {r.campo.value: {"stato": r.stato.value, "valore": r.valore_form} for r in e.campi}
            for cid, e in esiti.items()
        }
        args.dettaglio_file.write_text(json.dumps(dettaglio, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
