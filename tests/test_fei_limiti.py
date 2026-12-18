"""Thread B (limiti noti): pertinenza delle citazioni (B1), coerenza tra famiglie (B2), timeout di rete (B3)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from core.schemi import ChunkTrovato
from eval.baseline_fei import misura_tutti
from fei_agent.campi import DEFINIZIONI_TUTTE, definizione
from fei_agent.coerenza import controlla_coerenza, valori_decisi
from fei_agent.config import CONFIG_FEI
from fei_agent.guida import Guida, RegistroCasi
from fei_agent.llm import ModelloConPause
from fei_agent.revisore import rivedi_campo
from fei_agent.schemi import (
    Campo, CampoClausola, CampoCloud, CampoContatti, CampoContratto, CampoCriticita, CampoParti, CampoValutazione,
    CitazioneLLM, RispostaCampoLLM, Stato,
)
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import casi, genera
from tests.llm_finto import LlmRegole
from tests.test_fei_guida import CONFIG_PROVA as CONFIG_GUIDA
from tests.test_fei_llm_pause import OK, ErroreServizio, ModelloDaCopione, Tempo, avvolgi
from tests.test_fei_orchestratore import CONFIG_PROVA

DOC = "contratto.pdf"
FUORI_TEMA = "Il presente documento è redatto in due copie originali."
# (campo, valore, citazione che parla dell'argomento): una per famiglia di campi, più i casi delicati
ESEMPI: tuple[tuple[Campo, str, str], ...] = (
    (CampoCloud.DATA_LOCATIONS, "Italia", "I dati sono conservati in Italia presso il data center primario."),
    (CampoCloud.CLOUD_SERVICE_MODELS, "SaaS", "Il servizio è erogato come SaaS."),
    (CampoCriticita.FUNZIONE_CRITICA_IMPORTANTE, "sì", "La funzione è classificata critica o importante."),
    (CampoCriticita.DATA_VALUTAZIONE_CRITICITA, "2024-03-15", "La valutazione di criticità è stata eseguita il 15/03/2024."),
    (CampoContatti.EMAIL, "referente@example.test", "Referente: referente@example.test."),
    (CampoContatti.TELEFONO, "+39 06 0000000", "Telefono del referente: +39 06 0000000."),
    (CampoParti.FORNITORE_DENOMINAZIONE, "Fornitore Esempio S.p.A.", "Il Fornitore è Fornitore Esempio S.p.A., con sede a Roma."),
    (CampoParti.CAPOGRUPPO_FORNITORE, "Gruppo Esempio", "La capogruppo del fornitore è Gruppo Esempio."),
    (CampoContratto.DATA_DECORRENZA, "2024-01-01", "Il contratto decorre dal 1 gennaio 2024."),
    (CampoContratto.PREAVVISO_USCITA_ISTITUZIONE_GIORNI, "90", "La Banca può recedere con preavviso di 90 giorni."),
    (CampoClausola.LEGGE_APPLICABILE, "legge italiana", "Il contratto è regolato dalla legge italiana."),
    (CampoClausola.SLA_DEFINITI, "sì", "Sono definiti i livelli di servizio (SLA) con penali."),
    (CampoClausola.SUBAPPALTO_CONTRATTUALE, "generally prohibited", "Il subappalto è vietato senza autorizzazione."),
    (CampoValutazione.CLOUD, "sì", "Il servizio è erogato in cloud pubblico."),
    (CampoValutazione.APPLICABILITA_NORMATIVA, "DORA", "All'accordo si applica il Regolamento DORA."),
)


def _chunk(*frasi: str) -> list[ChunkTrovato]:
    return [ChunkTrovato(chunk_id="c1", documentName=DOC, pageIds=["D_P1"], pagine=[1], sezione="", percorso="",
                         gruppi=["g"], trovato_da=[], coseno=0.9, testo=" ".join(frasi))]


def _rivedi(campo: Campo, valore: str, estratto: str, frasi: tuple[str, ...]):  # type: ignore[no-untyped-def]
    risposta = RispostaCampoLLM(stato=Stato.FATTO, valore=valore, citazioni=[CitazioneLLM(documento=DOC, estratto=estratto)], confidenza="alta")
    return rivedi_campo(campo, risposta, _chunk(*frasi), lambda n, p, e: f"pag. {p}")


@pytest.mark.parametrize(("campo", "valore", "pertinente"), ESEMPI)
def test_citazione_pertinente_non_e_segnalata(campo: Campo, valore: str, pertinente: str) -> None:
    r = _rivedi(campo, valore, pertinente, (pertinente, FUORI_TEMA))
    assert r.stato is Stato.FATTO and r.valore == valore
    assert "citazione_non_pertinente" not in r.segnalazioni


@pytest.mark.parametrize(("campo", "valore", "pertinente"), ESEMPI)
def test_citazione_fuori_tema_tiene_il_valore_e_lo_segnala(campo: Campo, valore: str, pertinente: str) -> None:
    """Decisione del 17/12: il valore resta, "da rivedere", con citazione e sicurezza mai "alta"."""
    r = _rivedi(campo, valore, FUORI_TEMA, (pertinente, FUORI_TEMA))
    assert r.stato is Stato.FATTO and r.valore == valore and r.citazioni
    assert "citazione_non_pertinente" in r.segnalazioni
    assert r.richiede_revisione and r.confidenza != "alta"
    assert any("citazione_non_pertinente" in m for m in r.motivi_revisione)


def test_una_citazione_pertinente_basta_e_quella_fuori_tema_si_toglie() -> None:
    campo, valore, pertinente = ESEMPI[0]
    risposta = RispostaCampoLLM(stato=Stato.FATTO, valore=valore, confidenza="alta", citazioni=[
        CitazioneLLM(documento=DOC, estratto=FUORI_TEMA), CitazioneLLM(documento=DOC, estratto=pertinente)])
    r = rivedi_campo(campo, risposta, _chunk(pertinente, FUORI_TEMA), lambda n, p, e: "pag. 1")
    assert "citazione_non_pertinente" not in r.segnalazioni and [c.estratto for c in r.citazioni] == [pertinente]


def test_campo_senza_regola_di_pertinenza_non_cambia() -> None:
    """nome_cognome e ruolo non hanno parole chiave utili: mai segnalati per pertinenza."""
    for campo in (CampoContatti.NOME_COGNOME, CampoContatti.RUOLO):
        assert not definizione(campo).termini_pertinenti
        r = _rivedi(campo, "Mario Esempio", FUORI_TEMA, (FUORI_TEMA,))
        assert r.stato is Stato.FATTO and "citazione_non_pertinente" not in r.segnalazioni


def test_elenco_dei_campi_coperti_dalla_pertinenza() -> None:
    """Coperti: tutti i campi estratti dal modello tranne nome_cognome e ruolo. Anagrafica e `non_nei_contratti` non hanno citazioni."""
    senza = {d.campo for d in DEFINIZIONI_TUTTE if not d.non_nei_contratti and not d.termini_pertinenti}
    assert senza == {CampoContatti.NOME_COGNOME, CampoContatti.RUOLO}
    assert all(not d.termini_pertinenti for d in DEFINIZIONI_TUTTE if d.non_nei_contratti)


def test_gold_sintetico_nessuna_citazione_corretta_segnalata(tmp_path: Path) -> None:
    """Nei 9 casi sintetici nessuna citazione giusta è segnalata come fuori tema (nessun falso allarme)."""
    percorsi = genera(tmp_path)
    for caso in casi():
        esito = analizza_caso(RichiestaCaso(caso.numero, caso.etichetta, tuple(percorsi[caso.numero])), EmbedderFinto(),
                              LlmRegole(), config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE)
        segnalati = [r.campo.value for r in esito.campi if "citazione_non_pertinente" in r.segnalazioni]
        assert not segnalati, (caso.numero, segnalati)


# ---------------------------------------------------------------- B3: errori di rete senza codice HTTP




class ReadTimeout(Exception):
    """Come l'errore di lettura scaduta delle librerie di rete: nessun codice, solo il nome della classe."""


