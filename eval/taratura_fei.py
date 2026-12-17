"""Taratura di k e tau per le query del cloud sui contratti SINTETICI dell'agente FEI, col modello vero.

Uso (sul tuo computer, con HF_HUB_OFFLINE=1 dopo il primo scaricamento di Granite):
    python -m eval.taratura_fei [file_risultati.json]

I passaggi "giusti" sono quelli che contengono le frasi trovate da un estrattore a regole (quello dei
test, importato da tests/) su TUTTI i chunk del caso: una verità di riferimento, non misura Gemini. Stampa solo
numeri aggregati. La taratura vera resta quella sui contratti reali; questa dà un punto di partenza.
"""

import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from statistics import quantiles
from typing import Any

from core.config import CONFIG, CONFIG_INDICE, ConfigArchivio, Modalita
from core.embedding import Embedder
from core.indice import IndicePratica, indicizza_pratica
from core.ricerca import Candidato, trova_candidati
from core.schemi import ChunkTrovato, GruppoQuery
from core.storage import ArchivioLocale
from fei_agent.agenti import costruisci_contenuto
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.campi import DEFINIZIONI, catalogo_cloud
from fei_agent.caricamento import carica_caso, pratica_da_documenti
from fei_agent.revisore import normalizza
from tests.fixtures.fei.contratti import casi, genera
from tests.llm_finto import LlmRegole



def gruppi_evidenza(indice: IndicePratica, cfg: ConfigFEI = CONFIG_FEI) -> dict[str, list[set[int]]]:
    """Per campo con valore atteso, un gruppo di chunk per ogni frase di evidenza trovata dall'oracolo.

    Il campo è recuperato solo se ogni gruppo ha almeno un chunk passato dal filtro.
    """
    tutti = [
        ChunkTrovato(chunk_id=c.chunk_id, documentName=c.documentName, pageIds=[], pagine=[c.pagine[0]],
                     sezione="", percorso="", gruppi=[], trovato_da=[], coseno=0.0, testo=c.testo)
        for c in indice.chunk
    ]
    oracolo = LlmRegole()
    risultato: dict[str, list[set[int]]] = {}
    for definizione in DEFINIZIONI:
        risposta = json.loads(oracolo.genera_json("", costruisci_contenuto(definizione, tutti, {})).testo)
        estratti = [c["estratto"] for c in risposta["citazioni"]]
        estratti += [c["estratto"] for a in risposta["alternative"] for c in a["citazioni"]]
        gruppi = []
        for estratto in dict.fromkeys(e for e in estratti if len(normalizza(e)) >= cfg.lunghezza_min_estratto):
            posizioni = {p for p, c in enumerate(indice.chunk) if normalizza(estratto) in normalizza(c.testo)}
            if posizioni:
                gruppi.append(posizioni)
        if gruppi:
            risultato[definizione.campo.value] = gruppi
    return risultato


def migliori_coseni(candidati: list[Candidato], campo: str, gruppo: set[int], delta: float) -> float | None:
    """Coseno più alto (con la preferenza per il tipo atteso) tra i candidati giusti del gruppo."""
    valori = [c.coseno + (delta if c.tipo_atteso else 0.0) for c in candidati if c.gruppo == campo and c.posizione in gruppo]
    return max(valori) if valori else None


def campi_trovati(candidati: list[Candidato], giusti: dict[str, list[set[int]]], tau: float, delta: float) -> int:
    """Campi con ogni gruppo di evidenza raggiunto da un candidato con coseno (+ preferenza) >= tau."""
    trovati = 0
    for campo, gruppi in giusti.items():
        migliori = [migliori_coseni(candidati, campo, g, delta) for g in gruppi]
        trovati += all(m is not None and m >= tau for m in migliori)
    return trovati


def tau_massimo_con_recall_pieno(candidati: dict[int, list[Candidato]], giusti: dict[int, dict[str, list[set[int]]]], delta: float) -> float | None:
    """Il tau più alto che non perde nessuna evidenza (None se qualche gruppo non è mai candidato)."""
    tutti: list[float] = []
    for n, per_campo in giusti.items():
        for campo, gruppi in per_campo.items():
            for g in gruppi:
                m = migliori_coseni(candidati[n], campo, g, delta)
                if m is None:
                    return None
                tutti.append(m)
    return min(tutti) if tutti else None


def token_caso(indice: IndicePratica, candidati: list[Candidato], tau: float, delta: float, cfg: ConfigFEI = CONFIG_FEI) -> int:
    """Token stimati di un caso: per ogni campo con passaggi, istruzioni più i suoi chunk (come in produzione)."""
    totale = 0
    for definizione in DEFINIZIONI:
        posizioni = {
            c.posizione for c in candidati
            if c.gruppo == definizione.campo.value and c.coseno >= tau - (delta if c.tipo_atteso else 0.0)
        }
        if posizioni:  # senza passaggi il modello non viene chiamato
            testo = sum(len(indice.chunk[p].testo) for p in posizioni)
            totale += cfg.token_istruzioni_estrazione + testo // cfg.caratteri_per_token
    return totale


