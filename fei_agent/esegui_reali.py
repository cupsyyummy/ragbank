"""Prova su contratti reali, in locale, con risultati AGGREGATI (nessun testo dei contratti).

Struttura della cartella (resta sul tuo computer, fuori dal repo):
    <cartella>/
        gold.json              valori attesi scritti da te (formato in fei_agent/valutazione.py)
        <nome_caso>/           una cartella per contratto/caso, con i suoi PDF e .docx

Uso, con .venv attivo, HF_HUB_OFFLINE=1 e GOOGLE_API_KEY impostata:
    python -m fei_agent.esegui_reali <cartella> [--famiglie cloud|criticita|contatti|tutte] [--agentico]

Stampa solo conteggi, nomi di campo, token e segnalazioni del revisore, con i casi indicati come
FEI-0001, FEI-0002... nell'ordine alfabetico delle cartelle. Non stampa valori estratti, citazioni,
nomi di file o cartelle, testi o traceback. Con --dettaglio-file scrive i valori estratti (per la tua
revisione) in un file JSON locale a tua scelta: non incollarlo in chat.
"""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from core.config import ConfigEmbedding
from core.embedding import EmbedderSentenceTransformers
from fei_agent.config import CONFIG_FEI
from fei_agent.campi import (
    DEFINIZIONI_CLAUSOLE, DEFINIZIONI_CLOUD, DEFINIZIONI_CONTATTI, DEFINIZIONI_CONTRATTO, DEFINIZIONI_CRITICITA,
    DEFINIZIONI_INTERNE, DEFINIZIONI_PARTI, DEFINIZIONI_TUTTE, DEFINIZIONI_VALUTAZIONI, DefinizioneCampo, definizione,
)
from fei_agent.llm import ModelloConPause, ModelloGemini
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.schemi import EsitoCaso, RisultatoCampo
from fei_agent.valutazione import valuta


FAMIGLIE = {
    "cloud": DEFINIZIONI_CLOUD,
    "criticita": DEFINIZIONI_CRITICITA,
    "contatti": DEFINIZIONI_CONTATTI,
    "parti": DEFINIZIONI_PARTI,
    "contratto": DEFINIZIONI_CONTRATTO,
    "clausole": DEFINIZIONI_CLAUSOLE,
    "interne": DEFINIZIONI_INTERNE,
    "valutazioni": DEFINIZIONI_VALUTAZIONI,
    "tutte": DEFINIZIONI_TUTTE,
}


def _gruppi(definizioni: tuple[DefinizioneCampo, ...]) -> list[tuple[str, frozenset[str]]]:
    """Un gruppo di nomi di campo per famiglia, nell'ordine in cui compaiono."""
    nomi: dict[str, set[str]] = {}
    for d in definizioni:
        nomi.setdefault(d.famiglia, set()).add(d.campo.value)
    return [(famiglia, frozenset(campi)) for famiglia, campi in nomi.items()]


def _solo(esito: EsitoCaso, campi: frozenset[str]) -> EsitoCaso:
    """Copia dell'esito con i soli campi di una famiglia, per riepilogare ogni famiglia a parte."""
    return replace(esito, campi=tuple(r for r in esito.campi if r.campo.value in campi))


def _riga_dettaglio(r: RisultatoCampo) -> dict[str, str]:
    """Riga del file di dettaglio locale. I dati di contatto (personali) non si scrivono: solo lo stato."""
    definita = definizione(r.campo)
    valore = "<omesso: dato personale>" if definita.dato_personale and r.valore else r.valore_form
    return {"stato": r.stato.value, "valore": valore}


