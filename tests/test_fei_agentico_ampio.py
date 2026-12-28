"""Test del recupero agentico ampio: strumenti, budget, citazioni, determinismo. Modello e embedder finti."""

import json
import re
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from fei_agent.agentico_ampio import _calcola, somma_periodo
from fei_agent.caricamento import carica_caso
from fei_agent.config import CONFIG_FEI
from fei_agent.llm import RispostaLLM
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.schemi import CampoCloud, RisultatoCampo, Stato
from fei_agent.valutazione import valuta
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.llm_finto import LlmRegole
from tests.test_fei_orchestratore import CLASSICO_VUOTO

CFG_AMPIO = replace(CONFIG_FEI, modo_agentico="ampio")


class LlmAmpio:
    """Giro 1: cerca. Dai giri dopo: conclude con le regole di `LlmRegole` sui passaggi visti."""

    nome_modello = "ampio-finto"

    def __init__(self, prima_azione: dict[str, object] | None = None) -> None:
        self.regole = LlmRegole()
        self.prompt: list[str] = []
        self.prima = prima_azione or {"azione": "cerca", "query": "paese servizio localizzazione dati modello cloud"}

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        self.prompt.append(contenuto)
        if "COMPITO: AGENTICO_AMPIO" not in contenuto:
            return self.regole.genera_json(istruzioni, contenuto)
        if "GIRO: 1/" in contenuto:
            return RispostaLLM(json.dumps(self.prima), 50, 10)
        interno = self.regole.genera_json(istruzioni, contenuto.replace("COMPITO: AGENTICO_AMPIO", "COMPITO: GRUPPO"))
        testo = json.loads(interno.testo)
        if "campi" not in testo:  # unità di un solo campo
            nome = re.search(r"^CAMPO: (\w+)$", contenuto, re.M).group(1)  # type: ignore[union-attr]
            testo = {"campi": {nome: testo}}
        return RispostaLLM(json.dumps({"azione": "concludi", **testo}), interno.token_ingresso, interno.token_uscita)


class LlmScript:
    """Risposte decise dal test, una per chiamata; dopo l'ultima ripete l'ultima."""

    nome_modello = "script"

    def __init__(self, *azioni: dict[str, object]) -> None:
        self.azioni = list(azioni)
        self.prompt: list[str] = []

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        self.prompt.append(contenuto)
        azione = self.azioni[min(len(self.prompt) - 1, len(self.azioni) - 1)]
        return RispostaLLM(json.dumps(azione), 100, 20)


@pytest.fixture(scope="module")
def file_casi(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[int, list[Path]], Path]:
    cartella = tmp_path_factory.mktemp("fei_ampio")
    return genera(cartella), cartella


def _caso(file_casi, numero: int, llm, cfg=CFG_AMPIO, definizioni=None):  # type: ignore[no-untyped-def]
    argomenti = {"definizioni": definizioni} if definizioni else {}
    return analizza_caso(RichiestaCaso(numero, "Cliente", tuple(file_casi[0][numero])), EmbedderFinto(), llm, cfg,
                         CLASSICO_VUOTO, agentico=True, **argomenti)


# ---------------------------------------------------------------- strumento di calcolo

def test_somma_periodo_porta_il_giorno_a_fine_mese() -> None:
    assert somma_periodo(date(2026, 1, 31), 0, 1) == date(2026, 2, 28)
    assert somma_periodo(date(2024, 1, 31), 0, 1) == date(2024, 2, 29)


def test_somma_periodo_mesi_e_giorni_negativi_e_cambio_anno() -> None:
    assert somma_periodo(date(2026, 11, 15), 0, 3) == date(2027, 2, 15)
    assert somma_periodo(date(2026, 1, 10), -15, -1) == date(2025, 11, 25)


def test_calcola_input_non_valido_o_fuori_limiti_non_solleva() -> None:
    assert "NON VALIDO" in _calcola({"data": "ieri"}, CONFIG_FEI)
    assert "RIFIUTATO" in _calcola({"data": "2026-01-01", "mesi": 10**6}, CONFIG_FEI)
    assert "2027-01-01" in _calcola({"data": "2026-01-01", "mesi": 12}, CONFIG_FEI)


# ---------------------------------------------------------------- ciclo

def test_ampio_recupera_i_campi_che_il_classico_non_trova(file_casi) -> None:  # type: ignore[no-untyped-def]
    gold = json.loads((file_casi[1] / "gold.json").read_text(encoding="utf-8"))
    esito = _caso(file_casi, 1, LlmAmpio())
    assert esito.esito_classico is not None and all(r.stato is Stato.NON_TROVATO for r in esito.esito_classico.campi)
    assert valuta({"1": esito}, {"1": gold["1"]}).corretti == 5
    assert all("recuperato_con_agentico" in r.segnalazioni for r in esito.campi)
    assert 0 < esito.costi.ricerche_agentiche and esito.costi.chiamate <= CFG_AMPIO.agentico_chiamate_max_caso


