"""BM25Plus per un singolo documento, con filtro sui termini prima del top-k."""

from collections.abc import Sequence

from rank_bm25 import BM25Plus

from core.config import CONFIG_BM25, ConfigBM25


class IndiceBM25:
    """Indice BM25Plus sui chunk di un documento; le posizioni sono quelle della lista."""

    def __init__(self, token_per_chunk: Sequence[Sequence[str]], cfg: ConfigBM25 = CONFIG_BM25) -> None:
        self._insiemi = [frozenset(token) for token in token_per_chunk]
        # BM25Plus non accetta corpus vuoti né senza token: in quei casi non c'è nulla da trovare
        self._bm25: BM25Plus | None = None
        if any(token_per_chunk):
            corpus = [list(token) for token in token_per_chunk]
            self._bm25 = BM25Plus(corpus, k1=cfg.k1, b=cfg.b, delta=cfg.delta)

    def top_k(self, token_query: Sequence[str], k: int) -> list[tuple[int, float]]:
        """Primi k chunk con almeno un token della query, per punteggio e poi per posizione.

        BM25Plus dà un punteggio positivo anche ai chunk senza i termini cercati,
        quindi il filtro avviene prima del top-k (decisione A2).
        """
        richiesti = frozenset(token_query)
        candidati = [i for i, insieme in enumerate(self._insiemi) if insieme & richiesti]
        if self._bm25 is None or not candidati or k <= 0:
            return []
        punteggi = self._bm25.get_batch_scores(list(token_query), candidati)
        coppie = [(indice, float(punteggio)) for indice, punteggio in zip(candidati, punteggi)]
        coppie.sort(key=lambda coppia: (-coppia[1], coppia[0]))
        return coppie[:k]
