"""Test del gold set sintetico, delle metriche e della valutazione (embedder finto)."""

from pathlib import Path

import pytest

from core.config import ConfigModalita
from core.famiglie import carica_famiglie, e_tipo_atteso
from core.indice import IndicePratica
from core.input import analizza_pratica, valida_pratica
from eval.esegui import EmbedderConMemoria, carica_indici, valuta_domande, valuta_form
from eval.gold import ASSENTE, CasoDomanda, RigaGold, leggi_domande, leggi_gold, scrivi_csv
from core.ricerca import Candidato
from core.schemi import Canale
from eval.metriche import EsitoCampo, chunk_con_estratto, normalizza_testo, riepiloga, valuta_pratica
from eval.sintetico.blocchi import Documento, Paragrafo, Tabella, Titolo, Valore
from eval.sintetico.genera import CARTELLA, genera, genera_pratica
from eval.sintetico.impagina import ConfigImpaginazione, impagina
from eval.sintetico.scenari import CAMPI, SCENARI
from tests.embedder_finto import EmbedderFinto


# ---------------------------------------------------------------- gold


def test_csv_gold_andata_e_ritorno(tmp_path: Path) -> None:
    righe = [RigaGold("S", "f", "c", "v", "a.pdf", "2", "estratto, con virgola"),
             RigaGold("S", "f", "d", ASSENTE, "", "", ASSENTE)]
    scrivi_csv(tmp_path / "g.csv", righe)
    assert leggi_gold(tmp_path / "g.csv") == righe
    assert [r.assente for r in righe] == [False, True]


def test_csv_intestazione_sbagliata(tmp_path: Path) -> None:
    scrivi_csv(tmp_path / "d.csv", [CasoDomanda("S", "f", "c", "domanda?", "query")])
    assert leggi_domande(tmp_path / "d.csv")[0].query == "query"
    with pytest.raises(ValueError):
        leggi_gold(tmp_path / "d.csv")


def test_scrivi_csv_vuoto(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        scrivi_csv(tmp_path / "x.csv", [])


# ---------------------------------------------------------------- metriche


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [("Il contrat-  to decorre", "il contratto decorre"), ("fine [pag. 3] riga\nnuova", "fine riga nuova"),
     ("A  B\tC", "a b c")],
)
def test_normalizza_testo(testo: str, atteso: str) -> None:
    assert normalizza_testo(testo) == atteso


# ---------------------------------------------------------------- impaginazione


def test_impagina_pagine_intestazione_e_gold() -> None:
    valore = Valore("f", "c", "60 giorni", "preavviso di 60 giorni")
    blocchi = (Titolo("DURATA", "1."), *(Paragrafo("parola " * 60) for _ in range(30)),
               Paragrafo("Recesso con preavviso di 60 giorni.", (valore,)))
    dati, gold = impagina(Documento("D1", "All. A - Prova.pdf", blocchi, "Intestazione"), "S")
    assert dati["pageCount"] == len(dati["pages"]) > 2
    assert all(p["lines"][0]["text"] == "Intestazione" for p in dati["pages"])
    assert gold[0].pagina == str(dati["pageCount"]) and gold[0].file == "All. A - Prova.pdf"
    righe = [riga for pagina in dati["pages"] for riga in pagina["lines"]]
    assert all(0 <= r["top"] <= 1 and r["left"] + r["width"] <= 1 for r in righe)


def test_impagina_estratto_assente_errore() -> None:
    blocco = Paragrafo("testo", (Valore("f", "c", "x", "non presente"),))
    with pytest.raises(ValueError):
        impagina(Documento("D1", "a.pdf", (blocco,)), "S")


def test_tabella_celle_alla_stessa_altezza_e_celle_vuote_saltate() -> None:
    dati, _ = impagina(Documento("D1", "a.pdf", (Tabella((("a", "b"), ("", "c"))),)), "S")
    righe = dati["pages"][0]["lines"]
    assert [r["text"] for r in righe] == ["a", "b", "c"]
    assert righe[0]["top"] == righe[1]["top"] != righe[2]["top"]


def test_sillabazione_solo_con_rumore() -> None:
    testo = " ".join(["amministrazione"] * 80)
    cfg = ConfigImpaginazione()
    pulito, _ = impagina(Documento("D", "a.pdf", (Paragrafo(testo),)), "S", cfg)
    sporco, _ = impagina(Documento("D", "a.pdf", (Paragrafo(testo, rumore=True),)), "S", cfg)
    assert not any(r["text"].endswith("-") for r in pulito["pages"][0]["lines"])
    assert any(r["text"].endswith("-") for r in sporco["pages"][0]["lines"])


