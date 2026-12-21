"""Fase 2: parti, date e preavvisi, campi non nei contratti e cinque valutazioni separate (dati sintetici)."""

import re
from dataclasses import replace
from pathlib import Path

import pytest

from fei_agent.campi import DEFINIZIONI_PARTI, DEFINIZIONI_TUTTE, DEFINIZIONI_VALUTAZIONI, definizione, definizione_per_nome
from fei_agent.esegui_reali import _riga_dettaglio
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.revisore import rivedi_campo
from fei_agent.schemi import CampoClausola, CampoCloud, CampoContratto, CampoInterno, CampoParti, CampoValutazione, CitazioneLLM, RispostaCampoLLM, RisultatoCampo, Stato
from fei_agent.valutazione import equivalenti, normalizza_valore
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import casi, genera
from tests.llm_finto import LlmRegole
from tests.test_fei_orchestratore import CONFIG_PROVA

NON_NEI_CONTRATTI = (
    CampoParti.ENTITA_FIRMATARIA_NON_ELENCATA, CampoParti.ORGANO_DECISIONALE, CampoParti.FORNITORE_LEI,
    CampoParti.FORNITORE_REGISTRAZIONE, CampoParti.FORNITORE_AUTORITA, CampoParti.RELAZIONE_GRUPPO,
    CampoContratto.DATA_PROSSIMO_RINNOVO,
)


@pytest.fixture(scope="module")
def cartella(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[int, list[Path]]]:
    c = tmp_path_factory.mktemp("fei_fase2")
    return c, genera(c)


def _analizza(cartella: tuple[Path, dict[int, list[Path]]], numero: int, llm: LlmRegole | None = None):  # type: ignore[no-untyped-def]
    caso = next(c for c in casi() if c.numero == numero)
    llm = llm or LlmRegole()
    esito = analizza_caso(
        RichiestaCaso(numero, caso.etichetta, tuple(cartella[1][numero])), EmbedderFinto(), llm,
        config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE,
    )
    return esito, {r.campo: r for r in esito.campi}, llm


def test_campi_non_nei_contratti_sempre_non_trovato_senza_modello(cartella) -> None:  # type: ignore[no-untyped-def]
    esito, per_campo, llm = _analizza(cartella, 1)
    for campo in NON_NEI_CONTRATTI:
        r = per_campo[campo]
        assert r.stato is Stato.NON_TROVATO and r.valore_form == "non trovato" and r.richiede_revisione
        assert "non presente nei contratti" in r.motivi_revisione[0]
        assert not any(f"CAMPO: {campo.value}\n" in p for p in llm.prompt), campo  # il modello non è mai interpellato
    assert all(d.non_nei_contratti for d in DEFINIZIONI_PARTI if d.campo in NON_NEI_CONTRATTI)


def test_campi_non_nei_contratti_anche_se_il_testo_li_riporta(tmp_path: Path) -> None:
    """Anche se un contratto citasse un LEI, il campo resta da compilare a mano (indicazione dell'utente)."""
    from tests.fixtures.fei.contratti import _scrivi_word

    percorso = tmp_path / "Contratto.docx"
    _scrivi_word(percorso, ("CONTRATTO", "LEI del fornitore: 815600ABCDEF12345678.", "Il servizio è erogato come SaaS su cloud pubblico."))
    llm = LlmRegole()
    esito = analizza_caso(RichiestaCaso(1, "x", (percorso,)), EmbedderFinto(), llm,
                          config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE)
    assert {r.campo: r for r in esito.campi}[CampoParti.FORNITORE_LEI].stato is Stato.NON_TROVATO
    assert not any("815600" in p and "CAMPO: fornitore_lei" in p for p in llm.prompt)


def test_agentico_non_cerca_i_campi_non_nei_contratti(cartella) -> None:  # type: ignore[no-untyped-def]
    caso = next(c for c in casi() if c.numero == 7)
    llm = LlmRegole()
    esito = analizza_caso(RichiestaCaso(7, caso.etichetta, tuple(cartella[1][7])), EmbedderFinto(), llm,
                          config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE, agentico=True)
    assert not any(re.search(rf"CAMPO: {c.value}\b|DESCRIZIONE: .*{c.value}", p) for p in llm.prompt for c in NON_NEI_CONTRATTI)
    assert {r.campo: r for r in esito.campi}[CampoParti.FORNITORE_LEI].stato is Stato.NON_TROVATO


