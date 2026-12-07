"""Test della costruzione dell'indice, dell'archivio locale e della scadenza."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from core import storage
from core.config import ConfigArchivio, ConfigIndice
from core.indice import (
    IndiceNonDisponibile,
    IndicePratica,
    ModelloIncompatibile,
    bm25_per_documento,
    costruisci_indice,
    indicizza_pratica,
    posizioni_per_documento,
    verifica_compatibilita,
    vettori_di,
)
from core.input import ErroreInputPratica, analizza_pratica, valida_pratica
from core.schemi import CodiceAvviso
from core.storage import ArchivioLocale
from core.tokenizzazione import tokenizza_query
from tests.embedder_finto import EmbedderFinto

FIXTURE = Path(__file__).parent / "fixtures" / "pratica_minima.json"
CFG = ConfigIndice()
INIZIO = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)


class Orologio:
    """Orologio manovrabile dai test."""

    def __init__(self) -> None:
        self.ora = INIZIO

    def __call__(self) -> datetime:
        return self.ora

    def avanza(self, minuti: float) -> None:
        self.ora += timedelta(minutes=minuti)


@pytest.fixture
def dati() -> dict[str, Any]:
    """Pratica sintetica."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def orologio() -> Orologio:
    return Orologio()


def config_archivio(cartella: Path, **modifiche: Any) -> ConfigArchivio:
    """Configurazione dell'archivio di prova, senza grazia salvo diversa indicazione."""
    return ConfigArchivio(**{"cartella": cartella, "grazia_secondi": 0, **modifiche})


@pytest.fixture
def archivio(tmp_path: Path, orologio: Orologio) -> ArchivioLocale:
    return ArchivioLocale(config_archivio(tmp_path / "indici"), orologio)


def indice_di(dati: dict[str, Any], embedder: EmbedderFinto | None = None) -> IndicePratica:
    """Indice costruito dalla pratica sintetica."""
    pratica, _ = valida_pratica(analizza_pratica(dati))
    return costruisci_indice(pratica, embedder or EmbedderFinto(), CFG).indice


# ---------------------------------------------------------------- costruzione


def test_costruzione_allinea_chunk_token_e_vettori(dati: dict[str, Any]) -> None:
    indice = indice_di(dati)
    assert indice.caseID == "CASO_SINTETICO_001"
    assert len(indice.chunk) == len(indice.token_per_chunk) == indice.embeddings.shape[0]
    assert indice.embeddings.shape[1] == 32
    assert np.allclose(np.linalg.norm(indice.embeddings, axis=1), 1.0)
    assert indice.modello == "finto-32"


def test_vettori_dal_testo_indicizzato_con_percorso(dati: dict[str, Any]) -> None:
    embedder = EmbedderFinto()
    indice = indice_di(dati, embedder)
    atteso = embedder.codifica_passaggi([c.testo_indicizzato for c in indice.chunk])
    assert np.allclose(indice.embeddings, atteso)
    assert all(c.testo_indicizzato.startswith(c.percorso) for c in indice.chunk)


def test_una_sola_chiamata_al_modello(dati: dict[str, Any]) -> None:
    embedder = EmbedderFinto()
    indice_di(dati, embedder)
    assert embedder.chiamate == [("passaggi", 2)]


def test_bm25_un_indice_per_documento(dati: dict[str, Any]) -> None:
    indice = indice_di(dati)
    per_documento = bm25_per_documento(indice)
    assert set(per_documento) == {"DOC1", "DOC2"}
    assert per_documento["DOC2"].top_k(tokenizza_query("contraente"), 3)[0][0] == 0
    assert per_documento["DOC1"].top_k(tokenizza_query("contraente"), 3) == []


def test_posizioni_e_vettori_per_documento(dati: dict[str, Any]) -> None:
    indice = indice_di(dati)
    posizioni = posizioni_per_documento(indice)
    assert posizioni == {"DOC1": [0], "DOC2": [1]}
    assert np.array_equal(vettori_di(indice, posizioni["DOC2"]), indice.embeddings[[1]])


