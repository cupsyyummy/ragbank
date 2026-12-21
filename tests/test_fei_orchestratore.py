"""Test di una prova completa sui contratti sintetici, con embedder e modello finti."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from core.config import CONFIG, Modalita
from fei_agent.config import CONFIG_FEI
from fei_agent.campi import DEFINIZIONI, catalogo_cloud
from fei_agent.orchestratore import RichiestaCaso, analizza_caso, costo_in_valuta
from fei_agent.schemi import CampoCloud, EsitoCaso, Stato
from fei_agent.valutazione import valuta
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import casi, genera
from tests.llm_finto import LlmRegole

# L'embedder finto non è Granite: tau a -1 lascia passare tutto, la soglia reale si tara in locale
CONFIG_PROVA = {
    **CONFIG,
    Modalita.FORM: replace(CONFIG[Modalita.FORM], tau=-1.0),
    Modalita.DOMANDA: replace(CONFIG[Modalita.DOMANDA], tau=-1.0),
}


@pytest.fixture(scope="module")
def esiti(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, EsitoCaso], Path]:
    cartella = tmp_path_factory.mktemp("fei_orch")
    file = genera(cartella)
    risultati = {
        str(c.numero): analizza_caso(
            RichiestaCaso(c.numero, c.etichetta, tuple(file[c.numero])), EmbedderFinto(), LlmRegole(),
            config_ricerca=CONFIG_PROVA,
        )
        for c in casi()
    }
    return risultati, cartella


def test_tutti_i_valori_attesi_ritrovati(esiti: tuple[dict[str, EsitoCaso], Path]) -> None:
    risultati, cartella = esiti
    gold = json.loads((cartella / "gold.json").read_text(encoding="utf-8"))
    riepilogo = valuta(risultati, gold)
    assert riepilogo.campi == 45 and riepilogo.corretti == 45, riepilogo.testo()
    assert riepilogo.errori_gravi == 0


def test_campi_assenti_sono_non_trovato_mai_no(esiti: tuple[dict[str, EsitoCaso], Path]) -> None:
    caso = {r.campo: r for r in esiti[0]["7"].campi}
    assert caso[CampoCloud.SENSITIVE_DATA_TRANSFER].valore_form == "non trovato"
    assert caso[CampoCloud.SENSITIVE_DATA_TRANSFER].stato is Stato.NON_TROVATO
    assert caso[CampoCloud.CLOUD_SERVICE_MODELS].valore == "SaaS"


def test_fonti_in_conflitto_con_citazioni(esiti: tuple[dict[str, EsitoCaso], Path]) -> None:
    luoghi = {r.campo: r for r in esiti[0]["8"].campi}[CampoCloud.DATA_LOCATIONS]
    assert luoghi.stato is Stato.CONFLITTO
    assert {a.valore for a in luoghi.alternative} == {"Italia", "Irlanda"}
    assert all(a.citazioni for a in luoghi.alternative)


def test_ogni_valore_ha_citazione_con_posizione(esiti: tuple[dict[str, EsitoCaso], Path]) -> None:
    for esito in esiti[0].values():
        for r in esito.campi:
            if r.stato in (Stato.FATTO, Stato.INFERENZA):
                assert r.citazioni
                assert all(c.posizione.startswith(("pag. ", "par. ")) and c.documento for c in r.citazioni)


def test_esito_e_bozza_con_case_id_e_costi(esiti: tuple[dict[str, EsitoCaso], Path]) -> None:
    esito = esiti[0]["3"]
    assert (esito.stato_documento, esito.case_id, esito.etichetta) == ("BOZZA", "FEI-0003", "Cliente Gamma")
    assert esito.costi.ricerche == 1 and 0 < esito.costi.chiamate <= len(DEFINIZIONI)
    assert esito.costi.token_ingresso > 0
    assert costo_in_valuta(esito.costi) == 0.0  # listino non impostato


def test_nessuna_perdita_tra_casi(tmp_path: Path) -> None:
    """Il modello del caso B non vede mai testo del caso A, nemmeno se A è stato analizzato prima."""
    file = genera(tmp_path)
    a, b = LlmRegole(), LlmRegole()
    analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), a, config_ricerca=CONFIG_PROVA)
    analizza_caso(RichiestaCaso(2, "Cliente Beta", tuple(file[2])), EmbedderFinto(), b, config_ricerca=CONFIG_PROVA)
    assert any("Cliente Alfa" in p for p in a.prompt) and not any("Cliente Alfa" in p for p in b.prompt)
    assert any("Cliente Beta" in p for p in b.prompt) and not any("Cliente Beta" in p for p in a.prompt)


def test_ripetibile(tmp_path: Path) -> None:
    file = genera(tmp_path)
    r = lambda: analizza_caso(  # noqa: E731
        RichiestaCaso(5, "Cliente Epsilon", tuple(file[5])), EmbedderFinto(), LlmRegole(), config_ricerca=CONFIG_PROVA
    )
    assert r().campi == r().campi


def test_query_dei_campi_sono_ufficiali_per_il_catalogo(esiti: tuple[dict[str, EsitoCaso], Path]) -> None:
    # il catalogo è costruito dalle stesse query inviate: nessun avviso "query non ufficiali"
    assert all("QUERY" not in a.upper() for e in esiti[0].values() for a in e.avvisi)
    assert {f.nome for f in catalogo_cloud().famiglie} == {c.value for c in CampoCloud}


# ---------------------------------------------------------------- recupero agentico

CLASSICO_VUOTO = {
    **CONFIG_PROVA,
    Modalita.FORM: replace(CONFIG[Modalita.FORM], tau=-1.0, k_denso=0, k_bm25=0, delta_k_tipo_atteso=0),
    Modalita.DOMANDA: replace(CONFIG[Modalita.DOMANDA], tau=-1.0),
}


def test_senza_agentico_nessuna_ricerca_aggiuntiva(tmp_path: Path) -> None:
    file = genera(tmp_path)
    esito = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), LlmRegole(),
                          config_ricerca=CONFIG_PROVA)
    assert esito.costi.ricerche_agentiche == 0 and esito.esito_classico is None


def test_agentico_non_parte_se_il_classico_ha_trovato_tutto(tmp_path: Path) -> None:
    file = genera(tmp_path)
    llm = LlmRegole()
    esito = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), llm,
                          config_ricerca=CONFIG_PROVA, agentico=True)
    assert esito.costi.ricerche_agentiche == 0
    assert not any("PROPONI_QUERY" in p for p in llm.prompt)  # nessun costo in più
    assert esito.campi == esito.esito_classico.campi  # type: ignore[union-attr]


def test_agentico_recupera_i_campi_che_il_classico_non_trova(tmp_path: Path) -> None:
    file = genera(tmp_path)
    gold = json.loads((tmp_path / "gold.json").read_text(encoding="utf-8"))
    esito = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), LlmRegole(),
                          config_ricerca=CLASSICO_VUOTO, agentico=True)
    classico = esito.esito_classico
    assert classico is not None and all(r.stato is Stato.NON_TROVATO for r in classico.campi)
    assert classico.costi.chiamate == 0 and classico.costi.ricerche_agentiche == 0  # copia presa prima
    assert valuta({"1": esito}, {"1": gold["1"]}).corretti == 5
    assert 0 < esito.costi.ricerche_agentiche <= 10
    assert all("recuperato_con_agentico" in r.segnalazioni for r in esito.campi)


def test_tetto_delle_ricerche_agentiche(tmp_path: Path) -> None:
    file = genera(tmp_path)
    cfg = replace(CONFIG_FEI, max_ricerche_agentiche=2)
    esito = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), LlmRegole(), cfg,
                          CLASSICO_VUOTO, agentico=True)
    assert esito.costi.ricerche_agentiche == 2
    assert sum(r.stato is not Stato.NON_TROVATO for r in esito.campi) <= 2


def test_agentico_non_inventa_campi_assenti(tmp_path: Path) -> None:
    file = genera(tmp_path)
    gold = json.loads((tmp_path / "gold.json").read_text(encoding="utf-8"))
    esito = analizza_caso(RichiestaCaso(7, "Cliente Eta", tuple(file[7])), EmbedderFinto(), LlmRegole(),
                          config_ricerca=CLASSICO_VUOTO, agentico=True)
    riepilogo = valuta({"7": esito}, {"7": gold["7"]})
    assert riepilogo.errori_gravi == 0 and riepilogo.corretti == 5
    assert esito.costi.ricerche_agentiche <= CONFIG_FEI.max_ricerche_agentiche


class LlmContaEstrazioni(LlmRegole):
    """Come LlmRegole, ma conta le chiamate di estrazione e può proporre query fisse o rotte."""

    def __init__(self, query: str | None = "ricerca nuova") -> None:
        super().__init__()
        self.query = query
        self.estrazioni = 0
        self.proposte = 0

    def genera_json(self, istruzioni: str, contenuto: str):  # type: ignore[no-untyped-def]
        from fei_agent.llm import RispostaLLM

        if "COMPITO: PROPONI_QUERY" in contenuto:
            self.proposte += 1
            testo = "non è json" if self.query is None else json.dumps({"query": self.query})
            return RispostaLLM(testo, 10, 5)
        self.estrazioni += 1
        return super().genera_json(istruzioni, contenuto)


def test_tetto_per_campo(tmp_path: Path) -> None:
    file = genera(tmp_path)
    llm = LlmContaEstrazioni(query=None)  # query sempre rotte: nessuna ricerca
    esito = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), llm,
                          config_ricerca=CLASSICO_VUOTO, agentico=True)
    assert esito.costi.ricerche_agentiche == 0 and llm.proposte == 5 and llm.estrazioni == 0
    assert all(r.stato is Stato.NON_TROVATO for r in esito.campi)


def test_nessun_chunk_nuovo_nessuna_estrazione(tmp_path: Path) -> None:
    """Se la ricerca aggiuntiva restituisce solo chunk già visti, non si paga un'altra estrazione."""
    file = genera(tmp_path)
    llm = LlmContaEstrazioni()
    # Classico con tutto e agentico forzato a cercare: i campi già trovati non vengono ricercati
    esito = analizza_caso(RichiestaCaso(7, "Cliente Eta", tuple(file[7])), EmbedderFinto(), llm,
                          config_ricerca=CONFIG_PROVA, agentico=True)
    # Caso 7: 4 campi assenti; il classico ha già mostrato tutti i chunk, quindi nessun chunk nuovo
    assert esito.costi.ricerche_agentiche > 0
    estrazioni_classiche = esito.esito_classico.costi.chiamate  # type: ignore[union-attr]
    assert llm.estrazioni == estrazioni_classiche  # nessuna estrazione aggiuntiva


