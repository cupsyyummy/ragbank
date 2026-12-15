"""Fase 2: parti, date e preavvisi, campi non nei contratti e cinque valutazioni separate (dati sintetici)."""

import re
from pathlib import Path

import pytest

from fei_agent.campi import DEFINIZIONI_PARTI, DEFINIZIONI_TUTTE, DEFINIZIONI_VALUTAZIONI, definizione, definizione_per_nome
from fei_agent.esegui_reali import _riga_dettaglio
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.revisore import rivedi_campo
from fei_agent.schemi import CampoContratto, CampoParti, CampoValutazione, CitazioneLLM, RispostaCampoLLM, RisultatoCampo, Stato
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
    assert r[CampoContratto.DATA_STIPULA].valore == "11/01/2027"
    assert r[CampoContratto.PREAVVISO_DISDETTA_BANCA_GIORNI].valore == "90"
    assert r[CampoContratto.PREAVVISO_RECESSO_FORNITORE_GIORNI].stato is Stato.NON_TROVATO  # solo la Banca ha il preavviso: non si copia


def test_confronto_giorni_e_nomi() -> None:
    campo = CampoContratto.PREAVVISO_DISDETTA_BANCA_GIORNI
    assert equivalenti(campo, "90 giorni", "90") and not equivalenti(campo, "60", "90")
    nomi = CampoParti.ENTITA_COPERTE
    assert equivalenti(nomi, "Banca Esempio S.p.A.;  Esempio Leasing S.p.A.", "banca esempio s.p.a.; esempio leasing s.p.a.")
    assert normalizza_valore(nomi, "A S.p.A.; B S.r.l.") == {"a s.p.a.", "b s.r.l."}


def test_riferimento_interno_e_dato_personale_non_nel_dettaglio() -> None:
    assert definizione(CampoContratto.RIFERIMENTO_INTERNO).dato_personale
    r = RisultatoCampo(CampoContratto.RIFERIMENTO_INTERNO, Stato.FATTO, "ID-P-0001")
    assert "ID-P" not in str(_riga_dettaglio(r))
    assert definizione_per_nome("email").dato_personale  # i contatti restano personali
