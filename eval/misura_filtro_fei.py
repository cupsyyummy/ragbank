"""Quanto legge ogni specialista dell'agente FEI rispetto al totale dei documenti (nessuna chiamata a Gemini).

Uso (sul PC, con il modello Granite in cache):
    set HF_HUB_OFFLINE=1
    python -m eval.misura_filtro_fei <cartella con i documenti del caso>

La ricerca è quella vera (Granite, configurazione dell'agente); il modello linguistico è finto e risponde
"non_trovato". I token sono caratteri/4: una proxy, non i token di Gemini.
"""

import json
import re
import sys
from pathlib import Path

from core.config import ConfigEmbedding
from core.embedding import EmbedderSentenceTransformers
from fei_agent.campi import DEFINIZIONI_TUTTE
from fei_agent.caricamento import carica_caso
from fei_agent.config import CONFIG_FEI
from fei_agent.llm import RispostaLLM
from fei_agent.orchestratore import RichiestaCaso, analizza_caso


class Spia:
    """Modello finto: registra, per ogni chiamata, campi, passaggi e token stimati."""

    nome_modello = "spia"

    def __init__(self) -> None:
        self.righe: list[dict[str, object]] = []

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        testa, _, passaggi = contenuto.partition("PASSAGGI:")
        campi = re.findall(r"^CAMPO: (\w+)$", testa, re.M)
        documenti = re.findall(r'<passaggio documento="([^"]*)"', passaggi)
        testo = "".join(re.findall(r">\n(.*?)\n</passaggio>", passaggi, re.S))  # solo il testo, senza i tag
        self.righe.append({"campi": campi, "passaggi": len(documenti), "documenti": len(set(documenti)),
                           "token_passaggi": len(testo) // 4, "token_istruzioni_e_campi": len(istruzioni + testa) // 4})
        if contenuto.startswith("COMPITO: GRUPPO"):
            return RispostaLLM(json.dumps({"campi": {c: {"stato": "non_trovato"} for c in campi}}), 0, 0)
        return RispostaLLM(json.dumps({"stato": "non_trovato"}), 0, 0)


def misura(cartella: Path) -> None:
    percorsi = sorted(p for p in cartella.iterdir() if p.suffix.lower() in CONFIG_FEI.estensioni_documento)
    documenti = carica_caso(percorsi, CONFIG_FEI)
    totale = sum(len(p["pageText"]) for d in documenti for p in d.dati["pages"]) // 4
    print(f"{len(documenti)} documenti, totale {totale} token (caratteri/4)")
    for d in documenti:
        print(f"  {d.documentName}: {sum(len(p['pageText']) for p in d.dati['pages']) // 4} token")
    spia = Spia()
    analizza_caso(RichiestaCaso(1, "misura", tuple(percorsi)), EmbedderSentenceTransformers(ConfigEmbedding()), spia,
                  definizioni=DEFINIZIONI_TUTTE)
    print("\nspecialista | passaggi | documenti toccati | token passaggi | % del totale | token istruzioni+campi")
    for r in spia.righe:
        campi = r["campi"]
        nome = campi[0] if len(campi) == 1 else f"{len(campi)} campi ({campi[0]}...)"  # type: ignore[index,arg-type]
        print(f"{nome} | {r['passaggi']} | {r['documenti']} | {r['token_passaggi']} | {r['token_passaggi'] * 100 // max(1, totale)}% | {r['token_istruzioni_e_campi']}")  # type: ignore[operator]
    somma = sum(r["token_passaggi"] for r in spia.righe)  # type: ignore[misc]
    print(f"\nSomma dei passaggi su {len(spia.righe)} chiamate: {somma} token (totale documenti: {totale})")


if __name__ == "__main__":
    misura(Path(sys.argv[1]))