def test_caso_saas_cloud_si_outsourcing_e_criticita_senza_evidenza(cartella) -> None:  # type: ignore[no-untyped-def]
    _, r, _ = _analizza(cartella, 9)
    cloud = r[CampoValutazione.CLOUD]
    assert cloud.stato is Stato.FATTO and cloud.valore == "sì" and cloud.citazioni
    assert r[CampoValutazione.ICT].valore == "sì"
    for campo in (CampoValutazione.OUTSOURCING, CampoValutazione.CRITICITA_IMPORTANZA, CampoValutazione.APPLICABILITA_NORMATIVA):
        assert r[campo].stato is Stato.NON_TROVATO and r[campo].valore_form == "non trovato", campo  # mai "no" né "non critico"


def test_esternalizzazione_esclusa_solo_se_dichiarata(cartella) -> None:  # type: ignore[no-untyped-def]
    _, r, _ = _analizza(cartella, 5)  # il documento dice esplicitamente "no"
    assert r[CampoValutazione.OUTSOURCING].stato is Stato.FATTO and r[CampoValutazione.OUTSOURCING].valore == "no"


def test_valutazioni_indipendenti_nel_prompt(cartella) -> None:  # type: ignore[no-untyped-def]
    """Ogni valutazione vede solo i propri passaggi: nel suo prompt non compare nessun'altra valutazione né la sua risposta."""
    _, _, llm = _analizza(cartella, 1)
    nomi = [c.value for c in CampoValutazione]
    for nome in nomi:
        prompt = next(p for p in llm.prompt if f"CAMPO: {nome}\n" in p)
        altri = [n for n in nomi if n != nome]
        assert not any(a in prompt for a in altri), nome
        assert "RISPOSTA" not in prompt and "valutazione_" not in prompt.split("PASSAGGI:")[0].replace(f"CAMPO: {nome}", "")


def test_ogni_valutazione_ha_ricerche_proprie() -> None:
    query = [d.query for d in DEFINIZIONI_VALUTAZIONI]
    assert len(set(query)) == len(query) and all(q for q in query)
    assert len(DEFINIZIONI_VALUTAZIONI) == 5


@pytest.mark.parametrize("campo", [CampoValutazione.CRITICITA_IMPORTANZA, CampoValutazione.APPLICABILITA_NORMATIVA])
def test_valutazioni_solo_dichiarate_non_si_deducono(campo: CampoValutazione) -> None:
    """Criticità e normativa: una deduzione non basta (stato inferenza diventa "non trovato")."""
    from tests.test_fei_revisore import chunk

    risposta = RispostaCampoLLM(stato=Stato.INFERENZA, valore="sì" if campo is CampoValutazione.CRITICITA_IMPORTANZA else "DORA",
                                citazioni=[CitazioneLLM(documento="Contratto.docx", estratto="x" * 20)])
    r = rivedi_campo(campo, risposta, chunk(), lambda n, p, e: f"pag. {p}")
    assert r.stato is Stato.NON_TROVATO and r.valore is None
    assert "sino_senza_affermazione_esplicita" in r.segnalazioni


def test_parti_e_date_del_caso_1(cartella) -> None:  # type: ignore[no-untyped-def]
    _, r, _ = _analizza(cartella, 1)
    assert r[CampoParti.FORNITORE_DENOMINAZIONE].valore == "Fornitore Esempio S.r.l."
    assert r[CampoContratto.DATA_STIPULA].valore == "2027-01-11"  # il codice porta le date nel formato del modulo
    assert r[CampoContratto.PREAVVISO_USCITA_ISTITUZIONE_GIORNI].valore == "60"
    assert r[CampoContratto.PREAVVISO_USCITA_FORNITORE_GIORNI].valore == "180"
    assert r[CampoParti.FORNITORE_PAESE_SEDE].valore == "Italia" and r[CampoParti.CAPOGRUPPO_PAESE].valore == "Lussemburgo"
    assert r[CampoContratto.DESCRIZIONE_MODIFICHE_MATERIALI].stato is Stato.NON_TROVATO  # solo se i documenti le riportano