def test_documento_senza_testo_non_rompe_l_indice(dati: dict[str, Any]) -> None:
    pagina = dati["documents"][1]["pages"][0]
    pagina["pageText"] = ""
    pagina["lines"] = []
    pratica, _ = valida_pratica(analizza_pratica(dati))
    risultato = costruisci_indice(pratica, EmbedderFinto(), CFG)
    assert len(risultato.indice.chunk) == 1
    assert "DOC2" not in bm25_per_documento(risultato.indice)


def test_pratica_senza_chunk(dati: dict[str, Any]) -> None:
    for documento in dati["documents"]:
        documento["pages"] = []
        documento["pageCount"] = 0
    pratica, _ = valida_pratica(analizza_pratica(dati))
    indice = costruisci_indice(pratica, EmbedderFinto(), CFG).indice
    assert indice.chunk == ()
    assert indice.embeddings.shape == (0, 32)


def test_compatibilita_del_modello(dati: dict[str, Any]) -> None:
    indice = indice_di(dati)
    verifica_compatibilita(indice, EmbedderFinto())
    with pytest.raises(ModelloIncompatibile):
        verifica_compatibilita(indice, EmbedderFinto(nome="altro"))
    with pytest.raises(ModelloIncompatibile):
        verifica_compatibilita(indice, EmbedderFinto(dimensione=16, nome="finto-32"))


def test_determinismo(dati: dict[str, Any]) -> None:
    primo, secondo = indice_di(dati), indice_di(dati)
    assert primo == secondo
    assert np.array_equal(primo.embeddings, secondo.embeddings)


# ---------------------------------------------------------------- indicizzazione completa


def test_indicizza_pratica(dati: dict[str, Any], archivio: ArchivioLocale) -> None:
    dati["documents"][0]["pageCount"] = 3
    risposta = indicizza_pratica(dati, EmbedderFinto(), archivio, CFG)
    assert risposta.index_id == "CASO_SINTETICO_001"
    assert risposta.documenti == 2
    assert risposta.chunk == 2
    assert risposta.modello_embedding == "finto-32"
    assert [a.codice.value for a in risposta.avvisi] == ["page_count_incoerente", "pagine_mancanti"]
    assert archivio.esiste("CASO_SINTETICO_001")


def test_indicizza_pratica_input_non_valido(archivio: ArchivioLocale) -> None:
    with pytest.raises(ErroreInputPratica):
        indicizza_pratica({"documents": []}, EmbedderFinto(), archivio, CFG)


def test_risposta_senza_testo(dati: dict[str, Any], archivio: ArchivioLocale) -> None:
    dati["documents"][0]["pages"][0]["pageText"] = "TESTORISERVATOFINTO"
    risposta = indicizza_pratica(dati, EmbedderFinto(), archivio, CFG)
    assert "TESTORISERVATOFINTO" not in risposta.model_dump_json()


# ---------------------------------------------------------------- archivio locale


def test_salvataggio_e_caricamento_identici(dati: dict[str, Any], archivio: ArchivioLocale) -> None:
    indice = indice_di(dati)
    archivio.salva(indice)
    caricato = archivio.carica(indice.caseID)
    assert caricato.chunk == indice.chunk
    assert caricato.token_per_chunk == indice.token_per_chunk
    assert np.array_equal(caricato.embeddings, indice.embeddings)
    assert caricato.creato_il == INIZIO
    assert caricato.ultima_ricerca is None
    assert bm25_per_documento(caricato)["DOC2"].top_k(tokenizza_query("contraente"), 1) == (
        bm25_per_documento(indice)["DOC2"].top_k(tokenizza_query("contraente"), 1)
    )


def test_nessun_pickle_e_case_id_fuori_dal_percorso(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale
) -> None:
    dati["caseID"] = "../../fuori/CASO"
    indice = indice_di(dati)
    archivio.salva(indice)
    file = [p for p in (tmp_path / "indici").rglob("*") if p.is_file()]
    assert all("fuori" not in str(p.relative_to(tmp_path)) for p in file)
    assert not (tmp_path / "fuori").exists()
    assert archivio.carica("../../fuori/CASO").caseID == "../../fuori/CASO"
    assert {p.suffix for p in file} <= {".json", ".jsonl", ".npy"}


