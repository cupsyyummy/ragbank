"""Baseline 0: lo script misura chiamate e caratteri/4 in modo deterministico (dati sintetici, modello finto)."""

from pathlib import Path

from fei_agent.llm import RispostaLLM

from eval.baseline_fei import LlmContatore, misura_tutti


def test_contatore_registra_caratteri_su_quattro() -> None:
    class Interno:
        nome_modello = "stub"

        def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
            return RispostaLLM("{}", token_ingresso=0, token_uscita=0)

    llm = LlmContatore(Interno())  # type: ignore[arg-type]
    llm.genera_json("a" * 40, "b" * 20)
    assert llm.token_per_chiamata == [15]


def test_baseline_nove_casi_deterministica(tmp_path: Path) -> None:
    a = misura_tutti(tmp_path / "a")
    b = misura_tutti(tmp_path / "b")
    assert len(a) == 9 and a == b
    assert all(r["chiamate"] > 0 and r["token_stimati"] == sum(r["token_per_chiamata"]) for r in a)
