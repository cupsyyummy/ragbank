"""Anagrafica (fase A): organo decisionale predefinito, relazione di gruppo da elenco, valori cercati online.

Dati sintetici e modello finto: provano la catena (fonte -> pagina -> Word), non la qualità di Gemini.
"""

import re
from pathlib import Path
from typing import Any

import docx
import pytest

from eval.baseline_fei import LlmContatore
from fei_agent.anagrafica import (
    ErroreAnagrafica, leggi_elenco_gruppo, normalizza_azienda, relazione_gruppo, valida_valore_anagrafica,
)
from fei_agent.campi import definizione_per_nome
from fei_agent.chat import riepilogo_caso
from fei_agent.config import CONFIG_FEI
from fei_agent.guida import ErroreGuida, Fonte, Guida, RegistroCasi
from fei_agent.schemi import NON_TROVATO, CampoParti, Stato
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.llm_finto import LlmRegole
from tests.test_fei_orchestratore import CONFIG_PROVA
from tests.test_fei_web import caso_analizzato, chiama, nuova_app

CAMPI_ANAGRAFICA = (
    CampoParti.ORGANO_DECISIONALE, CampoParti.RELAZIONE_GRUPPO, CampoParti.FORNITORE_LEI,
    CampoParti.FORNITORE_REGISTRAZIONE, CampoParti.FORNITORE_AUTORITA,
)
LEI_FINTO = "ABCD1234EFGH5678IJ90"  # 20 caratteri, inventato
ELENCO = "Denominazione\nBanca Madre Esempio S.p.A.\nFornitore Esempio SRL\nAltra Societa Fittizia S.p.A.\n"


class LlmConFornitore(LlmRegole):
    """Come LlmRegole, ma legge anche la denominazione del fornitore dalla frase "(di seguito il Fornitore)"."""

    def _fornitore_denominazione(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        for documento, frase in frasi:
            if "(di seguito il Fornitore)" in frase:
                return self._fatto(["Fornitore Esempio S.r.l."], [(documento, frase)])
        return self._assente()


@pytest.fixture(scope="module")
def contratti(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[Path]]:
    return genera(tmp_path_factory.mktemp("anagrafica"))


def guida_nuova(tmp_path: Path, contratti: dict[int, list[Path]], numero: int = 1, etichetta: str = "Cliente Prova") -> Guida:
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo(etichetta))
    guida.aggiungi_documenti(contratti[numero])
    return guida


def analizza(guida: Guida, llm: Any = None) -> Any:
    return guida.analizza(EmbedderFinto(), llm or LlmConFornitore(), config_ricerca=CONFIG_PROVA)


def voce(guida: Guida, campo: CampoParti):  # type: ignore[no-untyped-def]
    return next(v for v in guida.caso.voci if v.campo == campo.value)


# ---- logica pura (A2: formati)

def test_normalizza_toglie_forma_giuridica_accenti_e_punteggiatura() -> None:
    assert normalizza_azienda("Fornitore Esempio S.r.l.") == normalizza_azienda("FORNITORE ESEMPIO srl") == "fornitore esempio"
    assert normalizza_azienda("Società  Città S.p.A.") == "societa citta"


def test_elenco_gruppo_csv_con_intestazione_punto_e_virgola_e_bom() -> None:
    assert leggi_elenco_gruppo(ELENCO.encode()) == ["Banca Madre Esempio S.p.A.", "Fornitore Esempio SRL", "Altra Societa Fittizia S.p.A."]
    assert leggi_elenco_gruppo("\ufeffNome;Note\nAlfa Esempio S.p.A.;x\n\nBeta Esempio S.r.l.;y\n".encode()) == ["Alfa Esempio S.p.A.", "Beta Esempio S.r.l."]


@pytest.mark.parametrize("contenuto", [b"", b"\n\n", b"Denominazione\n", b"\xff\xfe\x00bad"])
def test_elenco_gruppo_non_valido(contenuto: bytes) -> None:
    with pytest.raises(ErroreAnagrafica):
        leggi_elenco_gruppo(contenuto)


def test_csv_rovinato_e_errore_chiaro_non_eccezione() -> None:
    with pytest.raises(ErroreAnagrafica, match="CSV"):
        leggi_elenco_gruppo(b"x" * 200_000)