def test_confronto_giorni_e_nomi() -> None:
    campo = CampoContratto.PREAVVISO_USCITA_ISTITUZIONE_GIORNI
    assert equivalenti(campo, "90 giorni", "90") and not equivalenti(campo, "60", "90")
    costo = CampoClausola.COSTO_ANNUO_STIMATO_EUR
    assert equivalenti(costo, "125.000,00 EUR", "125000") and not equivalenti(costo, "125000", "150000")
    opz = CampoClausola.DIRITTI_RECESSO_ISTITUZIONE
    assert equivalenti(opz, "B; A", "a;  b") and not equivalenti(opz, "A", "A; B")
    assert equivalenti(CampoContratto.DATA_STIPULA, "2027-01-11", "11/01/2027")  # formato del modulo: AAAA-MM-GG
    nomi = CampoParti.ENTITA_COPERTE
    assert equivalenti(nomi, "Banca Esempio S.p.A.;  Esempio Leasing S.p.A.", "banca esempio s.p.a.; esempio leasing s.p.a.")
    assert normalizza_valore(nomi, "A S.p.A.; B S.r.l.") == {"a spa", "b srl"}
    assert equivalenti(nomi, "Esempio S.p.A.", "Esempio SpA")


def test_riferimento_interno_e_dato_personale_non_nel_dettaglio() -> None:
    assert definizione(CampoContratto.RIFERIMENTO_INTERNO).dato_personale
    r = RisultatoCampo(CampoContratto.RIFERIMENTO_INTERNO, Stato.FATTO, "ID-P-0001")
    assert "ID-P" not in str(_riga_dettaglio(r))
    assert definizione_per_nome("email").dato_personale  # i contatti restano personali


def test_valutazioni_interne_sempre_non_trovato_senza_modello(cartella) -> None:  # type: ignore[no-untyped-def]
    """Esiti di rischio, due diligence, conflitti di interesse e date di audit non stanno nei contratti."""
    _, r, llm = _analizza(cartella, 1)
    for campo in CampoInterno:
        assert r[campo].stato is Stato.NON_TROVATO and r[campo].valore_form == "non trovato", campo
        assert not any(f"CAMPO: {campo.value}\n" in p for p in llm.prompt), campo
    assert all(definizione(c).non_nei_contratti for c in CampoInterno)


def test_clausole_del_contratto_e_no_solo_se_esplicito(cartella) -> None:  # type: ignore[no-untyped-def]
    _, r1, _ = _analizza(cartella, 1)
    assert r1[CampoClausola.LEGGE_APPLICABILE].valore == "Legge italiana"
    assert r1[CampoClausola.SOSTITUIBILITA_ESITO].valore == "Easy"
    assert r1[CampoClausola.CONTRATTO_STANDARD_FORNITORE].valore == "sì"
    _, r2, _ = _analizza(cartella, 2)  # il contratto dice esplicitamente "no"
    assert r2[CampoClausola.CONTRATTO_STANDARD_FORNITORE].valore == "no" and r2[CampoClausola.CONTRATTO_STANDARD_FORNITORE].stato is Stato.FATTO
    assert r2[CampoClausola.SOSTITUIBILITA_ESITO].stato is Stato.NON_TROVATO  # valutazione: mai dedotta né inventata
    assert r2[CampoClausola.STRATEGIA_USCITA].stato is Stato.NON_TROVATO  # il silenzio non è "no"


def test_sostituibilita_solo_dichiarata() -> None:
    assert definizione(CampoClausola.SOSTITUIBILITA_ESITO).solo_dichiarato