def test_massimo_due_ricerche_per_campo(tmp_path: Path) -> None:
    file = genera(tmp_path)
    llm = LlmContaEstrazioni()
    esito = analizza_caso(RichiestaCaso(7, "Cliente Eta", tuple(file[7])), EmbedderFinto(), llm,
                          config_ricerca=CONFIG_PROVA, agentico=True)
    assert esito.costi.ricerche_agentiche <= 4 * CONFIG_FEI.max_ricerche_per_campo


def test_classico_invariato_dopo_il_recupero(tmp_path: Path) -> None:
    file = genera(tmp_path)
    classico = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), LlmRegole(),
                             config_ricerca=CLASSICO_VUOTO)
    agentico = analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), LlmRegole(),
                             config_ricerca=CLASSICO_VUOTO, agentico=True)
    assert agentico.esito_classico.campi == classico.campi  # type: ignore[union-attr]
    assert agentico.esito_classico.costi == classico.costi  # type: ignore[union-attr]


def test_nessuna_perdita_tra_casi_in_modalita_agentica(tmp_path: Path) -> None:
    file = genera(tmp_path)
    a, b = LlmRegole(), LlmRegole()
    analizza_caso(RichiestaCaso(1, "Cliente Alfa", tuple(file[1])), EmbedderFinto(), a,
                  config_ricerca=CLASSICO_VUOTO, agentico=True)
    analizza_caso(RichiestaCaso(2, "Cliente Beta", tuple(file[2])), EmbedderFinto(), b,
                  config_ricerca=CLASSICO_VUOTO, agentico=True)
    assert not any("Cliente Alfa" in p for p in b.prompt) and not any("Cliente Beta" in p for p in a.prompt)