def test_forma_giuridica_tolta_solo_in_coda() -> None:
    assert normalizza_azienda("Se Costruzioni") != normalizza_azienda("Costruzioni S.E.")
    assert normalizza_azienda("Costruzioni S.E.") == normalizza_azienda("Costruzioni")


def test_relazione_gruppo_nell_elenco_e_fuori() -> None:
    elenco = ["Fornitore Esempio SRL", "Altra Esempio S.p.A."]
    dentro = relazione_gruppo("Fornitore Esempio S.r.l.", elenco)
    assert (dentro.etichetta, dentro.riga) == (CONFIG_FEI.etichetta_intragruppo, 1)
    fuori = relazione_gruppo("Terza Societa Fittizia S.p.A.", elenco)
    assert (fuori.etichetta, fuori.riga) == (CONFIG_FEI.etichetta_fuori_gruppo, None)
    assert relazione_gruppo("Fornitore Esempio Italia S.r.l.", elenco).riga is None  # niente confronti parziali


def test_formati_dei_valori_scritti_a_mano() -> None:
    assert valida_valore_anagrafica("fornitore_lei", "abcd 1234 efgh 5678 ij90") == LEI_FINTO
    for sbagliato in ("ABC", "ABCD1234EFGH5678IJKL", LEI_FINTO + "1"):
        with pytest.raises(ErroreAnagrafica):
            valida_valore_anagrafica("fornitore_lei", sbagliato)
    assert valida_valore_anagrafica("relazione_gruppo", "ips") == "IPS"
    with pytest.raises(ErroreAnagrafica):
        valida_valore_anagrafica("relazione_gruppo", "forse")
    assert valida_valore_anagrafica("fornitore_registrazione", "  REA  MI-000000 ") == "REA MI-000000"


# ---- guida

