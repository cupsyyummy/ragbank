"""Test della ricerca: tau, preferenza per tipo, deduplica, ordine, canali, modalità, archivio."""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from core.config import CONFIG, Canali, ConfigArchivio, ConfigModalita, Modalita
from core.embedding import Matrice, normalizza
from core.famiglie import Famiglia, crea_catalogo
from core.indice import IndiceNonDisponibile, IndicePratica, ModelloIncompatibile, indicizza_pratica
from core.ricerca import (
    ErroreRichiestaRicerca,
    analizza_richiesta,
    cerca,
    componi_risultato,
    trova_candidati,
)
from core.schemi import Canale, Chunk, CodiceAvviso, GruppoQuery, Layout, RichiestaRicerca
from core.storage import ArchivioLocale
from core.tokenizzazione import tokenizza
from tests.embedder_finto import EmbedderFinto

FIXTURE = Path(__file__).parent / "fixtures" / "pratica_minima.json"


class EmbedderVettori:
    """Embedder che restituisce vettori scelti dal test per ogni query."""

    def __init__(self, vettori: dict[str, Sequence[float]], dimensione: int = 3) -> None:
        self._vettori = vettori
        self._dimensione = dimensione
        self.query: list[str] = []

    @property
    def nome_modello(self) -> str:
        return "vettori-test"

    @property
    def dimensione(self) -> int:
        return self._dimensione

    def codifica_passaggi(self, testi: Sequence[str]) -> Matrice:
        raise AssertionError("non usato")

    def codifica_query(self, testi: Sequence[str]) -> Matrice:
        self.query.extend(testi)
        righe = np.array([self._vettori[t] for t in testi], dtype=np.float32)
        return normalizza(righe, self._dimensione, len(testi))


def chunk(documento: str, posizione: int, testo: str, tipo: str = "", nome: str | None = None) -> Chunk:
    return Chunk(
        caseID="CASO", documentId=documento, documentName=nome or f"{documento}.pdf",
        documentType=tipo, chunk_id=f"{documento}#{posizione:04d}", posizione=posizione,
        pageIds=(f"{documento}_P1",), pagine=(1, 1), sezione="", percorso=documento, parte=None,
        testo=testo, testo_indicizzato=testo, layout=Layout.CLAUSOLE,
    )


def crea_indice(voci: list[tuple[Chunk, Sequence[float]]]) -> IndicePratica:
    vettori = normalizza(np.array([v for _, v in voci], dtype=np.float32), 3, len(voci))
    return IndicePratica(
        caseID="CASO", modello="vettori-test", dimensione=3,
        chunk=tuple(c for c, _ in voci), embeddings=vettori,
        token_per_chunk=tuple(tuple(tokenizza(c.testo_indicizzato)) for c, _ in voci),
    )


CATALOGO = crea_catalogo(
    [Famiglia("durata", ("durata",), ("contratto",)), Famiglia("contatti", ("referente",), ())]
)
SOLO_DENSO = ConfigModalita(k_denso=1, k_bm25=0, tau=0.5, canali=Canali.DENSO)


def gruppo(nome: str, *query: str) -> GruppoQuery:
    return GruppoQuery(nome=nome, query=list(query))


# ---------------------------------------------------------------- tau e top-k


def test_tau_scarta_anche_il_primo_del_top_k() -> None:
    indice = crea_indice([(chunk("A", 0, "alfa"), [1, 0, 0]), (chunk("A", 1, "beta"), [0, 1, 0])])
    emb = EmbedderVettori({"q": [0.3, 1, 0]})
    candidati = trova_candidati(indice, [gruppo("x", "q")], emb, CATALOGO, replace(SOLO_DENSO, tau=0.99))
    assert [(c.chunk_id, c.passa) for c in candidati] == [("A#0001", False)]


def test_tau_uguale_al_coseno_passa() -> None:
    indice = crea_indice([(chunk("A", 0, "alfa"), [1, 0, 0])])
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(indice, [gruppo("x", "q")], emb, CATALOGO, replace(SOLO_DENSO, tau=1.0))
    assert candidati[0].passa