def test_timeout_di_rete_ritentato_con_attese_crescenti() -> None:
    tempo, modello = Tempo(), ModelloDaCopione(ReadTimeout("scaduto"), TimeoutError("scaduto"), OK)
    assert avvolgi(modello, tempo).genera_json("i", "c") is OK
    assert modello.chiamate == 3
    assert 10.0 in tempo.soste and 20.0 in tempo.soste


def test_timeout_ritentato_fino_al_limite_poi_l_errore_passa() -> None:
    tempo, modello = Tempo(), ModelloDaCopione(TimeoutError("scaduto"))
    with pytest.raises(TimeoutError):
        avvolgi(modello, tempo).genera_json("i", "c")
    assert modello.chiamate == CONFIG_FEI.tentativi_errori_servizio
    modello2 = ModelloDaCopione(TimeoutError("scaduto"))
    with pytest.raises(TimeoutError):
        avvolgi(modello2, Tempo(), tentativi_errori_servizio=2).genera_json("i", "c")
    assert modello2.chiamate == 2  # il limite è in configurazione


def test_connessione_caduta_ritentata() -> None:
    modello = ModelloDaCopione(ConnectionResetError("caduta"), OK)
    assert avvolgi(modello, Tempo()).genera_json("i", "c") is OK and modello.chiamate == 2