def test_ampio_non_inventa_campi_assenti(file_casi) -> None:  # type: ignore[no-untyped-def]
    gold = json.loads((file_casi[1] / "gold.json").read_text(encoding="utf-8"))
    esito = _caso(file_casi, 7, LlmAmpio())
    riepilogo = valuta({"7": esito}, {"7": gold["7"]})
    assert riepilogo.errori_gravi == 0 and riepilogo.corretti == 5


def test_ampio_e_ripetibile(file_casi) -> None:  # type: ignore[no-untyped-def]
    a, b = _caso(file_casi, 1, LlmAmpio()), _caso(file_casi, 1, LlmAmpio())
    assert a.campi == b.campi and a.costi.chiamate == b.costi.chiamate


def test_budget_del_caso_e_ultimo_giro_solo_concludi(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmScript({"azione": "cerca", "query": "qualsiasi cosa"})
    cfg = replace(CFG_AMPIO, agentico_chiamate_max_caso=2)
    esito = _caso(file_casi, 1, llm, cfg)
    assert esito.costi.chiamate <= 2 and len(llm.prompt) <= 2
    assert "ULTIMO GIRO" in llm.prompt[-1]
    assert all(r.stato is Stato.NON_TROVATO for r in esito.campi)  # nessuna conclusione: nessun valore


def test_giri_per_gruppo_rispettati(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmScript({"azione": "cerca", "query": "sempre nuova"})
    cfg = replace(CFG_AMPIO, agentico_giri_max=2, agentico_chiamate_max_caso=50)
    esito = _caso(file_casi, 1, llm, cfg)
    unita = len(llm.prompt) / 2
    assert unita == int(unita) and all(f"GIRO: {1 + i % 2}/2" in p for i, p in enumerate(llm.prompt))
    assert esito.costi.ricerche_agentiche == unita  # solo il primo giro di ogni unità cerca


def test_query_ripetuta_non_costa_una_ricerca(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmScript({"azione": "cerca", "query": "stessa query"})
    cfg = replace(CFG_AMPIO, agentico_giri_max=3, agentico_chiamate_max_caso=3)
    esito = _caso(file_casi, 1, llm, cfg)
    assert esito.costi.ricerche_agentiche == 1 and "già usata" in llm.prompt[2]


def test_leggi_pagina_e_citazione_verificata(file_casi) -> None:  # type: ignore[no-untyped-def]
    documento = carica_caso(list(file_casi[0][1]))[0]
    pagina = documento.dati["pages"][0]
    estratto = pagina["pageText"].splitlines()[0]
    conclusione = {"azione": "concludi", "campi": {"SERVICE_COUNTRIES": {
        "stato": "fatto", "valore": "Italia", "citazioni": [{"documento": documento.documentName, "estratto": estratto}],
        "confidenza": "alta"}}}
    llm = LlmScript({"azione": "leggi", "documento": documento.documentName.upper(), "pagina": 1}, conclusione)
    esito = _caso(file_casi, 1, llm)
    risultato = next(r for r in esito.campi if r.campo is CampoCloud.SERVICE_COUNTRIES)
    assert risultato.stato is Stato.FATTO and risultato.valore == "Italia"
    assert esito.costi.letture_agentiche == 1 and "pagina aggiunta" in llm.prompt[1]
    assert estratto in llm.prompt[1]  # la pagina letta è nel prompt del giro dopo


def test_citazione_inventata_scartata(file_casi) -> None:  # type: ignore[no-untyped-def]
    conclusione = {"azione": "concludi", "campi": {"SERVICE_COUNTRIES": {
        "stato": "fatto", "valore": "Italia", "citazioni": [{"documento": "inventato.pdf", "estratto": "Frase che nel contratto non c'è."}]}}}
    esito = _caso(file_casi, 1, LlmScript(conclusione))
    risultato = next(r for r in esito.campi if r.campo is CampoCloud.SERVICE_COUNTRIES)
    assert risultato.stato is not Stato.FATTO


def test_azioni_non_valide_non_rompono_il_caso(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmScript({"azione": "cancella_tutto"}, {"azione": "leggi", "documento": "non esiste.pdf", "pagina": "x"},
                    {"azione": "concludi", "campi": {}})
    esito = _caso(file_casi, 1, llm)
    assert all(r.stato is Stato.NON_TROVATO for r in esito.campi)
    assert "AZIONE NON VALIDA" in llm.prompt[1] and "LETTURA NON ESEGUITA" in llm.prompt[2]


def test_json_non_valido_chiude_il_gruppo_senza_giri_a_vuoto(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmScript.__new__(LlmScript)
    llm.nome_modello, llm.prompt, llm.azioni = "x", [], []
    llm.genera_json = lambda i, c: (llm.prompt.append(c), RispostaLLM("non è json", 1, 1))[1]  # type: ignore[method-assign]
    esito = _caso(file_casi, 1, llm)
    assert all(r.stato is Stato.NON_TROVATO for r in esito.campi)
    assert 0 < len(llm.prompt) < 5  # una sola chiamata per unità: il JSON rotto chiude il gruppo


def test_ricerca_per_documento_scelto(file_casi) -> None:  # type: ignore[no-untyped-def]
    documento = carica_caso(list(file_casi[0][1]))[0].documentName
    llm = LlmScript({"azione": "cerca", "query": "paese", "documento": documento}, {"azione": "concludi", "campi": {}})
    esito = _caso(file_casi, 1, llm)
    assert esito.costi.ricerche_agentiche >= 1
    assert "passaggi nuovi" in llm.prompt[1] or "nessun passaggio nuovo" in llm.prompt[1]


def test_senza_modo_ampio_si_usa_la_versione_semplice(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmRegole()
    esito = _caso(file_casi, 1, llm, CONFIG_FEI)
    assert not any("AGENTICO_AMPIO" in p for p in llm.prompt) and esito.costi.ricerche_agentiche > 0


def test_modo_agentico_non_valido_rifiutato() -> None:
    with pytest.raises(ValueError):
        replace(CONFIG_FEI, modo_agentico="boh")


def test_servizio_giu_ferma_le_unita_successive(file_casi) -> None:  # type: ignore[no-untyped-def]
    class Giu:
        nome_modello = "giu"
        chiamate = 0

        def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
            self.chiamate += 1
            raise RuntimeError("503")

    llm = Giu()
    _caso(file_casi, 1, llm)
    assert llm.chiamate == 1


def test_calcolo_resta_nel_prompt_dopo_altre_azioni(file_casi) -> None:  # type: ignore[no-untyped-def]
    llm = LlmScript({"azione": "calcola_data", "data": "2026-01-01", "mesi": 12}, {"azione": "cerca", "query": "rinnovo"},
                    {"azione": "concludi", "campi": {}})
    _caso(file_casi, 1, llm)
    assert "2027-01-01" in llm.prompt[2]


# ---------------------------------------------------------------- campi incerti

def _r(stato: Stato, confidenza: str = "alta") -> "RisultatoCampo":
    return RisultatoCampo(CampoCloud.SERVICE_COUNTRIES, stato, "Italia", confidenza=confidenza)


def test_incerti_da_riprovare_solo_se_abilitato() -> None:
    from fei_agent.agentico_ampio import _da_riprovare

    assert _da_riprovare(_r(Stato.NON_TROVATO, ""), CONFIG_FEI)
    for incerto in (_r(Stato.INFERENZA, "media"), _r(Stato.CONFLITTO, "bassa"), _r(Stato.FATTO, "bassa")):
        assert _da_riprovare(incerto, CONFIG_FEI)
        assert not _da_riprovare(incerto, replace(CONFIG_FEI, agentico_rivede_incerti=False))
    assert not _da_riprovare(_r(Stato.FATTO, "alta"), CONFIG_FEI) and not _da_riprovare(_r(Stato.FATTO, "media"), CONFIG_FEI)


def test_un_incerto_si_sostituisce_solo_con_di_meglio() -> None:
    from fei_agent.agentico_ampio import _migliora

    assert _migliora(_r(Stato.INFERENZA, "media"), _r(Stato.FATTO, "media"), CONFIG_FEI)
    assert _migliora(_r(Stato.FATTO, "bassa"), _r(Stato.FATTO, "media"), CONFIG_FEI)
    assert not _migliora(_r(Stato.FATTO, "bassa"), _r(Stato.INFERENZA, "alta"), CONFIG_FEI)
    assert not _migliora(_r(Stato.FATTO, "media"), _r(Stato.FATTO, "media"), CONFIG_FEI)


def test_il_prompt_mostra_la_risposta_incerta(file_casi) -> None:  # type: ignore[no-untyped-def]
    from fei_agent.agentico_ampio import _precedente

    assert "stato inferenza" in _precedente(_r(Stato.INFERENZA, "media")) and "Italia" in _precedente(_r(Stato.INFERENZA))


def test_giri_modulabili_da_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    from fei_agent.config import ConfigFEI

    monkeypatch.setenv("FEI_AGENTICO_GIRI", "5")
    assert ConfigFEI().agentico_giri_max == 5