# ---------------------------------------------------------------- generatore


@pytest.fixture(scope="module")
def pratiche() -> list[tuple[dict, list[RigaGold]]]:
    return [genera_pratica(s) for s in SCENARI]


def test_generatore_deterministico(pratiche: list[tuple[dict, list[RigaGold]]]) -> None:
    assert [genera_pratica(s) for s in SCENARI] == pratiche


def test_file_generati_aggiornati(tmp_path: Path) -> None:
    """I file in tests/fixtures/sintetico coincidono con quelli che il generatore produce ora."""
    for nuovo in genera(tmp_path):
        assert nuovo.read_bytes() == (CARTELLA / nuovo.name).read_bytes(), nuovo.name


def test_pratiche_valide_senza_avvisi(pratiche: list[tuple[dict, list[RigaGold]]]) -> None:
    for dati, _ in pratiche:
        _, avvisi = valida_pratica(analizza_pratica(dati))
        assert avvisi == []


def test_gold_copre_tutti_i_campi_una_volta_almeno(pratiche: list[tuple[dict, list[RigaGold]]]) -> None:
    attesi = {(f, c) for f, campi in CAMPI.items() for c in campi}
    for _, gold in pratiche:
        assert {(r.famiglia, r.campo) for r in gold} == attesi
        assenti = {(r.famiglia, r.campo) for r in gold if r.assente}
        assert not assenti & {(r.famiglia, r.campo) for r in gold if not r.assente}


def test_terza_pratica_senza_governance(pratiche: list[tuple[dict, list[RigaGold]]]) -> None:
    _, gold = pratiche[2]
    assert all(r.assente for r in gold if r.famiglia == "contacts")


def test_tipi_attesi_trovano_i_documenti(pratiche: list[tuple[dict, list[RigaGold]]]) -> None:
    catalogo = carica_famiglie()
    for dati, gold in pratiche:
        tipi_documenti = [d["documentType"] for d in dati["documents"]]
        for famiglia in catalogo.famiglie:
            presenti = any(r.famiglia == famiglia.nome and not r.assente for r in gold)
            trovati = [t for t in tipi_documenti if e_tipo_atteso(t, famiglia.tipi_attesi)]
            assert bool(trovati) == presenti or famiglia.nome != "contacts", famiglia.nome
            if famiglia.nome != "contacts":
                assert trovati, famiglia.nome


@pytest.fixture(scope="module")
def embedder() -> EmbedderConMemoria:
    return EmbedderConMemoria(EmbedderFinto(dimensione=64))


@pytest.fixture(scope="module")
def indici(embedder: EmbedderConMemoria) -> list[IndicePratica]:
    return carica_indici(sorted(CARTELLA.glob("SINT-*.json")), embedder)


def test_estratti_interi_in_un_chunk(indici: list[IndicePratica]) -> None:
    """Ogni estratto del gold sta in un solo chunk del suo documento (B27)."""
    gold = leggi_gold(CARTELLA / "gold.csv")
    for indice in indici:
        for riga in gold:
            if riga.set_id == indice.caseID and not riga.assente:
                assert len(chunk_con_estratto(indice, riga)) == 1, (riga.famiglia, riga.campo)


# ---------------------------------------------------------------- valutazione


def test_valutazione_con_embedder_finto(
    indici: list[IndicePratica], embedder: EmbedderConMemoria
) -> None:
    gold = leggi_gold(CARTELLA / "gold.csv")
    catalogo = carica_famiglie()
    tutto = ConfigModalita(k_denso=500, k_bm25=0, tau=-1.0)  # ogni chunk passa: recall 1
    form = valuta_form(indici, gold, embedder, catalogo, tutto).riepilogo
    presenti = {(r.set_id, r.famiglia, r.campo) for r in gold if not r.assente}
    assert form.recall == 1.0 and form.campi == len(presenti)
    niente = ConfigModalita(k_denso=3, k_bm25=3, tau=2.0)  # nessun coseno supera 2
    assert valuta_form(indici, gold, embedder, catalogo, niente).riepilogo.trovati == 0
    casi = leggi_domande(CARTELLA / "domande.csv")
    domanda = valuta_domande(indici, gold, casi, embedder, catalogo, tutto).riepilogo
    assert domanda.recall == 1.0 and domanda.chunk_restituiti > 0


def test_embedder_con_memoria_codifica_una_volta() -> None:
    interno = EmbedderFinto()
    embedder = EmbedderConMemoria(interno)
    primo = embedder.codifica_query(["a b", "c"])
    secondo = embedder.codifica_query(["c", "a b"])
    assert (primo[0] == secondo[1]).all() and interno.chiamate == [("query", 2)]