@pytest.mark.parametrize("errore", [ErroreServizio(400, "API key not valid"), ErroreServizio(401), ErroreServizio(403), ValueError("x"), KeyError("k")])
def test_errore_non_ritentabile_passa_subito_senza_attese(errore: Exception) -> None:
    tempo, modello = Tempo(), ModelloDaCopione(errore)
    with pytest.raises(type(errore)):
        avvolgi(modello, tempo).genera_json("i", "c")
    assert modello.chiamate == 1 and tempo.soste == []  # nessuna attesa: chiave non valida e simili si vedono subito


def test_errore_della_libreria_di_rete_vera_ritentato() -> None:
    """Usa l'errore vero di httpx (dipendenza di google-genai, non nuova); senza httpx il test si salta."""
    httpx = pytest.importorskip("httpx")
    modello = ModelloDaCopione(httpx.ReadTimeout("scaduto"), httpx.ConnectError("no rete"), OK)
    assert avvolgi(modello, Tempo()).genera_json("i", "c") is OK and modello.chiamate == 3


def test_nomi_errori_di_rete_in_configurazione() -> None:
    modello = ModelloDaCopione(ReadTimeout("x"))
    senza = replace(CONFIG_FEI, nomi_errori_rete_ritentabili=())
    with pytest.raises(ReadTimeout):
        _senza_pausa_vera(modello, senza).genera_json("i", "c")
    assert modello.chiamate == 1


def _senza_pausa_vera(modello: ModelloDaCopione, cfg):  # type: ignore[no-untyped-def]
    tempo = Tempo()
    return ModelloConPause(modello, replace(cfg, pausa_minima_chiamate_s=12.0), tempo.dormi, tempo.orologio)


# ---------------------------------------------------------------- B2: coerenza tra famiglie




def _nomi(decisi: dict[str, str]) -> list[str]:
    return [i.regola for i in controlla_coerenza(decisi)]


def test_decorrenza_dopo_scadenza_e_stipula_dopo_scadenza() -> None:
    assert _nomi({"data_decorrenza": "2025-01-01", "data_scadenza": "2024-12-31"}) == ["decorrenza_dopo_scadenza"]
    assert _nomi({"data_stipula": "2025-01-01", "data_scadenza": "2024-12-31"}) == ["stipula_dopo_scadenza"]
    assert _nomi({"data_decorrenza": "2024-01-01", "data_scadenza": "2024-01-01", "data_stipula": "2023-12-01"}) == []  # uguali: ok


