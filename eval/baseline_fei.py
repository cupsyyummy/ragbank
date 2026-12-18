"""Baseline 0 dell'agente FEI: chiamate al modello e caratteri/4 per chiamata sui 9 casi sintetici.

Uso:
    python -m eval.baseline_fei [file_risultati.json]

È una PROXY RELATIVA (confronto prima/dopo una modifica): usa l'embedder finto, la configurazione di prova
e un modello finto; i "token" sono `len(istruzioni + contenuto) // 4`, NON i token reali di Gemini, e la
ricerca non è quella di Granite. Nessuna chiamata di rete, nessun dato reale.
"""

import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from fei_agent.campi import DEFINIZIONI_TUTTE
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.llm import RispostaLLM
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import casi, genera
from tests.llm_finto import LlmRegole
from tests.test_fei_orchestratore import CONFIG_PROVA


class LlmContatore:
    """Avvolge un modello e registra, per ogni chiamata, i caratteri/4 di istruzioni + contenuto."""

    def __init__(self, interno: LlmRegole | None = None) -> None:
        self.interno = interno or LlmRegole()
        self.nome_modello = self.interno.nome_modello
        self.token_per_chiamata: list[int] = []
        self.passaggi_per_chiamata: list[list[str]] = []  # "documento|posizione" dei passaggi di ogni chiamata

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        self.token_per_chiamata.append(len(istruzioni + contenuto) // 4)
        trovati = re.findall(r'<passaggio documento="([^"]*)" posizione="([^"]*)">', contenuto)
        self.passaggi_per_chiamata.append(sorted(f"{d}|{p}" for d, p in trovati))
        return self.interno.genera_json(istruzioni, contenuto)


def misura_caso(numero: int, etichetta: str, percorsi: tuple[Path, ...]) -> dict[str, Any]:
    """Misura un caso: numero di chiamate e token stimati in ingresso (totale e per chiamata)."""
    llm = LlmContatore()
    analizza_caso(RichiestaCaso(numero, etichetta, percorsi), EmbedderFinto(), llm,
                  config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE)
    return {"caso": numero, "chiamate": len(llm.token_per_chiamata),
            "token_stimati": sum(llm.token_per_chiamata), "token_per_chiamata": llm.token_per_chiamata,
            "passaggi_per_chiamata": llm.passaggi_per_chiamata}


def misura_tutti(cartella: Path) -> list[dict[str, Any]]:
    """Misura i 9 casi sintetici generati in `cartella`."""
    file = genera(cartella)
    return [misura_caso(c.numero, c.etichetta, tuple(file[c.numero])) for c in casi()]


def main(argv: list[str]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        righe = misura_tutti(Path(tmp))
    for r in righe:
        print(f"caso {r['caso']}: {r['chiamate']} chiamate, {r['token_stimati']} token stimati")
    print(f"totale: {sum(r['chiamate'] for r in righe)} chiamate, {sum(r['token_stimati'] for r in righe)} token stimati")
    if argv:
        Path(argv[0]).write_text(json.dumps(righe, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