def test_top_k_parita_per_posizione() -> None:
    indice = crea_indice([(chunk("A", i, f"t{i}"), [1, 0, 0]) for i in range(4)])
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(indice, [gruppo("x", "q")], emb, CATALOGO, replace(SOLO_DENSO, k_denso=2))
    assert [c.posizione for c in candidati] == [0, 1]


def test_top_k_per_documento() -> None:
    indice = crea_indice([(chunk("A", 0, "a"), [1, 0, 0]), (chunk("B", 0, "b"), [0.1, 1, 0])])
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(indice, [gruppo("x", "q")], emb, CATALOGO, replace(SOLO_DENSO, tau=-1))
    assert [c.documentId for c in candidati] == ["A", "B"]  # un candidato per documento


# ---------------------------------------------------------------- BM25 e canali


def _indice_bm25() -> IndicePratica:
    return crea_indice(
        [
            (chunk("A", 0, "preavviso di recesso"), [0, 1, 0]),
            (chunk("A", 1, "testo diverso"), [1, 0, 0]),
        ]
    )


def test_unione_dei_canali() -> None:
    cfg = ConfigModalita(k_denso=1, k_bm25=1, tau=-1.0)
    emb = EmbedderVettori({"preavviso": [1, 0, 0]})
    candidati = trova_candidati(_indice_bm25(), [gruppo("x", "preavviso")], emb, CATALOGO, cfg)
    assert [(c.posizione, c.canali) for c in candidati] == [(0, (Canale.BM25,)), (1, (Canale.DENSO,))]


@pytest.mark.parametrize(("canali", "attesi"), [(Canali.DENSO, [1]), (Canali.BM25, [0])])
def test_varianti_solo_denso_o_solo_bm25(canali: Canali, attesi: list[int]) -> None:
    cfg = ConfigModalita(k_denso=1, k_bm25=1, tau=-1.0, canali=canali)
    emb = EmbedderVettori({"preavviso": [1, 0, 0]})
    candidati = trova_candidati(_indice_bm25(), [gruppo("x", "preavviso")], emb, CATALOGO, cfg)
    assert [c.posizione for c in candidati] == attesi


def test_tau_vale_anche_per_bm25_salvo_configurazione() -> None:
    emb = EmbedderVettori({"preavviso": [1, 0, 0]})
    cfg = ConfigModalita(k_denso=0, k_bm25=1, tau=0.5)
    candidati = trova_candidati(_indice_bm25(), [gruppo("x", "preavviso")], emb, CATALOGO, cfg)
    assert [c.passa for c in candidati] == [False]  # A1
    esente = replace(cfg, tau_su_bm25=False)
    candidati = trova_candidati(_indice_bm25(), [gruppo("x", "preavviso")], emb, CATALOGO, esente)
    assert [c.passa for c in candidati] == [True]


def test_bm25_senza_termini_della_query_non_propone() -> None:
    emb = EmbedderVettori({"assente": [1, 0, 0]})
    cfg = ConfigModalita(k_denso=0, k_bm25=5, tau=-1.0)
    assert trova_candidati(_indice_bm25(), [gruppo("x", "assente")], emb, CATALOGO, cfg) == []


# ---------------------------------------------------------------- preferenza per tipo


def _indice_tipi() -> IndicePratica:
    return crea_indice(
        [
            (chunk("A", 0, "a0", tipo="All. C - Contratto.pdf"), [1, 0, 0]),
            (chunk("A", 1, "a1", tipo="All. C - Contratto.pdf"), [0.8, 0.6, 0]),
            (chunk("B", 0, "b0", tipo="Polizza"), [1, 0, 0]),
            (chunk("B", 1, "b1", tipo="Polizza"), [0.8, 0.6, 0]),
        ]
    )


def test_tipo_atteso_ha_k_e_tau_piu_favorevoli() -> None:
    cfg = ConfigModalita(k_denso=1, k_bm25=0, tau=0.85, delta_k_tipo_atteso=1, delta_tau_tipo_atteso=0.1)
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(_indice_tipi(), [gruppo("durata", "q")], emb, CATALOGO, cfg)
    assert [(c.chunk_id, c.tipo_atteso, c.passa) for c in candidati] == [
        ("A#0000", True, True), ("A#0001", True, True), ("B#0000", False, True)
    ]
    assert candidati[1].tau_applicata == pytest.approx(0.75)