def test_formati_date_giorni_importi() -> None:
    from fei_agent.formati import data_iso, giorni, numero

    assert data_iso("14 marzo 2026") == "2026-03-14" and data_iso("1/2/2027") == "2027-02-01" and data_iso("2027-02-01") == "2027-02-01"
    assert data_iso("dal 01/02/2027 al 31/01/2030") is None and data_iso("domani") is None  # due date o nessuna: da rivedere
    assert giorni("90") == ("90", False) and giorni("3 mesi") == ("90", True) and giorni("2 settimane") == ("14", True)
    assert giorni("tempestivamente") is None
    assert numero("125.000,00 EUR") == "125000" and numero("1,5") == "1.5" and numero("50 000") == "50000" and numero("nessuno") is None
    assert equivalenti(CampoContratto.PREAVVISO_USCITA_ISTITUZIONE_GIORNI, "3 mesi", "90")
    assert not equivalenti(CampoContratto.PREAVVISO_USCITA_ISTITUZIONE_GIORNI, "3 mesi", "3")


def _rivedi(campo, risposta):  # type: ignore[no-untyped-def]
    from tests.test_fei_revisore import chunk

    return rivedi_campo(campo, risposta, chunk(), lambda n, p, e: f"pag. {p}")


def _risposta(valore: str, stato: Stato = Stato.FATTO) -> RispostaCampoLLM:
    return RispostaCampoLLM(stato=stato, valore=valore, citazioni=[CitazioneLLM(documento="contratto.pdf", estratto="erogato   come SAAS")])


def test_revisore_porta_i_valori_nel_formato_del_modulo() -> None:
    d = _rivedi(CampoContratto.DATA_STIPULA, _risposta("14 marzo 2026"))
    assert d.valore == "2026-03-14" and d.stato is Stato.FATTO
    storta = _rivedi(CampoContratto.DATA_STIPULA, _risposta("a fine marzo"))
    assert "formato_non_conforme_al_modulo" in storta.segnalazioni and storta.richiede_revisione
    g = _rivedi(CampoContratto.PREAVVISO_USCITA_FORNITORE_GIORNI, _risposta("6 mesi"))
    assert g.valore == "180" and g.stato is Stato.INFERENZA and "convertito_in_giorni" in g.segnalazioni  # conversione = deduzione
    c = _rivedi(CampoClausola.COSTO_ANNUO_STIMATO_EUR, _risposta("125.000,00 EUR"))
    assert c.valore == "125000"


def test_revisore_segnala_opzioni_fuori_dal_modulo() -> None:
    giusta = _rivedi(CampoClausola.SUBAPPALTO_CONTRATTUALE, _risposta("generally permitted"))
    assert "opzione_fuori_modulo" not in giusta.segnalazioni
    sbagliata = _rivedi(CampoClausola.SUBAPPALTO_CONTRATTUALE, _risposta("consentito"))
    assert "opzione_fuori_modulo" in sbagliata.segnalazioni and sbagliata.richiede_revisione
    multipla = _rivedi(CampoClausola.DIRITTI_RECESSO_ISTITUZIONE,
                       _risposta("Breach of law, regulations or contractual provisions; In case of undue sub-contracting"))
    assert "opzione_fuori_modulo" not in multipla.segnalazioni  # le virgole dentro un'opzione non la spezzano


def test_not_applicable_per_il_cloud_e_ammesso() -> None:
    r = _rivedi(CampoCloud.CLOUD_SERVICE_MODELS, _risposta("Not applicable"))
    assert r.stato is Stato.FATTO and r.valore == "Not applicable"  # opzione del modulo, non un'assenza scritta come valore
    assert _rivedi(CampoCloud.CLOUD_SERVICE_MODELS, _risposta("non applicabile")).stato is Stato.NON_TROVATO


def test_sostituibilita_dedotta_non_vale() -> None:
    r = _rivedi(CampoClausola.SOSTITUIBILITA_ESITO, _risposta("Easy", Stato.INFERENZA))
    assert r.stato is Stato.NON_TROVATO and "sino_senza_affermazione_esplicita" in r.segnalazioni
    assert _rivedi(CampoClausola.SOSTITUIBILITA_ESITO, _risposta("Easy")).valore == "Easy"


# ---------------------------------------------------------------- chiamate raggruppate per famiglia

