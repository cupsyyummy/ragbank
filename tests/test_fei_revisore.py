"""Test del revisore e dell'agente di estrazione, con risposte decise dal test."""

from fei_agent.agenti import estrai_campo
from fei_agent.campi import definizione
from fei_agent.config import CONFIG_FEI
from fei_agent.revisore import prepara_chunk, rivedi_campo
from fei_agent.schemi import (
    AlternativaLLM,
    CampoCloud,
    CitazioneLLM,
    Costi,
    RispostaCampoLLM,
    Stato,
)
from core.schemi import ChunkTrovato
from tests.llm_finto import LlmScriptato

DOC = "contratto.pdf"
TESTO = "Il servizio è erogato come SaaS.\n[pag. 2] I dati sono conservati in Italia e in Irlanda."


def chunk() -> list[ChunkTrovato]:
    return [ChunkTrovato(chunk_id="c1", documentName=DOC, pageIds=["D_P1", "D_P2"], pagine=[1, 2],
                         sezione="", percorso="", gruppi=["g"], trovato_da=[], coseno=0.9, testo=TESTO)]


def etichetta(nome: str, pagina: int, estratto: str) -> str:
    return f"pag. {pagina}"


def rivedi(risposta: RispostaCampoLLM, campo: CampoCloud = CampoCloud.DATA_LOCATIONS):
    return rivedi_campo(campo, risposta, chunk(), etichetta)


def cit(estratto: str) -> CitazioneLLM:
    return CitazioneLLM(documento=DOC, estratto=estratto)


def test_citazione_valida_con_pagina_dopo_il_marcatore() -> None:
    r = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="Italia; Irlanda",
                                citazioni=[cit("I dati sono conservati in Italia e in Irlanda.")]))
    assert r.stato is Stato.FATTO and r.citazioni[0].posizione == "pag. 2"
    r1 = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="SaaS", citazioni=[cit("erogato   come SAAS")]))
    assert r1.stato is Stato.FATTO and r1.citazioni[0].posizione == "pag. 1"  # spazi e maiuscole tollerati


def test_estratto_a_cavallo_di_pagina_si_ritrova() -> None:
    r = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="x", citazioni=[cit("come SaaS. I dati sono conservati")]))
    assert r.stato is Stato.FATTO


def test_senza_citazione_verificata_diventa_non_trovato() -> None:
    r = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="Francia", citazioni=[cit("I dati stanno in Francia, certo.")]))
    assert r.stato is Stato.NON_TROVATO and r.valore is None
    assert "senza_citazione_verificata" in r.segnalazioni
    r2 = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="Italia"))
    assert r2.stato is Stato.NON_TROVATO


def test_citazione_di_un_altro_documento_non_vale() -> None:
    sbagliata = CitazioneLLM(documento="altro.pdf", estratto="I dati sono conservati in Italia e in Irlanda.")
    assert rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="x", citazioni=[sbagliata])).stato is Stato.NON_TROVATO


def test_estratto_troppo_corto_non_vale() -> None:
    assert rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="x", citazioni=[cit("dati")])).stato is Stato.NON_TROVATO


def test_assenza_mai_scritta_come_valore() -> None:
    for valore in ("non applicabile", "N/A", "nessuno", "-"):
        r = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore=valore, citazioni=[cit("erogato come SaaS")]))
        assert r.stato is Stato.NON_TROVATO and "assenza_scritta_come_valore" in r.segnalazioni
    r = rivedi(RispostaCampoLLM(stato=Stato.NON_TROVATO, valore="no"), CampoCloud.SENSITIVE_DATA_TRANSFER)
    assert r.stato is Stato.NON_TROVATO and r.valore is None and r.valore_form == "non trovato"
    assert "valore_con_stato_non_trovato_scartato" in r.segnalazioni


def test_no_con_citazione_esplicita_resta_no() -> None:
    r = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="no", citazioni=[cit("erogato come SaaS")]),
               CampoCloud.SENSITIVE_DATA_TRANSFER)
    assert r.stato is Stato.FATTO and r.valore == "no"