def distribuzione(valori: list[float]) -> dict[str, float]:
    """Decili estremi e quartili di una distribuzione di coseni."""
    if len(valori) < 10:
        return {"n": len(valori)}
    d, q = quantiles(valori, n=10), quantiles(valori, n=4)
    return {"p10": round(d[0], 3), "p25": round(q[0], 3), "p50": round(q[1], 3),
            "p75": round(q[2], 3), "p90": round(d[-1], 3), "n": len(valori)}


def main(uscita: Path | None = None, embedder: Embedder | None = None) -> dict[str, Any]:
    """Esegue la taratura. `embedder` serve ai test; di norma è Granite."""
    if embedder is None:
        from core.embedding import EmbedderSentenceTransformers

        embedder = EmbedderSentenceTransformers(CONFIG_INDICE.embedding)
    catalogo = catalogo_cloud()
    gruppi = [GruppoQuery(nome=d.campo.value, query=list(d.query)) for d in DEFINIZIONI]
    with tempfile.TemporaryDirectory(prefix="fei_tar_") as cartella:
        base = Path(cartella)
        file = genera(base / "contratti")
        archivio = ArchivioLocale(ConfigArchivio(cartella=base / "indici", ttl_minuti=10**7))
        indici: dict[int, IndicePratica] = {}
        for caso in casi():
            documenti = carica_caso(file[caso.numero])
            indicizza_pratica(pratica_da_documenti(f"FEI-{caso.numero:04d}", documenti), embedder, archivio)
            indici[caso.numero] = archivio.carica(f"FEI-{caso.numero:04d}")
    giusti = {n: gruppi_evidenza(i) for n, i in indici.items()}
    coppie = sum(len(g) for g in giusti.values())
    delta = CONFIG[Modalita.FORM].delta_tau_tipo_atteso
    risultati: dict[str, Any] = {"campi_con_evidenza": coppie, "distribuzioni": {}, "tabella": []}
    base_cfg = CONFIG[Modalita.FORM]
    for k in CONFIG_FEI.k_griglia:
        cfg = replace(base_cfg, k_denso=k, k_bm25=k, tau=-1.0)
        candidati = {n: trova_candidati(i, gruppi, embedder, catalogo, cfg) for n, i in indici.items()}
        if k == base_cfg.k_denso:
            # un valore per (caso, campo, chunk): il coseno più alto, come dopo la deduplica
            migliore: dict[tuple[int, str, int], float] = {}
            for n, cs in candidati.items():
                for c in cs:
                    chiave = (n, c.gruppo, c.posizione)
                    migliore[chiave] = max(migliore.get(chiave, -1.0), c.coseno)
            giusti_piatti = {(n, campo, p) for n, g in giusti.items() for campo, gr in g.items() for gruppo in gr for p in gruppo}
            ok = [v for k_, v in migliore.items() if k_ in giusti_piatti]
            ko = [v for k_, v in migliore.items() if k_ not in giusti_piatti]
            risultati["distribuzioni"] = {"giusti": distribuzione(ok), "sbagliati": distribuzione(ko)}
            print("coseni", json.dumps(risultati["distribuzioni"]), flush=True)
            massimo = tau_massimo_con_recall_pieno(candidati, giusti, delta)
            risultati["tau_massimo_recall_pieno"] = None if massimo is None else round(massimo, 4)
            risultati["tau_suggerito"] = None if massimo is None else round(massimo - CONFIG_FEI.margine_tau, 4)
        for tau in CONFIG_FEI.tau_griglia:
            trovati = sum(campi_trovati(candidati[n], giusti[n], tau, delta) for n in indici)
            token = sum(token_caso(indici[n], candidati[n], tau, delta) for n in indici)
            riga = {"k": k, "tau": tau, "recall": round(trovati / max(coppie, 1), 4), "trovati": trovati,
                    "token_per_caso": token // len(indici)}
            risultati["tabella"].append(riga)
            print(json.dumps(riga), flush=True)
    print(f"tau massimo con recall pieno (k {base_cfg.k_denso}): {risultati.get('tau_massimo_recall_pieno')}; "
          f"suggerito (margine {CONFIG_FEI.margine_tau}): {risultati.get('tau_suggerito')}")
    if uscita:
        uscita.write_text(json.dumps(risultati, ensure_ascii=False, indent=1), encoding="utf-8")
    return risultati


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