def test_preavviso_oltre_la_durata_per_banca_e_fornitore() -> None:
    base = {"data_decorrenza": "2024-01-01", "data_scadenza": "2024-03-01"}  # 60 giorni
    assert _nomi({**base, "preavviso_uscita_istituzione_giorni": "90"}) == ["preavviso_istituzione_oltre_durata"]
    assert _nomi({**base, "preavviso_uscita_fornitore_giorni": "90"}) == ["preavviso_fornitore_oltre_durata"]
    assert _nomi({**base, "preavviso_uscita_istituzione_giorni": "60", "preavviso_uscita_fornitore_giorni": "30"}) == []


def test_date_gia_incoerenti_non_generano_anche_il_preavviso() -> None:
    assert _nomi({"data_decorrenza": "2025-01-01", "data_scadenza": "2024-01-01", "preavviso_uscita_istituzione_giorni": "90"}) == [
        "decorrenza_dopo_scadenza"]


def test_valori_incompatibili_cloud_e_criticita() -> None:
    assert _nomi({"CLOUD_SERVICE_MODELS": "Not applicable", "valutazione_cloud": "sì"}) == ["modello_servizio_non_cloud_ma_valutazione_cloud"]
    assert _nomi({"CLOUD_SERVICE_MODELS": "SaaS; PaaS", "valutazione_cloud": "sì"}) == []
    assert _nomi({"CLOUD_DEPLOYMENT_MODELS": "not applicable", "valutazione_cloud": "sì"}) == ["deployment_non_cloud_ma_valutazione_cloud"]
    assert _nomi({"funzione_critica_importante": "sì", "valutazione_criticita_importanza": "no"}) == ["criticita_si_ma_valutazione_no"]
    assert _nomi({"funzione_critica_importante": "no", "valutazione_criticita_importanza": "sì"}) == ["criticita_no_ma_valutazione_si"]
    assert _nomi({"funzione_critica_importante": "sì", "valutazione_criticita_importanza": "sì"}) == []


def test_campo_non_deciso_o_illeggibile_non_partecipa() -> None:
    """Un valore mancante non è una violazione; un formato che non si legge non si confronta (lo segnala già il revisore)."""
    assert _nomi({"data_scadenza": "2024-01-01"}) == []
    assert _nomi({"data_decorrenza": "tra poco", "data_scadenza": "2024-01-01"}) == []
    assert valori_decisi([("a", "non_trovato", None), ("b", "conflitto", None), ("c", "fatto", "x"), ("d", "inferenza", "y")]) == {"c": "x", "d": "y"}


def test_tipo_di_regola_sconosciuto_da_errore() -> None:
    from fei_agent.config import RegolaCoerenza

    cfg = replace(CONFIG_FEI, regole_coerenza=(RegolaCoerenza("x", "boh", ("a",), "m"),))
    with pytest.raises(ValueError, match="sconosciuto"):
        controlla_coerenza({"a": "1"}, cfg)


def test_guida_segnala_senza_toccare_i_valori_e_toglie_la_segnalazione_se_si_corregge(tmp_path: Path) -> None:
    contratti = genera(tmp_path / "contratti")
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo("Cliente Prova"))
    guida.aggiungi_documenti(contratti[1])
    guida.analizza(EmbedderFinto(), LlmRegole(), config_ricerca=CONFIG_GUIDA)
    voci = {v.campo: v for v in guida.caso.voci}
    assert not any(s.startswith("incoerenza:") for v in voci.values() for s in v.segnalazioni)  # il caso sintetico è coerente

    guida.correggi("data_decorrenza", "2999-01-01")
    guida.correggi("data_scadenza", "2024-01-01")
    for campo, atteso in (("data_decorrenza", "2999-01-01"), ("data_scadenza", "2024-01-01")):
        voce = voci[campo]
        assert voce.valore == atteso and voce.stato == "fatto" and voce.fonte == "utente"  # il valore non cambia
        assert "incoerenza:decorrenza_dopo_scadenza" in voce.segnalazioni and voce.richiede_revisione
        assert any(m.startswith("incoerenza tra campi:") for m in voce.motivi_revisione)
    assert guida.riepilogo()["con_segnalazioni"] >= 2

    guida.correggi("data_scadenza", "3000-01-01")  # la correzione risolve: la segnalazione sparisce da entrambi
    for campo in ("data_decorrenza", "data_scadenza"):
        assert not any(s.startswith("incoerenza:") for s in voci[campo].segnalazioni)
        assert not any(m.startswith("incoerenza tra campi:") for m in voci[campo].motivi_revisione)
    assert guida.caso.voci and json.loads((registro.cartella("FEI-0001") / "caso.json").read_text(encoding="utf-8"))


