"""Test di BM25Plus per documento, con il filtro sui termini prima del top-k."""

from core.bm25 import IndiceBM25
from core.config import ConfigBM25
from core.tokenizzazione import tokenizza, tokenizza_query


def indice_di(*testi: str) -> IndiceBM25:
    """Indice BM25 su chunk inventati."""
    return IndiceBM25([tokenizza(testo) for testo in testi])


def test_chunk_senza_termini_esclusi() -> None:
    indice = indice_di("durata del contratto", "canone mensile", "recesso e preavviso", "sede")
    risultato = indice.top_k(tokenizza_query("durata"), 4)
    assert [posizione for posizione, _ in risultato] == [0]


def test_ordinamento_per_punteggio() -> None:
    indice = indice_di("canone", "durata durata del contratto", "durata")
    risultato = indice.top_k(tokenizza_query("durata contratto"), 3)
    assert [posizione for posizione, _ in risultato] == [1, 2]
    assert risultato[0][1] > risultato[1][1]


def test_parita_risolte_per_posizione() -> None:
    indice = indice_di("durata", "canone", "durata")
    risultato = indice.top_k(tokenizza_query("durata"), 2)
    assert [posizione for posizione, _ in risultato] == [0, 2]
    assert risultato[0][1] == risultato[1][1]


def test_limite_k() -> None:
    indice = indice_di("durata uno", "durata due", "durata tre")
    assert len(indice.top_k(tokenizza_query("durata"), 2)) == 2
    assert indice.top_k(tokenizza_query("durata"), 0) == []


def test_query_vuota() -> None:
    assert indice_di("durata").top_k([], 3) == []


def test_documento_senza_chunk() -> None:
    assert IndiceBM25([]).top_k(tokenizza_query("durata"), 3) == []


def test_chunk_senza_token() -> None:
    assert IndiceBM25([[], []]).top_k(tokenizza_query("durata"), 3) == []


def test_documento_di_un_solo_chunk() -> None:
    risultato = indice_di("dichiarazione del cliente").top_k(tokenizza_query("dichiarazione"), 3)
    assert len(risultato) == 1
    assert risultato[0][1] > 0


def test_token_di_tipo_trovati() -> None:
    indice = indice_di("decorrenza dal 01/01/2030", "canone mensile")
    risultato = indice.top_k(tokenizza_query("__data__"), 2)
    assert [posizione for posizione, _ in risultato] == [0]


def test_parametri_configurabili() -> None:
    corpus = [tokenizza("durata durata"), tokenizza("durata")]
    query = tokenizza_query("durata")
    base = IndiceBM25(corpus).top_k(query, 2)
    diverso = IndiceBM25(corpus, ConfigBM25(k1=0.5, b=0.0, delta=0.0)).top_k(query, 2)
    assert len(base) == len(diverso) == 2
    assert base != diverso


def test_determinismo() -> None:
    indice = indice_di("durata del contratto", "durata", "recesso")
    query = tokenizza_query("durata contratto")
    assert indice.top_k(query, 3) == indice.top_k(query, 3)
