"""Taratura di k, tau e preferenza per tipo sul gold set sintetico (A24, A26), con il modello vero.

Uso: python -m eval.taratura [cartella_gold] [file_risultati.json] [cartella_cache_indici]
Stampa e salva solo numeri aggregati.
"""

import itertools
import json
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path
from statistics import quantiles
from typing import Any

from core.config import CONFIG_INDICE, Canali, ConfigArchivio, ConfigModalita
from core.storage import ArchivioLocale
from core.embedding import EmbedderSentenceTransformers
from core.famiglie import carica_famiglie
from eval.esegui import EmbedderConMemoria, Valutazione, carica_indici, valuta_domande, valuta_form
from eval.gold import leggi_domande, leggi_gold
from eval.sintetico.genera import CARTELLA

# Griglia: valori ragionevoli attorno a quelli provvisori della specifica
K = (2, 3, 4, 5)
TAU = (-1.0, 0.80, 0.82, 0.84, 0.85, 0.86, 0.87, 0.88, 0.89)
DELTA_K = (0, 1, 2)
DELTA_TAU = (0.0, 0.02, 0.04)


def riga(nome: str, cfg: ConfigModalita, valutazione: Valutazione) -> dict[str, Any]:
    """Riga di risultato: parametri e numeri aggregati."""
    r = valutazione.riepilogo
    return {
        "modalita": nome,
        **{k: (v.value if isinstance(v, Canali) else v) for k, v in asdict(cfg).items()},
        "recall": round(r.recall, 4),
        "trovati": r.trovati,
        "campi": r.campi,
        "campi_senza_estratto_nell_indice": r.campi_senza_estratto_nell_indice,
        "recall_per_famiglia": {f: round(x, 3) for f, x in r.recall_per_famiglia.items()},
        "chunk_per_pratica": round(r.chunk_restituiti, 1),
        "token_per_pratica": round(r.token_restituiti),
    }


def distribuzione(valori: tuple[float, ...]) -> dict[str, float]:
    """Quartili e decili estremi di una distribuzione di coseni."""
    if len(valori) < 10:
        return {}
    decili = quantiles(valori, n=10)
    quartili = quantiles(valori, n=4)
    return {"p10": round(decili[0], 3), "p25": round(quartili[0], 3), "p50": round(quartili[1], 3),
            "p75": round(quartili[2], 3), "p90": round(decili[-1], 3), "n": len(valori)}


def main(cartella: Path = CARTELLA, uscita: Path | None = None, cache: Path | None = None) -> None:
    inizio = time.perf_counter()
    embedder = EmbedderConMemoria(EmbedderSentenceTransformers(CONFIG_INDICE.embedding))
    # Cache degli indici: conservazione lunghissima, è solo per ripetere la taratura
    archivio = ArchivioLocale(ConfigArchivio(cartella=cache, ttl_minuti=10**7)) if cache else None
    indici = carica_indici(sorted(cartella.glob("SINT-*.json")), embedder, archivio)
    print(f"indici: {len(indici)} pratiche, {sum(len(i.chunk) for i in indici)} chunk, "
          f"{time.perf_counter() - inizio:.0f} s", flush=True)
    gold = leggi_gold(cartella / "gold.csv")
    casi = leggi_domande(cartella / "domande.csv")
    catalogo = carica_famiglie()
    risultati: dict[str, Any] = {"form": [], "domanda": [], "distribuzioni": {}}

    # Distribuzione dei coseni dei candidati giusti e sbagliati, senza filtro tau
    for nome, k in (("form", 3), ("domanda", 2)):
        cfg = ConfigModalita(k_denso=k, k_bm25=k, tau=-1.0)
        v = (valuta_form(indici, gold, embedder, catalogo, cfg) if nome == "form"
             else valuta_domande(indici, gold, casi, embedder, catalogo, cfg))
        risultati["distribuzioni"][nome] = {
            "giusti": distribuzione(v.riepilogo.coseni_giusti),
            "sbagliati": distribuzione(v.riepilogo.coseni_sbagliati),
        }
        print(nome, json.dumps(risultati["distribuzioni"][nome]), flush=True)

    for k_denso, k_bm25, tau, delta_k, delta_tau in itertools.product(K, K, TAU, DELTA_K, DELTA_TAU):
        cfg = ConfigModalita(k_denso, k_bm25, tau, delta_k, delta_tau)
        risultati["form"].append(riga("form", cfg, valuta_form(indici, gold, embedder, catalogo, cfg)))
        risultati["domanda"].append(
            riga("domanda", cfg, valuta_domande(indici, gold, casi, embedder, catalogo, cfg))
        )
    # Varianti di canale (specifica sez. 10) con i valori provvisori
    for canali, nome in itertools.product((Canali.DENSO, Canali.BM25), ("form", "domanda")):
        cfg = replace(ConfigModalita(3, 3, -1.0), canali=canali)
        v = (valuta_form(indici, gold, embedder, catalogo, cfg) if nome == "form"
             else valuta_domande(indici, gold, casi, embedder, catalogo, cfg))
        risultati.setdefault("varianti", []).append(riga(nome, cfg, v))
    print(f"fine: {time.perf_counter() - inizio:.0f} s", flush=True)
    if uscita:
        uscita.write_text(json.dumps(risultati, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    argomenti = sys.argv[1:]
    main(
        Path(argomenti[0]) if argomenti else CARTELLA,
        Path(argomenti[1]) if len(argomenti) > 1 else None,
        Path(argomenti[2]) if len(argomenti) > 2 else None,
    )