def test_risalvataggio_sostituisce_e_toglie_le_vecchie_versioni(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale
) -> None:
    archivio.salva(indice_di(dati))
    dati["documents"].pop()
    archivio.salva(indice_di(dati))
    assert len(archivio.carica("CASO_SINTETICO_001").chunk) == 1
    versioni = list((tmp_path / "indici").glob("*/versioni/*"))
    assert len(versioni) == 1


def test_pratica_inesistente(archivio: ArchivioLocale) -> None:
    assert not archivio.esiste("NESSUNA")
    with pytest.raises(IndiceNonDisponibile):
        archivio.carica("NESSUNA")
    with pytest.raises(IndiceNonDisponibile):
        archivio.registra_ricerca("NESSUNA")
    archivio.elimina("NESSUNA")


def test_elimina(dati: dict[str, Any], archivio: ArchivioLocale) -> None:
    archivio.salva(indice_di(dati))
    archivio.elimina("CASO_SINTETICO_001")
    assert not archivio.esiste("CASO_SINTETICO_001")


def test_indice_danneggiato(dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale) -> None:
    archivio.salva(indice_di(dati))
    (next((tmp_path / "indici").glob("*/versioni/*")) / "tokens.jsonl").write_text("{rotto", encoding="utf-8")
    with pytest.raises(IndiceNonDisponibile) as info:
        archivio.carica("CASO_SINTETICO_001")
    assert "danneggiato" in str(info.value)


def test_indice_con_righe_incoerenti(dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale) -> None:
    archivio.salva(indice_di(dati))
    cartella = next((tmp_path / "indici").glob("*/versioni/*"))
    np.save(cartella / "embeddings.npy", np.zeros((5, 32), dtype=np.float32))
    with pytest.raises(IndiceNonDisponibile):
        archivio.carica("CASO_SINTETICO_001")


def test_formato_diverso_non_compatibile(dati: dict[str, Any], tmp_path: Path, orologio: Orologio) -> None:
    ArchivioLocale(config_archivio(tmp_path), orologio).salva(indice_di(dati))
    with pytest.raises(IndiceNonDisponibile):
        versione_diversa = ConfigArchivio().versione_formato + 1
        ArchivioLocale(config_archivio(tmp_path, versione_formato=versione_diversa), orologio).carica(
            "CASO_SINTETICO_001"
        )


def test_indice_con_caseid_vecchio_dice_non_compatibile(
    dati: dict[str, Any], tmp_path: Path, orologio: Orologio
) -> None:
    """Un indice salvato col formato precedente (campo caseId) è segnalato come non compatibile, non come danneggiato."""
    archivio_vecchio = ArchivioLocale(config_archivio(tmp_path, versione_formato=1), orologio)
    archivio_vecchio.salva(indice_di(dati))
    base = tmp_path / hashlib.sha256("CASO_SINTETICO_001".encode()).hexdigest()
    meta_file = next((base / "versioni").glob("*/meta.json"))
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    meta["caseId"] = meta.pop("caseID")
    meta_file.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(IndiceNonDisponibile, match="non compatibile"):
        ArchivioLocale(config_archivio(tmp_path), orologio).carica("CASO_SINTETICO_001")


def test_indice_formato_2_con_documentid_dice_non_compatibile(
    dati: dict[str, Any], tmp_path: Path, orologio: Orologio
) -> None:
    """Un indice di formato 2 (chunk con documentId) è segnalato come non compatibile, non come danneggiato."""
    ArchivioLocale(config_archivio(tmp_path, versione_formato=2), orologio).salva(indice_di(dati))
    with pytest.raises(IndiceNonDisponibile, match="non compatibile"):
        ArchivioLocale(config_archivio(tmp_path), orologio).carica("CASO_SINTETICO_001")


# ---------------------------------------------------------------- scadenza (decisione A11)