def test_guida_dopo_rianalizza_segnala_con_un_campo_gia_deciso(tmp_path: Path) -> None:
    """I campi decisi non si toccano; il confronto con quelli riletti dal modello viene segnalato, senza chiamate in più."""
    contratti = genera(tmp_path / "contratti")
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo("Cliente Prova"))
    guida.aggiungi_documenti(contratti[1])
    llm = LlmRegole()
    guida.analizza(EmbedderFinto(), llm, config_ricerca=CONFIG_GUIDA)
    guida.correggi("data_decorrenza", "2999-01-01")  # deciso dall'analista
    prima = len(llm.prompt)
    guida.rianalizza(EmbedderFinto(), llm, config_ricerca=CONFIG_GUIDA, famiglie=["contract_date_notice"])
    voci = {v.campo: v for v in guida.caso.voci}
    assert voci["data_decorrenza"].valore == "2999-01-01" and voci["data_decorrenza"].fonte == "utente"
    assert voci["data_scadenza"].valore and "incoerenza:decorrenza_dopo_scadenza" in voci["data_scadenza"].segnalazioni
    assert len(llm.prompt) - prima == 1  # solo la chiamata della famiglia rianalizzata: il controllo non ne aggiunge


# ---------------------------------------------------------------- B4: nessuna chiamata in più

def test_chiamate_e_prompt_invariati_rispetto_alla_baseline(tmp_path: Path) -> None:
    """B1-B3 non toccano i prompt né il numero di chiamate: stesse chiamate e stessi token stimati della baseline 0."""
    baseline = json.loads((Path(__file__).parents[1] / "docs/fei/baseline_0.json").read_text(encoding="utf-8"))
    ora = misura_tutti(tmp_path)
    assert [r["chiamate"] for r in ora] == [r["chiamate"] for r in baseline]
    assert [r["token_per_chiamata"] for r in ora] == [r["token_per_chiamata"] for r in baseline]  # stessi prompt


def test_date_in_inglese_e_in_forme_diverse_non_sono_fuori_tema() -> None:
    for scritta in ("March 15, 2024", "15th March 2024", "1st January 2024", "31 Dec 2024", "1° gennaio 2024", "1º gennaio 2024", "15/03/2024"):
        frase = f"The agreement expires on {scritta}."
        r = _rivedi(CampoContratto.DATA_SCADENZA, "2024-03-15", frase, (frase, FUORI_TEMA))
        assert "citazione_non_pertinente" not in r.segnalazioni, scritta


def test_incoerenza_risolta_riporta_il_flag_di_revisione(tmp_path: Path) -> None:
    contratti = genera(tmp_path / "contratti")
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo("Cliente Prova"))
    guida.aggiungi_documenti(contratti[1])
    guida.analizza(EmbedderFinto(), LlmRegole(), config_ricerca=CONFIG_GUIDA)
    voce = next(v for v in guida.caso.voci if v.campo == "data_scadenza")
    prima = voce.richiede_revisione
    guida.correggi("data_decorrenza", "2999-01-01")
    assert voce.richiede_revisione
    guida.correggi("data_decorrenza", "2000-01-01")
    assert not voce.motivi_revisione or voce.richiede_revisione == prima
    assert voce.richiede_revisione == prima  # nessuna revisione "fantasma" dopo che l'incoerenza è sparita


def test_si_e_yes_valgono_come_si_nelle_regole_di_valore() -> None:
    assert _nomi({"funzione_critica_importante": "Yes", "valutazione_criticita_importanza": "no"}) == ["criticita_si_ma_valutazione_no"]