def test_conflitto_richiede_due_alternative_citate() -> None:
    buone = RispostaCampoLLM(stato=Stato.CONFLITTO, alternative=[
        AlternativaLLM(valore="Italia", citazioni=[cit("erogato come SaaS")]),
        AlternativaLLM(valore="Irlanda", citazioni=[cit("conservati in Italia e in Irlanda")]),
    ])
    r = rivedi(buone)
    assert r.stato is Stato.CONFLITTO and r.valore_form == "Italia | Irlanda"
    una = RispostaCampoLLM(stato=Stato.CONFLITTO, alternative=[
        AlternativaLLM(valore="Italia", citazioni=[cit("erogato come SaaS")]),
        AlternativaLLM(valore="Irlanda", citazioni=[cit("frase inventata dal modello")]),
    ])
    r1 = rivedi(una)  # una sola alternativa regge: resta il valore citato, con segnalazione
    assert r1.stato is Stato.INFERENZA and r1.valore == "Italia" and "conflitto_ridotto_a_una_alternativa" in r1.segnalazioni
    doppia = RispostaCampoLLM(stato=Stato.CONFLITTO, alternative=[
        AlternativaLLM(valore="Italia", citazioni=[cit("erogato come SaaS")]),
        AlternativaLLM(valore="italia", citazioni=[cit("conservati in Italia e in Irlanda")]),
    ])
    assert rivedi(doppia).stato is Stato.INFERENZA  # stesso valore due volte non è un conflitto


def test_linguaggio_di_conformita_tolto_e_segnalato() -> None:
    r = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="SaaS", citazioni=[cit("erogato come SaaS")],
                                note="Il servizio è conforme alla normativa DORA e approvato."))
    assert r.note is None and "linguaggio_di_conformita_nelle_note" in r.segnalazioni
    r2 = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="SaaS", citazioni=[cit("erogato come SaaS")], note="Citato all'art. 2."))
    assert r2.note == "Citato all'art. 2."


def test_marcatori_di_pagina_tolti_dal_testo_confrontato() -> None:
    assert "[pag." not in prepara_chunk(chunk())[0].testo


# ---------------------------------------------------------------- agente


def test_senza_passaggi_nessuna_chiamata_al_modello() -> None:
    llm, costi = LlmScriptato({"stato": "fatto", "valore": "x"}), Costi()
    agente = estrai_campo(definizione(CampoCloud.DATA_LOCATIONS), [], {}, llm, costi)
    assert llm.chiamate == 0 and costi.chiamate == 0
    assert agente.risposta.stato is Stato.NON_TROVATO


def test_json_non_valido_secondo_tentativo_poi_non_trovato() -> None:
    costi = Costi()
    llm = LlmScriptato("non è json", {"stato": "non_trovato"})
    agente = estrai_campo(definizione(CampoCloud.DATA_LOCATIONS), chunk(), {}, llm, costi)
    assert llm.chiamate == 2 and agente.risposta.stato is Stato.NON_TROVATO
    assert agente.segnalazioni == ("risposta_llm_non_valida",)
    llm2 = LlmScriptato("```json\n{\"stato\": \"sbagliato\"}\n```")
    agente2 = estrai_campo(definizione(CampoCloud.DATA_LOCATIONS), chunk(), {}, llm2, Costi())
    assert llm2.chiamate == CONFIG_FEI.tentativi_llm and agente2.risposta.stato is Stato.NON_TROVATO


def test_json_in_blocco_di_codice_letto_e_token_contati() -> None:
    costi = Costi()
    llm = LlmScriptato("```json\n{\"stato\": \"non_trovato\", \"valore\": null}\n```")
    agente = estrai_campo(definizione(CampoCloud.DATA_LOCATIONS), chunk(), {}, llm, costi)
    assert agente.risposta.stato is Stato.NON_TROVATO and not agente.segnalazioni
    assert (costi.token_ingresso, costi.token_uscita, costi.chiamate) == (100, 20, 1)


def test_no_in_un_campo_sino_richiede_affermazione_esplicita() -> None:
    from fei_agent.schemi import CampoClausola

    r = rivedi(RispostaCampoLLM(stato=Stato.INFERENZA, valore="no", citazioni=[cit("erogato come SaaS")]),
               CampoClausola.SLA_DEFINITI)
    assert r.stato is Stato.NON_TROVATO and "no_senza_affermazione_esplicita" in r.segnalazioni


def test_trasferimento_dati_mai_dedotto_ne_si_ne_no() -> None:
    """Prova del 16/12: "sì" dedotto da "in ambito cloud" era sbagliato; serve una dichiarazione esplicita."""
    for valore in ("sì", "no"):
        r = rivedi(RispostaCampoLLM(stato=Stato.INFERENZA, valore=valore, citazioni=[cit("erogato come SaaS")]),
                   CampoCloud.SENSITIVE_DATA_TRANSFER)
        assert r.stato is Stato.NON_TROVATO and "sino_senza_affermazione_esplicita" in r.segnalazioni
    esplicito = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="sì", citazioni=[cit("erogato come SaaS")]),
                       CampoCloud.SENSITIVE_DATA_TRANSFER)
    assert esplicito.stato is Stato.FATTO


