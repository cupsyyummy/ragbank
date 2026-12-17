"""La taratura gira con embedder finto, produce solo numeri e il calcolo del recall è esatto."""

from core.ricerca import Candidato
from eval.taratura_fei import campi_trovati, main, tau_massimo_con_recall_pieno
from tests.embedder_finto import EmbedderFinto


def cand(gruppo: str, posizione: int, coseno: float, atteso: bool = False) -> Candidato:
    return Candidato(gruppo, 0, "D", posizione, f"c{posizione}", coseno, (), atteso, 0.0, True)


def test_recall_richiede_ogni_gruppo_di_evidenza() -> None:
    candidati = [cand("A", 1, 0.9), cand("A", 2, 0.7)]
    giusti = {"A": [{1}, {2}]}  # due frasi di evidenza in due chunk: servono entrambe
    assert campi_trovati(candidati, giusti, 0.7, 0.0) == 1
    assert campi_trovati(candidati, giusti, 0.71, 0.0) == 0  # basta perderne una
    assert campi_trovati(candidati, {"A": [{1}, {3}]}, -1.0, 0.0) == 0  # chunk mai candidato


def test_preferenza_per_tipo_atteso_abbassa_la_soglia() -> None:
    candidati = [cand("A", 1, 0.85, atteso=True)]
    assert campi_trovati(candidati, {"A": [{1}]}, 0.87, 0.02) == 1
    assert campi_trovati(candidati, {"A": [{1}]}, 0.88, 0.02) == 0


def test_tau_massimo_e_il_minimo_dei_migliori_coseni() -> None:
    candidati = {1: [cand("A", 1, 0.9), cand("B", 2, 0.8), cand("B", 3, 0.95)]}
    giusti = {1: {"A": [{1}], "B": [{2, 3}]}}
    assert tau_massimo_con_recall_pieno(candidati, giusti, 0.0) == 0.9  # B vale 0.95, A vale 0.9
    assert campi_trovati(candidati[1], giusti[1], 0.9, 0.0) == 2
    assert campi_trovati(candidati[1], giusti[1], 0.9001, 0.0) == 1
    assert tau_massimo_con_recall_pieno(candidati, {1: {"C": [{9}]}}, 0.0) is None


def test_taratura_con_embedder_finto() -> None:
    r = main(embedder=EmbedderFinto())
    assert r["campi_con_evidenza"] >= 30
    senza_filtro = [x for x in r["tabella"] if x["tau"] == -1.0 and x["k"] == 3][0]
    assert senza_filtro["recall"] == 1.0
    assert all(set(x) == {"k", "tau", "recall", "trovati", "token_per_caso"} for x in r["tabella"])
    assert r["tau_suggerito"] == round(r["tau_massimo_recall_pieno"] - 0.01, 4)
    alto = [x for x in r["tabella"] if x["k"] == 3 and x["tau"] == 0.90][0]
    basso = [x for x in r["tabella"] if x["k"] == 3 and x["tau"] == -1.0][0]
    assert alto["token_per_caso"] <= basso["token_per_caso"]  # più filtro, meno token