def test_cache_indici_su_archivio(tmp_path: Path) -> None:
    from core.config import ConfigArchivio
    from core.storage import ArchivioLocale

    archivio = ArchivioLocale(ConfigArchivio(cartella=tmp_path, ttl_minuti=10**6))
    percorso = CARTELLA / "SINT-003.json"
    interno = EmbedderFinto()
    carica_indici([percorso], interno, archivio)
    carica_indici([percorso], interno, archivio)
    assert sum(1 for tipo, _ in interno.chiamate if tipo == "passaggi") == 1  # la seconda dall'archivio


# ---------------------------------------------------------------- metriche su un indice minimo


def _indice_minimo() -> IndicePratica:
    from tests.test_ricerca import chunk, crea_indice

    return crea_indice(
        [
            (chunk("A", 0, "il preavviso è di 60 giorni", nome="a.pdf"), [1, 0, 0]),
            (chunk("A", 1, "durata di 36 mesi", nome="a.pdf"), [0, 1, 0]),
            (chunk("B", 0, "il preavviso è di 60 giorni", nome="b.pdf"), [0, 0, 1]),
        ]
    )


def _candidato(gruppo: str, posizione: int, coseno: float, passa: bool) -> Candidato:
    return Candidato(gruppo, 0, "A", posizione, f"A#{posizione:04d}", coseno, (Canale.DENSO,), False, 0.5, passa)


GOLD_MINIMO = [
    RigaGold("CASO", "durata", "preavviso", "60 giorni", "a.pdf", "1", "preavviso è di 60 giorni"),
    RigaGold("CASO", "durata", "durata", "36 mesi", "a.pdf", "1", "durata di 36 mesi"),
    RigaGold("CASO", "durata", "durata", "36 mesi", "a.pdf", "2", "testo che non c'è"),
    RigaGold("CASO", "durata", "rinnovo", ASSENTE, "", "", ASSENTE),
    RigaGold("ALTRO", "durata", "preavviso", "60 giorni", "a.pdf", "1", "preavviso è di 60 giorni"),
]


def test_valuta_pratica_campo_trovato_se_un_valore_trovato() -> None:
    candidati = [_candidato("durata", 1, 0.9, True)]
    esiti, _, _, restituiti = valuta_pratica(_indice_minimo(), GOLD_MINIMO, candidati)
    per_campo = {e.campo: e.trovato for e in esiti}
    assert per_campo == {"preavviso": False, "durata": True}  # ASSENTE e altra pratica esclusi
    assert restituiti == {1}


def test_valuta_pratica_altra_famiglia_non_conta_e_coseno_anche_se_scartato() -> None:
    candidati = [_candidato("altra", 0, 0.95, True), _candidato("durata", 0, 0.7, False)]
    esiti, giusti, sbagliati, _ = valuta_pratica(_indice_minimo(), GOLD_MINIMO, candidati)
    preavviso = next(e for e in esiti if e.campo == "preavviso")
    assert preavviso.trovato is False and preavviso.coseno_giusto == 0.7
    assert giusti == [0.7] and sbagliati == [0.95]


def test_estratto_in_documento_sbagliato_non_conta() -> None:
    riga = RigaGold("CASO", "durata", "preavviso", "60", "a.pdf", "1", "preavviso è di 60 giorni")
    assert chunk_con_estratto(_indice_minimo(), riga) == {0}  # il chunk di b.pdf non conta


def test_estratto_assente_dall_indice_viene_contato() -> None:
    gold = [RigaGold("CASO", "durata", "fantasma", "v", "a.pdf", "1", "questo testo non esiste")]
    esiti, _, _, _ = valuta_pratica(_indice_minimo(), gold, [])
    assert [e.estratto_nell_indice for e in esiti] == [False]
    assert riepiloga(esiti, [], [], [1], [1]).campi_senza_estratto_nell_indice == 1


def test_riepiloga() -> None:
    esiti = [EsitoCampo("S", "f", "a", True, 0.9), EsitoCampo("S", "f", "b", False, None),
             EsitoCampo("S", "g", "c", True, 0.8)]
    r = riepiloga(esiti, [0.9], [0.5, 0.4], [10, 20], [100, 300])
    assert (r.campi, r.trovati, r.recall_per_famiglia) == (3, 2, {"f": 0.5, "g": 1.0})
    assert r.chunk_restituiti == 15 and r.token_restituiti == 200
    assert r.coseni_sbagliati == (0.4, 0.5) and r.recall == pytest.approx(2 / 3)
