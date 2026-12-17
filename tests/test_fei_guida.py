"""Test della guida alla creazione del caso: fasi, scelte dell'utente, bozza, isolamento."""

from dataclasses import replace
from pathlib import Path

import pytest

from core.config import CONFIG, Modalita
from fei_agent.guida import ErroreGuida, Fase, Fonte, Guida, RegistroCasi
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.llm_finto import LlmRegole

CONFIG_PROVA = {
    **CONFIG,
    Modalita.FORM: replace(CONFIG[Modalita.FORM], tau=-1.0),
    Modalita.DOMANDA: replace(CONFIG[Modalita.DOMANDA], tau=-1.0),
}


@pytest.fixture()
def contratti(tmp_path: Path) -> dict[int, list[Path]]:
    return genera(tmp_path / "contratti")


def guida_analizzata(tmp_path: Path, file: list[Path], etichetta: str = "Cliente Prova") -> Guida:
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo(etichetta))
    assert guida.aggiungi_documenti(file) == []
    guida.analizza(EmbedderFinto(), LlmRegole(), config_ricerca=CONFIG_PROVA)
    return guida


def test_progressivo_e_etichetta(tmp_path: Path) -> None:
    registro = RegistroCasi(tmp_path)
    assert registro.nuovo("Cliente A").case_id == "FEI-0001"
    assert registro.nuovo("  Cliente   B ").etichetta == "Cliente B"
    assert registro.nuovo("Cliente C").case_id == "FEI-0003"
    with pytest.raises(ErroreGuida):
        registro.nuovo("   ")
    assert [c[0] for c in registro.elenco()] == ["FEI-0001", "FEI-0002", "FEI-0003"]


def test_documenti_rifiutati_senza_nomi_e_analisi_senza_documenti(tmp_path: Path) -> None:
    registro = RegistroCasi(tmp_path)
    guida = Guida(registro, registro.nuovo("Cliente"))
    (tmp_path / "x.txt").write_text("ciao")
    problemi = guida.aggiungi_documenti([tmp_path / "x.txt", tmp_path / "manca.pdf"])
    assert len(problemi) == 2 and not any("x.txt" in p or "manca" in p for p in problemi)
    with pytest.raises(ErroreGuida, match="almeno un documento"):
        guida.analizza(EmbedderFinto(), LlmRegole())