def test_valutazione_ict_citazione_fuori_tema_resta_segnalata() -> None:
    """Decisione del 17/12: la citazione che non parla di ICT NON scarta il valore: resta, "da rivedere", mai sicurezza alta."""
    from fei_agent.schemi import CampoValutazione

    lontana = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="sì", citazioni=[cit("erogato come SaaS")], confidenza="alta"),
                     CampoValutazione.ICT)
    assert lontana.stato is Stato.FATTO and lontana.valore == "sì" and lontana.citazioni
    assert "citazione_non_pertinente" in lontana.segnalazioni
    assert lontana.richiede_revisione and lontana.confidenza != "alta"
    assert any("citazione_non_pertinente" in m for m in lontana.motivi_revisione)


def test_estratto_breve_scartato_con_soglia_in_config() -> None:
    from dataclasses import replace

    risposta = RispostaCampoLLM(stato=Stato.FATTO, valore="SaaS", citazioni=[cit("come SaaS")])
    assert rivedi_campo(CampoCloud.CLOUD_SERVICE_MODELS, risposta, chunk(), etichetta,
                        cfg=replace(CONFIG_FEI, lunghezza_min_estratto=20)).stato is Stato.NON_TROVATO
    assert rivedi(risposta).stato is Stato.FATTO


def test_no_dedotto_non_vale_per_nessun_campo_si_no() -> None:
    from fei_agent.schemi import CampoCriticita

    for campo in (CampoCriticita.FUNZIONE_CRITICA_IMPORTANTE, CampoCriticita.TIME_CRITICAL):
        r = rivedi(RispostaCampoLLM(stato=Stato.INFERENZA, valore="no", citazioni=[cit("erogato come SaaS")]), campo)
        assert r.stato is Stato.NON_TROVATO and "sino_senza_affermazione_esplicita" in r.segnalazioni
        ok = rivedi(RispostaCampoLLM(stato=Stato.FATTO, valore="no", citazioni=[cit("erogato come SaaS")]), campo)
        assert ok.stato is Stato.FATTO and ok.valore == "no"


def test_si_no_di_criticita_solo_se_dichiarati() -> None:
    from fei_agent.schemi import CampoCriticita

    r = rivedi(RispostaCampoLLM(stato=Stato.INFERENZA, valore="sì", citazioni=[cit("erogato come SaaS")]),
               CampoCriticita.FUNZIONE_CRITICA_IMPORTANTE)
    assert r.stato is Stato.NON_TROVATO and "sino_senza_affermazione_esplicita" in r.segnalazioni


def test_errore_del_servizio_una_sola_chiamata_e_segnalato() -> None:
    """Un errore del servizio non si ritenta qui (lo fa ModelloConPause) e non è un "non trovato" vero."""
    class LlmGiu:
        nome_modello = "giu"
        chiamate = 0

        def genera_json(self, istruzioni: str, contenuto: str):  # type: ignore[no-untyped-def]
            self.chiamate += 1
            raise RuntimeError("503")

    llm = LlmGiu()
    agente = estrai_campo(definizione(CampoCloud.DATA_LOCATIONS), chunk(), {}, llm, Costi())
    assert llm.chiamate == 1 and agente.segnalazioni == ("errore_llm_RuntimeError",)


def test_alternative_fuori_tema_per_ict_restano_segnalate() -> None:
    from fei_agent.schemi import AlternativaLLM, CampoValutazione

    risposta = RispostaCampoLLM(stato=Stato.CONFLITTO, alternative=[
        AlternativaLLM(valore="sì", citazioni=[cit("erogato come SaaS")]),
        AlternativaLLM(valore="no", citazioni=[cit("erogato come SaaS")]),
    ])
    r = rivedi_campo(CampoValutazione.ICT, risposta, chunk(), etichetta)
    assert r.stato is Stato.CONFLITTO and len(r.alternative) == 2  # le alternative restano: decide l'analista
    assert "citazione_non_pertinente" in r.segnalazioni and r.confidenza == "bassa"
    assert any("citazione_non_pertinente" in m for m in r.motivi_revisione)