def main() -> None:
    """Analizza ogni caso della cartella e stampa il riepilogo aggregato."""
    parser = argparse.ArgumentParser(description="Prova aggregata su contratti reali (locale).")
    parser.add_argument("cartella", type=Path)
    parser.add_argument("--famiglie", choices=("cloud", "criticita", "contatti", "tutte"), default="tutte",
                        help="famiglie di campi da estrarre (default: tutte; la soglia 25/30 vale per il cloud)")
    parser.add_argument("--agentico", action="store_true",
                        help="dopo il classico, ricerche aggiuntive per i campi non trovati (max 10 per caso)")
    parser.add_argument("--agentico-ampio", action="store_true",
                        help="come --agentico, ma il modello sceglie in più giri tra ricerca, lettura di pagina e calcolo di data "
                             "(tetto: agentico_chiamate_max_caso chiamate in più per caso)")
    parser.add_argument("--dettaglio-file", type=Path, default=None, help="scrive i valori estratti in un JSON locale")
    args = parser.parse_args()
    if args.agentico_ampio:
        args.agentico = True

    gold = json.loads((args.cartella / "gold.json").read_text(encoding="utf-8"))
    cartelle = sorted(p for p in args.cartella.iterdir() if p.is_dir())
    if set(gold) != {p.name for p in cartelle}:
        raise SystemExit("i casi del gold e le cartelle non coincidono (stampo solo i conteggi): "
                         f"gold {len(gold)}, cartelle {len(cartelle)}")
    definizioni = FAMIGLIE[args.famiglie]
    campi_richiesti = {d.campo.value for d in definizioni}
    mancanti = sum(len(campi_richiesti - set(g)) for g in gold.values())
    if mancanti:
        raise SystemExit(f"nel gold mancano {mancanti} valori attesi per le famiglie richieste")
    cfg = replace(CONFIG_FEI, modo_agentico="ampio") if args.agentico_ampio else CONFIG_FEI
    embedder = EmbedderSentenceTransformers(ConfigEmbedding())
    llm = ModelloConPause(ModelloGemini())
    esiti: dict[str, EsitoCaso] = {}
    gold_per_id: dict[str, dict[str, dict[str, object]]] = {}
    nomi_per_id: dict[str, str] = {}  # solo per il file di dettaglio locale
    for numero, cartella in enumerate(cartelle, start=1):
        file = tuple(p for p in cartella.iterdir() if p.suffix.lower() in (".pdf", ".docx"))
        richiesta = RichiestaCaso(numero, cartella.name, file)
        if not file:
            raise SystemExit(f"caso {richiesta.case_id}: nessun PDF o .docx")
        try:
            esiti[richiesta.case_id] = analizza_caso(richiesta, embedder, llm, cfg, agentico=args.agentico, definizioni=definizioni)
        except Exception as errore:  # niente traceback: potrebbe contenere nomi o testi
            raise SystemExit(f"caso {richiesta.case_id}: errore {type(errore).__name__}") from None
        gold_per_id[richiesta.case_id] = gold[cartella.name]
        nomi_per_id[richiesta.case_id] = cartella.name
        print(f"{richiesta.case_id} fatto ({numero}/{len(cartelle)})")
    for nome, gruppo in _gruppi(definizioni):
        print(f"##### {nome}  (i token sono quelli dell'intero caso)")
        verdetto = nome == "cloud_data_location"  # la soglia 25/30 è definita solo per il cloud
        parziali = {cid: _solo(e, gruppo) for cid, e in esiti.items()}
        if args.agentico:  # il risultato classico è nello stesso esito: un solo giro di chiamate
            classici = {cid: _solo(e.esito_classico, gruppo) for cid, e in esiti.items() if e.esito_classico}
            print("== CLASSICO ==")
            print(valuta(classici, gold_per_id).testo(verdetto=verdetto))
            print("== CON RECUPERO AGENTICO ==")
        print(valuta(parziali, gold_per_id).testo(verdetto=verdetto))
    if args.dettaglio_file:
        dettaglio = {
            nomi_per_id[cid]: {r.campo.value: _riga_dettaglio(r) for r in e.campi}
            for cid, e in esiti.items()
        }
        args.dettaglio_file.write_text(json.dumps(dettaglio, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