def test_scade_trenta_minuti_dopo_la_creazione(
    dati: dict[str, Any], archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(29.9)
    assert archivio.esiste("CASO_SINTETICO_001")
    orologio.avanza(0.1)
    assert not archivio.esiste("CASO_SINTETICO_001")


def test_ogni_ricerca_sposta_la_scadenza(
    dati: dict[str, Any], archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    for _ in range(3):
        orologio.avanza(25)
        archivio.registra_ricerca("CASO_SINTETICO_001")
    assert archivio.carica("CASO_SINTETICO_001").ultima_ricerca == orologio.ora
    orologio.avanza(29)
    assert archivio.esiste("CASO_SINTETICO_001")
    orologio.avanza(1)
    assert not archivio.esiste("CASO_SINTETICO_001")


def test_indice_scaduto_cancellato_al_primo_accesso(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(31)
    with pytest.raises(IndiceNonDisponibile) as info:
        archivio.carica("CASO_SINTETICO_001")
    assert "scaduto" in str(info.value)
    assert not list((tmp_path / "indici").rglob("*.npy"))
    assert not list((tmp_path / "indici").rglob("manifest.json"))
    assert archivio.elimina_scaduti() == 1
    assert list((tmp_path / "indici").iterdir()) == []


def test_reindicizzare_azzera_la_scadenza(
    dati: dict[str, Any], archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(20)
    archivio.registra_ricerca("CASO_SINTETICO_001")
    orologio.avanza(5)
    archivio.salva(indice_di(dati))
    caricato = archivio.carica("CASO_SINTETICO_001")
    assert caricato.ultima_ricerca is None
    assert caricato.creato_il == orologio.ora


def test_elimina_scaduti(dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, orologio: Orologio) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(20)
    dati["caseID"] = "SECONDO"
    archivio.salva(indice_di(dati))
    orologio.avanza(15)
    assert archivio.elimina_scaduti() == 1
    assert not archivio.esiste("CASO_SINTETICO_001")
    assert archivio.esiste("SECONDO")
    (tmp_path / "indici" / "illeggibile").mkdir()
    assert archivio.elimina_scaduti() == 2  # la cartella illeggibile e quella svuotata dalla scadenza
    assert archivio.elimina_scaduti() == 0
    assert archivio.esiste("SECONDO")


def test_elimina_scaduti_senza_cartella(tmp_path: Path) -> None:
    assert ArchivioLocale(config_archivio(tmp_path / "manca")).elimina_scaduti() == 0


def test_configurazione_archivio() -> None:
    assert CFG.archivio.ttl_minuti == 30
    assert CFG.archivio.cartella == Path("data/indici")


# ---------------------------------------------------------------- operazioni sovrapposte


def test_due_salvataggi_sovrapposti_lasciano_un_indice_valido(
    dati: dict[str, Any], archivio: ArchivioLocale, monkeypatch: pytest.MonkeyPatch
) -> None:
    primo = indice_di(dati)
    dati["documents"].pop()
    secondo = indice_di(dati)
    originale = ArchivioLocale._attiva
    eseguito = []
    esiti_secondo: list[bool] = []

    def attiva_con_sovrapposizione(self: ArchivioLocale, base: Path, versione: str) -> None:
        if not eseguito:
            eseguito.append(True)
            # il secondo salvataggio finisce prima che il primo attivi
            esiti_secondo.append(self.salva(secondo))
        originale(self, base, versione)

    monkeypatch.setattr(ArchivioLocale, "_attiva", attiva_con_sovrapposizione)
    assert archivio.salva(primo) is False  # superato dal secondo: non attiva la sua versione
    assert esiti_secondo == [True]  # il secondo è diventato attivo
    caricato = archivio.carica("CASO_SINTETICO_001")
    assert len(caricato.chunk) == 1  # vince il salvataggio iniziato per ultimo
    assert archivio.esiste("CASO_SINTETICO_001")
    cartelle = list((archivio._cartella("CASO_SINTETICO_001") / "versioni").iterdir())
    assert len(cartelle) == 1  # la cartella del salvataggio superato è stata tolta


class _ArchivioSuperato:
    """Archivio finto il cui salvataggio viene sempre superato."""

    def salva(self, indice: IndicePratica) -> bool:
        return False


def test_indicizzazione_superata_segnala_indice_sostituito(dati: dict[str, Any]) -> None:
    risposta = indicizza_pratica(dati, EmbedderFinto(), _ArchivioSuperato())
    assert CodiceAvviso.INDICE_SOSTITUITO in [avviso.codice for avviso in risposta.avvisi]


def test_versione_attivata_ma_sparita_ripiega_sulla_piu_recente(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    base = archivio._cartella("CASO_SINTETICO_001")
    archivio._attiva(base, "0" * 32)  # versione più vecchia: non attivata
    assert archivio.esiste("CASO_SINTETICO_001")
    archivio._attiva(base, "9" * 32)  # versione più recente ma assente: si ripiega
    assert archivio.esiste("CASO_SINTETICO_001")


def test_lettura_durante_reindicizzazione_vede_una_sola_versione(
    dati: dict[str, Any], archivio: ArchivioLocale, monkeypatch: pytest.MonkeyPatch
) -> None:
    archivio.salva(indice_di(dati, EmbedderFinto(nome="modello-A")))
    nuovo = indice_di(dati, EmbedderFinto(nome="modello-B"))
    originale = ArchivioLocale._leggi_indice
    eseguito = []

    def leggi_con_salvataggio(self: ArchivioLocale, base: Path, versione: str, meta: Any) -> Any:
        if not eseguito:
            eseguito.append(True)
            self.salva(nuovo)  # la versione letta dal manifest viene tolta
        return originale(self, base, versione, meta)

    monkeypatch.setattr(ArchivioLocale, "_leggi_indice", leggi_con_salvataggio)
    caricato = archivio.carica("CASO_SINTETICO_001")
    assert caricato.modello == "modello-B"


def test_scadenza_non_cancella_un_indice_appena_riscritto(
    dati: dict[str, Any], archivio: ArchivioLocale, orologio: Orologio, monkeypatch: pytest.MonkeyPatch
) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(31)
    originale = storage._elimina_se_ancora_attiva
    eseguito = []

    def elimina_con_salvataggio(base: Path, versione: str) -> bool:
        if not eseguito:
            eseguito.append(True)
            archivio.salva(indice_di(dati))  # POST /index arriva mentre si cancella
        return originale(base, versione)

    monkeypatch.setattr(storage, "_elimina_se_ancora_attiva", elimina_con_salvataggio)
    assert archivio.elimina_scaduti() == 0
    assert archivio.esiste("CASO_SINTETICO_001")


def test_salvataggio_in_corso_protetto_dalla_grazia(
    dati: dict[str, Any], tmp_path: Path, orologio: Orologio
) -> None:
    con_grazia = ArchivioLocale(config_archivio(tmp_path, grazia_secondi=300), orologio)
    indice = indice_di(dati)
    base = con_grazia._cartella(indice.caseID)
    storage._scrivi_versione(base, indice, con_grazia._meta(indice))  # manifest non ancora scritto
    assert con_grazia.elimina_scaduti() == 0
    assert any(base.rglob("*.npy"))


def test_salvataggio_fallito_non_anticipa_la_scadenza(
    dati: dict[str, Any], archivio: ArchivioLocale, orologio: Orologio, monkeypatch: pytest.MonkeyPatch
) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(25)
    archivio.registra_ricerca("CASO_SINTETICO_001")

    def attiva_che_fallisce(self: ArchivioLocale, base: Path, versione: str) -> None:
        raise OSError("disco pieno")

    monkeypatch.setattr(ArchivioLocale, "_attiva", attiva_che_fallisce)
    with pytest.raises(OSError):
        archivio.salva(indice_di(dati))
    orologio.avanza(10)
    assert archivio.esiste("CASO_SINTETICO_001")


def test_ultima_ricerca_legata_alla_versione(
    dati: dict[str, Any], archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    orologio.avanza(10)
    archivio.registra_ricerca("CASO_SINTETICO_001")
    orologio.avanza(5)
    archivio.salva(indice_di(dati))
    assert archivio.carica("CASO_SINTETICO_001").ultima_ricerca is None


def test_registra_ricerca_su_indice_cancellato(
    dati: dict[str, Any], archivio: ArchivioLocale, monkeypatch: pytest.MonkeyPatch
) -> None:
    archivio.salva(indice_di(dati))

    def scrittura_che_fallisce(self: ArchivioLocale, percorso: Path, dati_json: Any) -> None:
        raise FileNotFoundError("cartella sparita")

    monkeypatch.setattr(ArchivioLocale, "_scrivi_atomico", scrittura_che_fallisce)
    with pytest.raises(IndiceNonDisponibile):
        archivio.registra_ricerca("CASO_SINTETICO_001")


def test_sostituzione_riprova_se_il_file_e_bloccato(
    dati: dict[str, Any], archivio: ArchivioLocale, monkeypatch: pytest.MonkeyPatch
) -> None:
    originale = storage.os.replace
    fallimenti = [PermissionError("in uso")] * 2

    def replace_bloccato(sorgente: Any, destinazione: Any) -> None:
        if fallimenti:
            raise fallimenti.pop()
        originale(sorgente, destinazione)

    monkeypatch.setattr(storage.os, "replace", replace_bloccato)
    archivio.salva(indice_di(dati))
    assert archivio.esiste("CASO_SINTETICO_001")


# ---------------------------------------------------------------- metadati e dati danneggiati


def _cartella_attiva(tmp_path: Path) -> Path:
    """Cartella della versione attiva nell'archivio di prova."""
    return next((tmp_path / "indici").glob("*/versioni/*"))


@pytest.mark.parametrize(
    "modifica",
    [
        {"creato_il": "xx"},
        {"creato_il": "2030-01-01T09:00:00"},
        {"modello": None},
        {"dimensione": "32"},
    ],
)
def test_metadati_danneggiati(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, modifica: dict[str, Any]
) -> None:
    archivio.salva(indice_di(dati))
    file_meta = _cartella_attiva(tmp_path) / "meta.json"
    meta = json.loads(file_meta.read_text(encoding="utf-8"))
    file_meta.write_text(json.dumps({**meta, **modifica}), encoding="utf-8")
    assert not archivio.esiste("CASO_SINTETICO_001")
    with pytest.raises(IndiceNonDisponibile):
        archivio.carica("CASO_SINTETICO_001")


def test_metadati_danneggiati_non_bloccano_la_pulizia(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    file_meta = _cartella_attiva(tmp_path) / "meta.json"
    file_meta.write_text('{"creato_il": "xx"}', encoding="utf-8")
    dati["caseID"] = "SECONDO"
    archivio.salva(indice_di(dati))
    orologio.avanza(31)
    assert archivio.elimina_scaduti() == 2
    assert list((tmp_path / "indici").iterdir()) == [] or not any((tmp_path / "indici").rglob("*.npy"))


def test_ultima_ricerca_senza_fuso_ignorata(
    dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, orologio: Orologio
) -> None:
    archivio.salva(indice_di(dati))
    archivio.registra_ricerca("CASO_SINTETICO_001")
    accesso = next((tmp_path / "indici").glob("*/accesso.json"))
    contenuto = json.loads(accesso.read_text(encoding="utf-8"))
    contenuto["ultima_ricerca"] = "2030-01-01T09:00:00"
    accesso.write_text(json.dumps(contenuto), encoding="utf-8")
    assert archivio.carica("CASO_SINTETICO_001").ultima_ricerca is None


@pytest.mark.parametrize("riga", ['"abc"', "[1, 2]"])
def test_token_non_validi(dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale, riga: str) -> None:
    archivio.salva(indice_di(dati))
    (_cartella_attiva(tmp_path) / "tokens.jsonl").write_text(f"{riga}\n{riga}\n", encoding="utf-8")
    with pytest.raises(IndiceNonDisponibile):
        archivio.carica("CASO_SINTETICO_001")


def test_vettori_non_finiti(dati: dict[str, Any], tmp_path: Path, archivio: ArchivioLocale) -> None:
    archivio.salva(indice_di(dati))
    np.save(_cartella_attiva(tmp_path) / "embeddings.npy", np.full((2, 32), np.nan, dtype=np.float32))
    with pytest.raises(IndiceNonDisponibile):
        archivio.carica("CASO_SINTETICO_001")