def test_altri_documenti_mai_esclusi() -> None:
    cfg = ConfigModalita(k_denso=1, k_bm25=0, tau=-1.0)
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(_indice_tipi(), [gruppo("durata", "q")], emb, CATALOGO, cfg)
    assert {c.documentId for c in candidati} == {"A", "B"}


@pytest.mark.parametrize("nome", ["contatti", "domanda_libera"])
def test_nessuna_preferenza_senza_tipi_o_per_gruppo_sconosciuto(nome: str) -> None:
    cfg = ConfigModalita(k_denso=1, k_bm25=0, tau=-1.0)
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(_indice_tipi(), [gruppo(nome, "q")], emb, CATALOGO, cfg)
    assert not any(c.tipo_atteso for c in candidati)
    assert len(candidati) == 2


# ---------------------------------------------------------------- deduplica e ordine


def test_deduplica_gruppi_canali_e_coseno_massimo() -> None:
    indice = crea_indice([(chunk("A", 0, "preavviso"), [1, 0, 0]), (chunk("A", 1, "altro"), [0, 1, 0])])
    emb = EmbedderVettori({"preavviso": [0.6, 0.8, 0], "q2": [1, 0, 0]})
    cfg = ConfigModalita(k_denso=1, k_bm25=1, tau=0.5)
    richiesta = [gruppo("durata", "q2"), gruppo("contatti", "preavviso")]
    risultato = componi_risultato(indice, trova_candidati(indice, richiesta, emb, CATALOGO, cfg))
    primo = risultato[0]
    assert primo.chunk_id == "A#0000"
    assert primo.gruppi == ["durata", "contatti"]
    assert primo.trovato_da == [Canale.DENSO, Canale.BM25]
    assert primo.coseno == 1.0
    assert [r.chunk_id for r in risultato] == ["A#0000", "A#0001"]
    assert risultato[1].gruppi == ["contatti"]


def test_ordine_per_nome_documento_e_posizione() -> None:
    indice = crea_indice(
        [
            (chunk("D1", 1, "x", nome="zeta.pdf"), [1, 0, 0]),
            (chunk("D1", 0, "x", nome="zeta.pdf"), [1, 0, 0]),
            (chunk("D2", 0, "x", nome="alfa.pdf"), [1, 0, 0]),
        ]
    )
    emb = EmbedderVettori({"q": [1, 0, 0]})
    cfg = ConfigModalita(k_denso=5, k_bm25=0, tau=0.0)
    risultato = componi_risultato(indice, trova_candidati(indice, [gruppo("x", "q")], emb, CATALOGO, cfg))
    assert [r.chunk_id for r in risultato] == ["D2#0000", "D1#0000", "D1#0001"]


def test_candidati_scartati_non_nel_risultato() -> None:
    indice = crea_indice([(chunk("A", 0, "a"), [0, 1, 0])])
    emb = EmbedderVettori({"q": [1, 0, 0]})
    candidati = trova_candidati(indice, [gruppo("x", "q")], emb, CATALOGO, replace(SOLO_DENSO, tau=0.5))
    assert candidati and componi_risultato(indice, candidati) == []


# ---------------------------------------------------------------- richiesta


def test_modalita_non_valida_errore_esplicito() -> None:
    with pytest.raises(ErroreRichiestaRicerca) as errore:
        analizza_richiesta({"index_id": "C", "modalita": "libera", "gruppi": [{"nome": "g", "query": ["q"]}]})
    assert [d.campo for d in errore.value.dettagli] == ["modalita"]
    assert "libera" not in str(errore.value.dettagli)