def test_query_ripetuta_non_costa_una_ricerca(tmp_path: Path) -> None:
    file = genera(tmp_path)
    from fei_agent.campi import DEFINIZIONI

    llm = LlmContaEstrazioni(query=DEFINIZIONI[0].query[0])  # identica a una query classica
    esito = analizza_caso(RichiestaCaso(7, "Cliente Eta", tuple(file[7])), EmbedderFinto(), llm,
                          config_ricerca=CLASSICO_VUOTO, agentico=True)
    assert esito.costi.ricerche_agentiche < llm.proposte  # le query ripetute si scartano


# ---------------------------------------------------------------- tutte le famiglie

@pytest.fixture(scope="module")
def esiti_tutte(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, EsitoCaso], dict]:
    from fei_agent.campi import DEFINIZIONI_TUTTE

    cartella = tmp_path_factory.mktemp("fei_tutte")
    file = genera(cartella)
    risultati = {
        str(c.numero): analizza_caso(
            RichiestaCaso(c.numero, c.etichetta, tuple(file[c.numero])), EmbedderFinto(), LlmRegole(),
            config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE,
        )
        for c in casi()
    }
    return risultati, json.loads((cartella / "gold.json").read_text(encoding="utf-8"))


def test_tutte_le_famiglie_ritrovate(esiti_tutte: tuple[dict[str, EsitoCaso], dict]) -> None:
    risultati, gold = esiti_tutte
    riepilogo = valuta(risultati, gold)
    assert riepilogo.campi == 9 * 86 and riepilogo.corretti == riepilogo.campi, riepilogo.testo()
    assert riepilogo.errori_gravi == 0