def test_percorso_completo_fino_alla_bozza(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_analizzata(tmp_path, contratti[1])
    assert guida.caso.fase == Fase.REVISIONE.value
    with pytest.raises(ErroreGuida, match="Mancano"):
        guida.chiudi_bozza()
    while (voce := guida.prossimo()) is not None:
        guida.conferma(voce.campo)
    testo = guida.chiudi_bozza()
    assert guida.caso.fase == Fase.BOZZA.value and guida.caso.stato_documento == "BOZZA"
    assert "BOZZA" in testo and "Italia" in testo and "pag. " in testo
    assert (tmp_path / "casi" / "FEI-0001" / "bozza.md").is_file()
    with pytest.raises(ErroreGuida):
        guida.conferma("DATA_LOCATIONS")  # a bozza chiusa non si modifica


def test_correzione_dell_utente_e_campo_lasciato_mancante(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_analizzata(tmp_path, contratti[7])  # caso con campi assenti
    voce = next(v for v in guida.caso.voci if v.campo == "SENSITIVE_DATA_TRANSFER")
    assert voce.stato == "non_trovato" and voce.valore is None
    guida.conferma("SENSITIVE_DATA_TRANSFER")  # confermare l'assenza non la trasforma in "no"
    assert voce.valore is None and voce.fonte == Fonte.MANCANTE.value
    with pytest.raises(ErroreGuida, match="sì oppure no"):
        guida.correggi("SENSITIVE_DATA_TRANSFER", "forse")
    guida.correggi("SENSITIVE_DATA_TRANSFER", "Si")
    assert voce.valore == "sì" and voce.fonte == Fonte.UTENTE.value and voce.confermato
    guida.correggi("SERVICE_COUNTRIES", "Italia; Spagna")
    guida.lascia_non_trovato("DATA_LOCATIONS")
    assert next(v for v in guida.caso.voci if v.campo == "DATA_LOCATIONS").valore is None
    with pytest.raises(ErroreGuida, match="vuoto"):
        guida.correggi("CLOUD_SERVICE_MODELS", "  ")
    with pytest.raises(ErroreGuida, match="sconosciuto"):
        guida.conferma("CAMPO_INVENTATO")


def test_conflitto_si_risolve_scegliendo_una_fonte(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_analizzata(tmp_path, contratti[8])
    voce = next(v for v in guida.caso.voci if v.campo == "DATA_LOCATIONS")
    assert voce.stato == "conflitto" and len(voce.alternative) == 2
    with pytest.raises(ErroreGuida, match="conflitto"):
        guida.conferma("DATA_LOCATIONS")
    with pytest.raises(ErroreGuida, match="non valida"):
        guida.scegli_alternativa("DATA_LOCATIONS", 3)
    scelta = voce.alternative[1]["valore"]
    guida.scegli_alternativa("DATA_LOCATIONS", 2)
    assert voce.valore == scelta and voce.citazioni and voce.fonte == Fonte.UTENTE.value
    assert voce.stato == "fatto" and "conflitto_risolto_dall_utente" in voce.segnalazioni


def test_riprendere_un_caso_salvato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_analizzata(tmp_path, contratti[2])
    guida.conferma(guida.prossimo().campo)  # type: ignore[union-attr]
    registro = RegistroCasi(tmp_path / "casi")
    ripreso = Guida(registro, registro.carica("FEI-0001"))
    assert ripreso.caso == guida.caso
    with pytest.raises(ErroreGuida):
        registro.carica("../etc")  # il nome del caso non può uscire dalla cartella
    with pytest.raises(ErroreGuida):
        registro.carica("FEI-0099")


def test_due_casi_restano_separati(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    registro = RegistroCasi(tmp_path / "casi")
    uno, due = registro.nuovo("Cliente Alfa"), registro.nuovo("Cliente Beta")
    g1, g2 = Guida(registro, uno), Guida(registro, due)
    g1.aggiungi_documenti(contratti[1])
    g2.aggiungi_documenti(contratti[2])
    g1.analizza(EmbedderFinto(), LlmRegole(), config_ricerca=CONFIG_PROVA)
    assert registro.carica("FEI-0002").voci == [] and registro.carica("FEI-0002").documenti == [str(p) for p in contratti[2]]
    assert (tmp_path / "casi" / "FEI-0001" / "caso.json").is_file()


def test_nome_caso_non_esce_dalla_cartella(tmp_path: Path) -> None:
    registro = RegistroCasi(tmp_path / "casi")
    from fei_agent.guida import CasoGuidato

    for nome in ("../x", "FEI-0001\n", "FEI-١٢٣٤", "FEI-1", "fei-0001"):
        with pytest.raises(ErroreGuida):
            registro.cartella(nome)
        with pytest.raises(ErroreGuida):
            registro.salva(CasoGuidato(nome, "x"))
    assert not (tmp_path / "x").exists()


def test_salvataggio_atomico_e_nuovo_non_sovrascrive(tmp_path: Path) -> None:
    registro = RegistroCasi(tmp_path)
    uno = registro.nuovo("Cliente A")
    assert not list((tmp_path / uno.case_id).glob("*.tmp"))
    (tmp_path / "FEI-0002").mkdir()  # cartella senza caso.json, es. creata da un altro processo
    due = registro.nuovo("Cliente B")
    assert due.case_id == "FEI-0003"
    assert registro.carica("FEI-0001").etichetta == "Cliente A"


def test_elenco_con_caso_illeggibile_e_stato_documento_forzato(tmp_path: Path) -> None:
    registro = RegistroCasi(tmp_path)
    registro.nuovo("Cliente A")
    (tmp_path / "FEI-0002").mkdir()
    (tmp_path / "FEI-0002" / "caso.json").write_text("{rotto", encoding="utf-8")
    assert registro.elenco() == [("FEI-0001", "Cliente A", "documenti"), ("FEI-0002", "?", "illeggibile")]
    with pytest.raises(ErroreGuida, match="non è leggibile"):
        registro.carica("FEI-0002")
    percorso = tmp_path / "FEI-0001" / "caso.json"
    percorso.write_text(percorso.read_text(encoding="utf-8").replace('"BOZZA"', '"APPROVATO"'), encoding="utf-8")
    assert registro.carica("FEI-0001").stato_documento == "BOZZA"


def test_percorsi_assoluti_e_senza_doppioni(tmp_path: Path, contratti: dict[int, list[Path]], monkeypatch: pytest.MonkeyPatch) -> None:
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo("Cliente"))
    monkeypatch.chdir(contratti[1][0].parent)
    guida.aggiungi_documenti([Path(contratti[1][0].name), contratti[1][0]])
    assert guida.caso.documenti == [str(contratti[1][0].resolve())]


def test_valore_di_assenza_scritto_dall_utente_rifiutato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_analizzata(tmp_path, contratti[7])
    for valore in ("non trovato", "N/A", "nessuno"):
        with pytest.raises(ErroreGuida, match="assenza"):
            guida.correggi("DATA_LOCATIONS", valore)
    guida.correggi("SENSITIVE_DATA_TRANSFER", "Sì")
    assert next(v for v in guida.caso.voci if v.campo == "SENSITIVE_DATA_TRANSFER").valore == "sì"