@pytest.mark.parametrize(
    "gruppi",
    [[], [{"nome": "g", "query": []}], [{"nome": "g", "query": ["   "]}], [{"nome": "", "query": ["q"]}]],
)
def test_richiesta_non_valida(gruppi: list[Any]) -> None:
    with pytest.raises(ErroreRichiestaRicerca):
        analizza_richiesta({"index_id": "C", "modalita": "form", "gruppi": gruppi})


def test_query_di_sola_punteggiatura_rifiutata() -> None:
    with pytest.raises(ErroreRichiestaRicerca) as errore:
        analizza_richiesta({"index_id": "C", "modalita": "form", "gruppi": [{"nome": "g", "query": ["ok", "..."]}]})
    assert [(d.campo, d.codice) for d in errore.value.dettagli] == [("gruppi.0.query.1", "query_vuota")]


def test_query_di_soli_token_di_tipo_accettata() -> None:
    richiesta = analizza_richiesta(
        {"index_id": "C", "modalita": "domanda", "gruppi": [{"nome": "g", "query": ["__data__"]}]}
    )
    assert richiesta.modalita is Modalita.DOMANDA


# ---------------------------------------------------------------- operazione completa


@pytest.fixture
def archivio(tmp_path: Path) -> ArchivioLocale:
    return ArchivioLocale(ConfigArchivio(cartella=tmp_path, grazia_secondi=0))


@pytest.fixture
def indicizzata(archivio: ArchivioLocale) -> str:
    dati = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return indicizza_pratica(dati, EmbedderFinto(), archivio).index_id


def _richiesta(caso: str, modalita: str, gruppi: list[dict[str, Any]]) -> RichiestaRicerca:
    return analizza_richiesta({"index_id": caso, "modalita": modalita, "gruppi": gruppi})


def test_cerca_form_con_query_ufficiali(archivio: ArchivioLocale, indicizzata: str) -> None:
    catalogo = crea_catalogo([Famiglia("durata", ("durata del contratto",), ())])
    richiesta = _richiesta(indicizzata, "form", [{"nome": "durata", "query": ["durata del contratto"]}])
    risposta = cerca(richiesta, archivio, EmbedderFinto(), catalogo)
    assert risposta.query_ufficiali is True and risposta.avvisi == []
    assert risposta.modalita is Modalita.FORM


def test_cerca_form_con_query_diverse_non_blocca(archivio: ArchivioLocale, indicizzata: str) -> None:
    catalogo = crea_catalogo([Famiglia("durata", ("durata del contratto",), ())])
    richiesta = _richiesta(indicizzata, "form", [{"nome": "durata", "query": ["recesso"]}])
    risposta = cerca(richiesta, archivio, EmbedderFinto(), catalogo)
    assert risposta.query_ufficiali is False
    assert [a.codice for a in risposta.avvisi] == [CodiceAvviso.QUERY_NON_UFFICIALI, CodiceAvviso.QUERY_DIVERSE]


def test_cerca_domanda_mai_ufficiale_e_senza_avvisi(archivio: ArchivioLocale, indicizzata: str) -> None:
    catalogo = crea_catalogo([Famiglia("durata", ("durata del contratto",), ())])
    richiesta = _richiesta(indicizzata, "domanda", [{"nome": "durata", "query": ["durata del contratto"]}])
    risposta = cerca(richiesta, archivio, EmbedderFinto(), catalogo)
    assert risposta.query_ufficiali is False and risposta.avvisi == []


def test_cerca_deterministica(archivio: ArchivioLocale, indicizzata: str) -> None:
    catalogo = crea_catalogo([Famiglia("g", ("q",), ())])
    config = {m: replace(c, tau=-1.0) for m, c in CONFIG.items()}
    richiesta = _richiesta(indicizzata, "form", [{"nome": "g", "query": ["contratto durata", "recesso"]}])
    prima = cerca(richiesta, archivio, EmbedderFinto(), catalogo, config)
    seconda = cerca(richiesta, archivio, EmbedderFinto(), catalogo, config)
    assert prima == seconda and prima.chunk
    assert len({c.chunk_id for c in prima.chunk}) == len(prima.chunk)