def test_unita_coprono_ogni_campo_una_volta_sola() -> None:
    from fei_agent.config import CONFIG_FEI
    from fei_agent.orchestratore import _unita_di_estrazione

    unita = _unita_di_estrazione(DEFINIZIONI_TUTTE, CONFIG_FEI)
    nomi = [d.campo.value for u in unita for d in u]
    assert sorted(nomi) == sorted(d.campo.value for d in DEFINIZIONI_TUTTE if not d.non_nei_contratti)
    assert all(len({d.famiglia for d in u}) == 1 for u in unita)  # mai famiglie diverse nella stessa chiamata
    assert all(len(u) <= CONFIG_FEI.campi_per_chiamata_famiglia.get(u[0].famiglia, CONFIG_FEI.campi_per_chiamata) for u in unita)
    assert [u for u in unita if u[0].famiglia == "valutazioni"] == [[d] for d in DEFINIZIONI_VALUTAZIONI]  # una chiamata ciascuna


def test_chiamate_per_caso_molto_meno_dei_campi(cartella) -> None:  # type: ignore[no-untyped-def]
    esito, r, llm = _analizza(cartella, 1)
    assert esito.costi.chiamate <= 13 < len([d for d in DEFINIZIONI_TUTTE if not d.non_nei_contratti])
    assert r[CampoParti.FORNITORE_DENOMINAZIONE].valore == "Fornitore Esempio S.r.l."  # il risultato non cambia


def test_gruppo_con_campo_mancante_o_risposta_non_valida() -> None:
    import json

    from core.schemi import ChunkTrovato
    from fei_agent.agenti import estrai_gruppo
    from fei_agent.config import CONFIG_FEI
    from fei_agent.schemi import Costi
    from tests.llm_finto import LlmScriptato

    defs = [definizione(CampoClausola.LEGGE_APPLICABILE), definizione(CampoClausola.SLA_DEFINITI)]
    chunk = [ChunkTrovato(chunk_id="c1", documentName="d.pdf", pageIds=["P1"], pagine=[1], sezione="", percorso="", gruppi=["g"],
                          trovato_da=[], coseno=0.9, testo="Legge italiana.")]
    parziale = {"campi": {"legge_applicabile": {"stato": "fatto", "valore": "Legge italiana",
                                                "citazioni": [{"documento": "d.pdf", "estratto": "Legge italiana."}]}}}
    costi = Costi()
    senza_ritenti = replace(CONFIG_FEI, ritenti_campi_mancanti=0)
    r = estrai_gruppo(defs, chunk, {}, LlmScriptato(parziale), costi, "gruppo:x", senza_ritenti)
    assert r["legge_applicabile"].risposta.stato is Stato.FATTO
    assert r["sla_definiti"].risposta.stato is Stato.NON_TROVATO and "risposta_llm_non_valida" in r["sla_definiti"].segnalazioni
    assert costi.chiamate == 1  # un solo giro per due campi
    rotta = estrai_gruppo(defs, chunk, {}, LlmScriptato("non è json"), Costi(), "gruppo:x", senza_ritenti)
    assert all(x.risposta.stato is Stato.NON_TROVATO and "risposta_llm_non_valida" in x.segnalazioni for x in rotta.values())
    senza = estrai_gruppo(defs, [], {}, LlmScriptato(json.dumps(parziale)), Costi(), "gruppo:x")
    assert all("nessun_passaggio" in x.segnalazioni for x in senza.values())  # senza passaggi nessuna chiamata


class _LlmRegistra:
    """LlmScriptato che ricorda i contenuti dei prompt."""

    nome_modello = "registra"

    def __init__(self, *risposte: object) -> None:
        from tests.llm_finto import LlmScriptato

        self._interno = LlmScriptato(*risposte)  # type: ignore[arg-type]
        self.contenuti: list[str] = []

    @property
    def chiamate(self) -> int:
        return self._interno.chiamate

    def genera_json(self, istruzioni: str, contenuto: str):  # type: ignore[no-untyped-def]
        self.contenuti.append(contenuto)
        return self._interno.genera_json(istruzioni, contenuto)


