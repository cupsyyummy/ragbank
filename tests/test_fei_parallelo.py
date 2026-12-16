"""Le chiamate di estrazione partono in parallelo senza cambiare l'esito né i conti."""

import threading
from dataclasses import replace
from pathlib import Path

from fei_agent.config import CONFIG_FEI
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.schemi import Costi
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.llm_finto import LlmRegole
from tests.test_fei_orchestratore import CONFIG_PROVA


def test_unisci_somma_tutti_i_contatori() -> None:
    totale = Costi(ricerche=1)
    totale.aggiungi("a", 10, 1)
    altro = Costi(ricerche_agentiche=2)
    altro.aggiungi("a", 20, 2)
    altro.aggiungi("b", 5, 0)
    totale.unisci(altro)
    assert (totale.token_ingresso, totale.token_uscita, totale.chiamate) == (35, 3, 3)
    assert (totale.ricerche, totale.ricerche_agentiche) == (1, 2)
    assert totale.per_campo == {"a": 33, "b": 5}


class LlmInsieme(LlmRegole):
    """Ogni chiamata aspetta le altre: passa solo se le estrazioni girano davvero insieme."""

    def __init__(self, insieme: int) -> None:
        super().__init__()
        self.barriera = threading.Barrier(insieme, timeout=10)
        self.attesi = insieme
        self.arrivate = 0
        self.lucchetto = threading.Lock()

    def genera_json(self, istruzioni: str, contenuto: str):  # type: ignore[no-untyped-def]
        with self.lucchetto:
            self.arrivate += 1
            aspetta = self.arrivate <= self.attesi  # solo il primo gruppo
        if aspetta:
            self.barriera.wait()
        return super().genera_json(istruzioni, contenuto)


def _analizza(tmp_path: Path, llm: LlmRegole, parallele: int):  # type: ignore[no-untyped-def]
    tmp_path.mkdir()
    file = tuple(genera(tmp_path)[1])
    cfg = replace(CONFIG_FEI, chiamate_parallele=parallele)
    return analizza_caso(RichiestaCaso(1, "Cliente", file), EmbedderFinto(), llm, cfg, config_ricerca=CONFIG_PROVA)


def test_le_chiamate_partono_insieme_e_l_esito_non_cambia(tmp_path: Path) -> None:
    uno = _analizza(tmp_path / "uno", LlmRegole(), 1)
    insieme = LlmInsieme(CONFIG_FEI.chiamate_parallele)
    cinque = _analizza(tmp_path / "cinque", insieme, CONFIG_FEI.chiamate_parallele)
    assert not insieme.barriera.broken and insieme.arrivate >= CONFIG_FEI.chiamate_parallele
    assert cinque.campi == uno.campi
    assert cinque.costi == uno.costi