def test_cerca_registra_la_ricerca(archivio: ArchivioLocale, indicizzata: str) -> None:
    registrate: list[str] = []
    originale = archivio.registra_ricerca

    def registra(caso: str) -> None:
        registrate.append(caso)
        originale(caso)

    archivio.registra_ricerca = registra  # type: ignore[method-assign]
    richiesta = _richiesta(indicizzata, "domanda", [{"nome": "g", "query": ["contratto"]}])
    cerca(richiesta, archivio, EmbedderFinto(), crea_catalogo([]))
    assert registrate == [indicizzata]


def test_cerca_pratica_inesistente(archivio: ArchivioLocale) -> None:
    richiesta = _richiesta("NON_ESISTE", "form", [{"nome": "g", "query": ["q"]}])
    with pytest.raises(IndiceNonDisponibile):
        cerca(richiesta, archivio, EmbedderFinto(), crea_catalogo([]))


def test_cerca_modello_diverso(archivio: ArchivioLocale, indicizzata: str) -> None:
    richiesta = _richiesta(indicizzata, "form", [{"nome": "g", "query": ["q"]}])
    with pytest.raises(ModelloIncompatibile):
        cerca(richiesta, archivio, EmbedderFinto(nome="altro"), crea_catalogo([]))


def test_cerca_modello_diverso_non_sposta_la_scadenza(archivio: ArchivioLocale, indicizzata: str) -> None:
    registrate: list[str] = []
    archivio.registra_ricerca = registrate.append  # type: ignore[method-assign]
    richiesta = _richiesta(indicizzata, "form", [{"nome": "g", "query": ["q"]}])
    with pytest.raises(ModelloIncompatibile):
        cerca(richiesta, archivio, EmbedderFinto(nome="altro"), crea_catalogo([]))
    assert registrate == []


def test_una_sola_codifica_per_tutte_le_query(archivio: ArchivioLocale, indicizzata: str) -> None:
    embedder = EmbedderFinto()
    richiesta = _richiesta(
        indicizzata, "form",
        [{"nome": "a", "query": ["contratto", "durata"]}, {"nome": "b", "query": ["recesso"]}],
    )
    cerca(richiesta, archivio, embedder, crea_catalogo([]))
    assert embedder.chiamate == [("query", 3)]


# ---------------------------------------------------------------- revisione di fine fase


def test_bm25_esente_da_tau_anche_se_trovato_dal_denso() -> None:
    """Variante A1: con tau_su_bm25 falso, più k_denso non toglie un chunk trovato da BM25."""
    indice = crea_indice([(chunk("A", 0, "preavviso"), [0.1, 1, 0])])
    emb = EmbedderVettori({"preavviso": [1, 0, 0]})
    for k_denso in (0, 1):
        cfg = ConfigModalita(k_denso=k_denso, k_bm25=1, tau=0.5, tau_su_bm25=False)
        candidati = trova_candidati(indice, [gruppo("x", "preavviso")], emb, CATALOGO, cfg)
        assert [c.passa for c in candidati] == [True]


@pytest.mark.parametrize(
    "modifiche", [{"k_denso": -1}, {"k_bm25": -1}, {"delta_k_tipo_atteso": -1}, {"delta_tau_tipo_atteso": -0.01}]
)
def test_config_modalita_rifiuta_valori_negativi(modifiche: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        ConfigModalita(**{"k_denso": 1, "k_bm25": 1, "tau": 0.5, **modifiche})


def test_verifica_query_ufficiali_da_configurazione(archivio: ArchivioLocale, indicizzata: str) -> None:
    catalogo = crea_catalogo([Famiglia("durata", ("durata del contratto",), ())])
    config = {m: replace(c, verifica_query_ufficiali=False) for m, c in CONFIG.items()}
    richiesta = _richiesta(indicizzata, "form", [{"nome": "durata", "query": ["recesso"]}])
    risposta = cerca(richiesta, archivio, EmbedderFinto(), catalogo, config)
    assert risposta.query_ufficiali is False and risposta.avvisi == []
    assert CONFIG[Modalita.FORM].verifica_query_ufficiali and not CONFIG[Modalita.DOMANDA].verifica_query_ufficiali