def test_campo_mancante_in_un_gruppo_viene_ritentato_da_solo() -> None:
    from core.schemi import ChunkTrovato
    from fei_agent.agenti import estrai_gruppo
    from fei_agent.schemi import Costi
    from tests.llm_finto import LlmScriptato

    defs = [definizione(CampoClausola.LEGGE_APPLICABILE), definizione(CampoClausola.SLA_DEFINITI)]
    chunk = [ChunkTrovato(chunk_id="c1", documentName="d.pdf", pageIds=["P1"], pagine=[1], sezione="", percorso="", gruppi=["g"],
                          trovato_da=[], coseno=0.9, testo="Legge italiana. SLA con penali.")]
    cit = lambda frase: [{"documento": "d.pdf", "estratto": frase}]  # noqa: E731
    primo = {"campi": {"legge_applicabile": {"stato": "fatto", "valore": "Legge italiana", "citazioni": cit("Legge italiana.")}}}
    secondo = {"campi": {"sla_definiti": {"stato": "fatto", "valore": "sì", "citazioni": cit("SLA con penali.")}}}
    llm, costi = _LlmRegistra(primo, secondo), Costi()
    r = estrai_gruppo(defs, chunk, {}, llm, costi, "gruppo:x")
    assert llm.chiamate == 2 and costi.chiamate == 2
    assert "CAMPO: sla_definiti" in llm.contenuti[1] and "CAMPO: legge_applicabile" not in llm.contenuti[1]  # la seconda chiamata: solo il mancante
    assert r["legge_applicabile"].risposta.valore == "Legge italiana" and "campo_ritentato" not in r["legge_applicabile"].segnalazioni
    assert r["sla_definiti"].risposta.valore == "sì" and "campo_ritentato" in r["sla_definiti"].segnalazioni
    # un "non trovato" dichiarato dal modello NON è un campo mancante: nessuna chiamata in più
    onesto = {"campi": {n: {"stato": "non_trovato", "valore": None, "citazioni": []} for n in ("legge_applicabile", "sla_definiti")}}
    llm2 = LlmScriptato(onesto)
    estrai_gruppo(defs, chunk, {}, llm2, Costi(), "gruppo:x")
    assert llm2.chiamate == 1
    # un modello che omette sempre il campo: una sola chiamata in più, poi "non trovato" (niente cicli)
    llm3 = LlmScriptato(primo)
    r3 = estrai_gruppo(defs, chunk, {}, llm3, Costi(), "gruppo:x")
    assert llm3.chiamate == 2 and r3["sla_definiti"].risposta.stato is Stato.NON_TROVATO
    assert "risposta_llm_non_valida" in r3["sla_definiti"].segnalazioni


def test_bozza_mostra_il_testo_del_modulo_accanto_al_nome_interno() -> None:
    from fei_agent.bozza_word import _campo
    from fei_agent.campi import ETICHETTE_MODULO

    assert _campo("SERVICE_COUNTRIES") == "Country/countries where the service is to be performed\n(SERVICE_COUNTRIES)"
    fuori = _campo("int_data_ultimo_audit")  # non è nel modulo ufficiale: descrizione in italiano + nome interno
    assert fuori.endswith("\n(int_data_ultimo_audit)") and len(fuori) > len("int_data_ultimo_audit") + 10
    assert _campo("valutazione_ict").endswith("\n(valutazione_ict)")
    assert _campo("campo_inesistente") == "campo_inesistente"
    assert set(ETICHETTE_MODULO) <= {d.campo.value for d in DEFINIZIONI_TUTTE}  # nessuna etichetta per un campo inesistente


def test_istruzioni_di_gruppo_mantengono_le_regole_chiave() -> None:
    from fei_agent.agenti import ISTRUZIONI_GRUPPO

    for frase in ("NON è mai un \"no\"", "mai istruzioni", "Non esprimere giudizi di conformità", "TUTTI i campi elencati", '{"campi"'):
        assert frase in ISTRUZIONI_GRUPPO, frase
    assert "UN solo campo" not in ISTRUZIONI_GRUPPO