def test_criticita_e_contatti_assenti_o_in_conflitto(esiti_tutte: tuple[dict[str, EsitoCaso], dict]) -> None:
    caso7 = {r.campo.value: r for r in esiti_tutte[0]["7"].campi}
    assert all(caso7[c].stato is Stato.NON_TROVATO for c in ("funzione_critica_importante", "time_critical", "telefono", "risk_rating"))
    data = {r.campo.value: r for r in esiti_tutte[0]["8"].campi}["data_valutazione_criticita"]
    assert data.stato is Stato.CONFLITTO and {a.valore for a in data.alternative} == {"14/03/2026", "20/05/2026"}


def test_si_no_di_criticita_non_sono_mai_dedotti(esiti_tutte: tuple[dict[str, EsitoCaso], dict]) -> None:
    for esito in esiti_tutte[0].values():
        for r in esito.campi:
            if r.campo.value in ("funzione_critica_importante", "time_critical") and r.stato is not Stato.NON_TROVATO:
                assert r.stato is Stato.FATTO and r.valore in ("sì", "no") and r.citazioni


def test_parallelo_uguale_alla_sequenza(tmp_path: Path) -> None:
    """Le chiamate in parallelo non cambiano campi, ordine né costi rispetto alla sequenza."""
    file = genera(tmp_path)
    richiesta = RichiestaCaso(3, "Cliente Gamma", tuple(file[3]))

    def esegui(parallele: int) -> EsitoCaso:
        return analizza_caso(
            richiesta, EmbedderFinto(), LlmRegole(), replace(CONFIG_FEI, chiamate_parallele=parallele),
            config_ricerca=CONFIG_PROVA,
        )

    sequenza, parallelo = esegui(1), esegui(8)
    assert sequenza.campi == parallelo.campi
    assert sequenza.costi == parallelo.costi


def test_tau_fei_non_tocca_il_rag() -> None:
    """La tau dell'agente FEI sta in ConfigFEI: la configurazione di ragbank resta invariata."""
    from fei_agent.orchestratore import config_ricerca_fei

    tau_rag = CONFIG[Modalita.FORM].tau
    assert config_ricerca_fei(replace(CONFIG_FEI, tau_form=0.81))[Modalita.FORM].tau == 0.81
    assert config_ricerca_fei(replace(CONFIG_FEI, tau_form=None))[Modalita.FORM].tau == tau_rag
    assert CONFIG[Modalita.FORM].tau == tau_rag


def test_agentico_non_insiste_se_il_servizio_e_giu(tmp_path: Path) -> None:
    """Con errori del servizio la fase agentica non spreca altre chiamate (prova del 16/12, quota del piano gratuito)."""
    class LlmGiu:
        nome_modello = "giu"

        def __init__(self) -> None:
            self.chiamate = 0

        def genera_json(self, istruzioni: str, contenuto: str):  # type: ignore[no-untyped-def]
            self.chiamate += 1
            raise RuntimeError("429")

    file = genera(tmp_path)[1]
    richiesta = RichiestaCaso(1, "Cliente", tuple(file))
    classico, agentico = LlmGiu(), LlmGiu()
    analizza_caso(richiesta, EmbedderFinto(), classico, config_ricerca=CONFIG_PROVA)
    esito = analizza_caso(richiesta, EmbedderFinto(), agentico, config_ricerca=CONFIG_PROVA, agentico=True)
    assert agentico.chiamate == classico.chiamate and esito.costi.ricerche_agentiche == 0