def test_organo_decisionale_predefinito_con_fonte(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    v = voce(guida, CampoParti.ORGANO_DECISIONALE)
    assert v.valore == "Management Board" and v.stato == Stato.FATTO.value and v.fonte == Fonte.ANAGRAFICA.value
    assert "predefinito" in v.fonte_dettaglio and v.richiede_revisione and not v.confermato
    guida.correggi("organo_decisionale", "Consiglio di Amministrazione")  # l'analista può cambiarlo
    assert voce(guida, CampoParti.ORGANO_DECISIONALE).fonte == Fonte.UTENTE.value
    guida.rianalizza(EmbedderFinto(), LlmConFornitore(), config_ricerca=CONFIG_PROVA)
    assert voce(guida, CampoParti.ORGANO_DECISIONALE).valore == "Consiglio di Amministrazione"  # i campi decisi non si toccano


def test_senza_elenco_la_relazione_resta_non_trovato_mai_esterno(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    v = voce(guida, CampoParti.RELAZIONE_GRUPPO)
    assert v.stato == Stato.NON_TROVATO.value and v.valore is None and v.fonte == Fonte.MANCANTE.value
    assert voce(guida, CampoParti.FORNITORE_DENOMINAZIONE).valore == "Fornitore Esempio S.r.l."


def test_elenco_con_il_fornitore_da_intragruppo_con_riga(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    assert guida.carica_elenco_gruppo(ELENCO.encode()) == 3
    v = voce(guida, CampoParti.RELAZIONE_GRUPPO)
    assert v.valore == "Intragruppo" and v.stato == Stato.FATTO.value and v.fonte == Fonte.ANAGRAFICA.value
    assert "riga 2" in v.fonte_dettaglio and v.richiede_revisione and v.confidenza == "alta"


def test_fornitore_assente_dall_elenco_e_inferenza_da_rivedere(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    guida.carica_elenco_gruppo(b"Banca Madre Esempio S.p.A.\n")  # prima dell'analisi: si applica dopo
    analizza(guida)
    v = voce(guida, CampoParti.RELAZIONE_GRUPPO)
    assert v.valore == "Fuori dal gruppo" and v.stato == Stato.INFERENZA.value and v.confidenza == "media"
    assert "non compare" in v.fonte_dettaglio and v.richiede_revisione


def test_fornitore_non_trovato_la_relazione_resta_non_trovato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    guida.lascia_non_trovato("fornitore_denominazione")  # senza nome del fornitore non si può confrontare
    guida.carica_elenco_gruppo(ELENCO.encode())
    assert voce(guida, CampoParti.RELAZIONE_GRUPPO).valore is None


def test_elenco_nuovo_aggiorna_il_calcolo_non_le_decisioni(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    guida.carica_elenco_gruppo(ELENCO.encode())
    guida.carica_elenco_gruppo(b"Altra Esempio S.p.A.\n")
    assert voce(guida, CampoParti.RELAZIONE_GRUPPO).valore == "Fuori dal gruppo"
    guida.conferma("relazione_gruppo")
    guida.carica_elenco_gruppo(ELENCO.encode())
    assert voce(guida, CampoParti.RELAZIONE_GRUPPO).valore == "Fuori dal gruppo"  # già deciso: non si tocca


def test_valori_cercati_online_chiedono_la_fonte_e_il_formato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    for campo in ("fornitore_lei", "fornitore_registrazione", "fornitore_autorita"):
        with pytest.raises(ErroreGuida, match="fonte"):
            guida.correggi(campo, "valore")
    with pytest.raises(ErroreGuida, match="LEI"):
        guida.correggi("fornitore_lei", "troppo corto", "Banca dati X")
    guida.correggi("fornitore_lei", LEI_FINTO.lower(), "Banca dati X")
    v = voce(guida, CampoParti.FORNITORE_LEI)
    assert v.valore == LEI_FINTO and v.fonte == Fonte.UTENTE.value and v.fonte_dettaglio == "Banca dati X" and v.richiede_revisione
    guida.lascia_non_trovato("fornitore_autorita")  # senza fonte resta "non trovato", mai "no"
    assert voce(guida, CampoParti.FORNITORE_AUTORITA).valore is None and voce(guida, CampoParti.FORNITORE_AUTORITA).stato == "non_trovato"


def test_campi_senza_fonte_restano_non_trovato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    for campo in ("entita_firmataria_non_elencata", "data_prossimo_rinnovo", "fornitore_lei", "fornitore_registrazione", "fornitore_autorita"):
        v = next(x for x in guida.caso.voci if x.campo == campo)
        assert v.stato == Stato.NON_TROVATO.value and v.valore is None and v.fonte == Fonte.MANCANTE.value, campo


def test_caso_vecchio_senza_fonte_dettaglio_si_carica(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    import json

    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    percorso = guida.cartella_caso() / "caso.json"
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    for v in dati["voci"]:
        v.pop("fonte_dettaglio")
    percorso.write_text(json.dumps(dati), encoding="utf-8")
    ricaricato = RegistroCasi(tmp_path / "casi").carica(guida.caso.case_id)
    assert all(v.fonte_dettaglio == "" for v in ricaricato.voci)


def test_endpoint_elenco_gruppo_rifiuta_file_troppo_grande_e_non_utf8(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, _, _ = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    assert chiama(app, "POST", f"/api/casi/{case_id}/elenco-gruppo", corpo=b"a\n" * CONFIG_FEI.elenco_gruppo_max_byte)[0] == 400
    assert chiama(app, "POST", f"/api/casi/{case_id}/elenco-gruppo", corpo=b"\xff\xfe\x00bad")[0] == 400


def test_valore_lungo_vietato_solo_per_i_campi_anagrafica() -> None:
    lungo = "x" * (CONFIG_FEI.valore_max_caratteri + 1)
    with pytest.raises(ErroreAnagrafica):
        valida_valore_anagrafica("fornitore_autorita", lungo)
    assert valida_valore_anagrafica("descrizione_funzione", lungo) == lungo


# ---- A6: nessuna chiamata in più

def test_nessuna_chiamata_in_piu_al_modello(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    llm = LlmContatore(LlmConFornitore())  # type: ignore[arg-type]
    analizza(guida, llm)
    assert len(llm.token_per_chiamata) == 12  # come la baseline 0
    guida.carica_elenco_gruppo(ELENCO.encode())
    assert len(llm.token_per_chiamata) == 12
    prompt = "\n".join(llm.interno.prompt)  # type: ignore[attr-defined]
    for campo in ("organo_decisionale", "relazione_gruppo", "fornitore_lei", "fornitore_registrazione", "fornitore_autorita"):
        assert not re.search(rf"CAMPO: {campo}\b", prompt)


# ---- A3 e A7: fonte visibile nel Word

def test_word_mostra_la_fonte_dei_valori_nuovi(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    guida.carica_elenco_gruppo(ELENCO.encode())
    guida.correggi("fornitore_lei", LEI_FINTO, "Banca dati X")
    percorso = guida.esporta_word("prova.docx")
    righe = {}
    for tabella in docx.Document(str(percorso)).tables:
        for riga in tabella.rows:
            testi = [c.text for c in riga.cells]
            righe[testi[0]] = testi
    tutto = "\n".join(" | ".join(t) for t in righe.values())
    assert "Intragruppo" in tutto and "Anagrafica (non dai contratti): Elenco società del gruppo (elenco_gruppo.csv, riga 2 dell'elenco senza intestazione né righe vuote)" in tutto
    assert "Management Board" in tutto and "Valore predefinito di configurazione" in tutto
    assert LEI_FINTO in tutto and "fonte indicata: Banca dati X" in tutto
    testo_bozza = guida.testo_bozza()
    assert "da anagrafica: Elenco società del gruppo" in testo_bozza and "fonte indicata: Banca dati X" in testo_bozza


# ---- A4: isolamento per caso

def test_elenco_e_valori_non_passano_da_un_caso_all_altro(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    registro = RegistroCasi(tmp_path / "casi")
    a = Guida(registro, registro.nuovo("Cliente Alfa"))
    b = Guida(registro, registro.nuovo("Cliente Beta"))
    for g in (a, b):
        g.aggiungi_documenti(contratti[1])
        analizza(g)
    a.carica_elenco_gruppo(ELENCO.encode())
    a.correggi("fornitore_lei", LEI_FINTO, "Banca dati X")
    b = Guida(registro, registro.carica(b.caso.case_id))
    assert voce(b, CampoParti.RELAZIONE_GRUPPO).valore is None
    assert voce(b, CampoParti.FORNITORE_LEI).valore is None
    assert not (b.cartella_caso() / "elenco_gruppo.csv").exists()
    assert "Altra Societa Fittizia" not in (b.cartella_caso() / "caso.json").read_text(encoding="utf-8")
    assert LEI_FINTO not in (b.cartella_caso() / "caso.json").read_text(encoding="utf-8")


# ---- A5: dati personali

def test_i_campi_nuovi_non_sono_dati_personali_e_la_chat_non_vede_l_elenco(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    for campo in CAMPI_ANAGRAFICA:
        assert not definizione_per_nome(campo.value).dato_personale
    guida = guida_nuova(tmp_path, contratti)
    analizza(guida)
    guida.carica_elenco_gruppo(ELENCO.encode())
    riepilogo = riepilogo_caso(guida.caso)
    assert "Intragruppo" in riepilogo and "da anagrafica" in riepilogo
    assert "Altra Societa Fittizia" not in riepilogo and "Banca Madre" not in riepilogo  # l'elenco non entra nel prompt
    for v in guida.caso.voci:  # i campi personali (contatti) restano nascosti
        if definizione_per_nome(v.campo) is not None and definizione_per_nome(v.campo).dato_personale and v.valore:
            assert v.valore not in riepilogo


# ---- A7: dalla pagina al Word

def test_catena_completa_dalla_pagina_al_word(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, _ = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/elenco-gruppo", corpo=b"Fornitore Esempio S.r.l.\n")
    assert stato == 200
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/campi/fornitore_lei/correggi", {"valore": LEI_FINTO})
    assert stato == 400  # senza fonte
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/campi/fornitore_lei/correggi", {"valore": LEI_FINTO, "fonte": "Banca dati X"})
    assert stato == 200
    voci = {v["campo"]: v for v in caso["voci"]}
    assert voci["fornitore_lei"]["fonte_dettaglio"] == "Banca dati X"
    assert voci["organo_decisionale"]["fonte"] == "anagrafica" and caso["riepilogo"]["da_anagrafica"] == 0  # non ancora decisi
    chiama(app, "POST", f"/api/casi/{case_id}/campi/organo_decisionale/conferma", {})
    _, caso = chiama(app, "GET", f"/api/casi/{case_id}")
    assert caso["riepilogo"]["da_anagrafica"] == 1
    stato, _ = chiama(app, "POST", f"/api/casi/{case_id}/elenco-gruppo", corpo=b"")
    assert stato == 400
    guida = Guida(registro, registro.carica(case_id))
    percorso = guida.esporta_word("web.docx")
    testo = "\n".join(c.text for t in docx.Document(str(percorso)).tables for r in t.rows for c in r.cells)
    assert "Management Board" in testo and LEI_FINTO in testo and "Banca dati X" in testo and NON_TROVATO in testo
