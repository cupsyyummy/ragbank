"""Test della bozza Word: contenuto, fonti, sicurezza, righe da rivedere."""

from dataclasses import replace
from pathlib import Path

import docx
import pytest

from core.config import CONFIG, Modalita
from core.schemi import ChunkTrovato
from fei_agent.guida import Guida, RegistroCasi
from fei_agent.revisore import rivedi_campo, valuta_affidabilita
from fei_agent.schemi import CampoCloud, CitazioneLLM, RispostaCampoLLM, RisultatoCampo, Stato
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.llm_finto import LlmRegole

CONFIG_PROVA = {
    **CONFIG,
    Modalita.FORM: replace(CONFIG[Modalita.FORM], tau=-1.0),
    Modalita.DOMANDA: replace(CONFIG[Modalita.DOMANDA], tau=-1.0),
}


def guida_analizzata(tmp_path: Path, numero: int) -> Guida:
    file = genera(tmp_path / "contratti")[numero]
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo("Cliente Prova"))
    guida.aggiungi_documenti(file)
    guida.analizza(EmbedderFinto(), LlmRegole(), config_ricerca=CONFIG_PROVA)
    return guida


def righe(percorso: Path) -> list[list[str]]:
    d = docx.Document(str(percorso))
    return [[_nome(riga.cells[0].text), *[c.text for c in riga.cells[1:]]] for t in d.tables for riga in t.rows[1:]]


def _nome(cella: str) -> str:
    """Nome interno del campo: la prima colonna mostra il testo del modulo con il nome tra parentesi."""
    return cella.rsplit("\n(", 1)[1].rstrip(")") if "\n(" in cella else cella


def test_bozza_dell_agente_scritta_dopo_l_analisi(tmp_path: Path) -> None:
    guida = guida_analizzata(tmp_path, 2)  # contratto Word
    percorso = tmp_path / "casi" / "FEI-0001" / "bozza_agente.docx"
    d = docx.Document(str(percorso))
    testo = "\n".join(p.text for p in d.paragraphs)
    assert "BOZZA DA REVISIONARE" in testo and "FEI-0001 - Cliente Prova" in testo
    assert "Non è un'approvazione" in testo
    assert [len(t.rows) for t in d.tables] == [1 + 5, 1 + 9, 1 + 5, 1 + 14, 1 + 13, 1 + 18, 1 + 17, 1 + 5]  # cloud, criticità, contatti, parti, contratto, clausole, interne, valutazioni
    campi = {r[0]: r for r in righe(percorso)}
    paesi = campi["SERVICE_COUNTRIES"]
    assert "Italia" in paesi[1] and ".docx, par. " in paesi[2] and "\"" in paesi[2]
    assert paesi[3] == "alta" and paesi[4].startswith("Nessuna segnalazione")
    assert guida.caso.voci[0].confidenza == "alta"


def test_non_trovato_e_conflitto_evidenziati_e_da_rivedere(tmp_path: Path) -> None:
    guida_analizzata(tmp_path / "a", 7)
    assegnato = {r[0]: r for r in righe(tmp_path / "a" / "casi" / "FEI-0001" / "bozza_agente.docx")}
    assert assegnato["SENSITIVE_DATA_TRANSFER"][1] == "non trovato"
    assert assegnato["SENSITIVE_DATA_TRANSFER"][3] == "-"
    assert "da compilare a mano" in assegnato["SENSITIVE_DATA_TRANSFER"][4]
    guida_analizzata(tmp_path / "b", 8)
    conflitto = {r[0]: r for r in righe(tmp_path / "b" / "casi" / "FEI-0001" / "bozza_agente.docx")}
    assert "A) " in conflitto["DATA_LOCATIONS"][1] and "B) " in conflitto["DATA_LOCATIONS"][1]
    assert conflitto["DATA_LOCATIONS"][3] == "bassa" and "serve una scelta" in conflitto["DATA_LOCATIONS"][4]
    xml = docx.Document(str(tmp_path / "b" / "casi" / "FEI-0001" / "bozza_agente.docx")).element.xml
    assert 'w:fill="FFF2CC"' in xml  # righe da rivedere in giallo


def test_bozza_finale_riporta_le_decisioni_dell_utente(tmp_path: Path) -> None:
    guida = guida_analizzata(tmp_path, 1)
    guida.correggi("SERVICE_COUNTRIES", "Italia; Malta")
    while (voce := guida.prossimo()) is not None:
        guida.conferma(voce.campo)
    guida.chiudi_bozza()
    r = {x[0]: x for x in righe(tmp_path / "casi" / "FEI-0001" / "bozza.docx")}
    assert "Inserito dall'utente" in r["SERVICE_COUNTRIES"][2] and "Deciso dall'utente" in r["SERVICE_COUNTRIES"][4]
    assert "Confermato dall'utente" in r["CLOUD_SERVICE_MODELS"][4]


# ---------------------------------------------------------------- affidabilità


def risultato(stato: Stato, **kw) -> RisultatoCampo:  # type: ignore[no-untyped-def]
    return RisultatoCampo(CampoCloud.DATA_LOCATIONS, stato, "x" if stato is not Stato.NON_TROVATO else None, **kw)


def test_affidabilita_regole() -> None:
    sicuro = valuta_affidabilita(risultato(Stato.FATTO), "alta")
    assert (sicuro.confidenza, sicuro.richiede_revisione, sicuro.motivi_revisione) == ("alta", False, ())
    media = valuta_affidabilita(risultato(Stato.FATTO), "media")
    assert media.confidenza == "media" and media.richiede_revisione
    assert valuta_affidabilita(risultato(Stato.FATTO), None).confidenza == "media"  # il modello non la indica
    assert valuta_affidabilita(risultato(Stato.FATTO), "boh").confidenza == "media"
    dedotto = valuta_affidabilita(risultato(Stato.INFERENZA), "alta")
    assert dedotto.confidenza == "media" and dedotto.richiede_revisione  # un valore dedotto non è "alta"
    con_flag = valuta_affidabilita(risultato(Stato.FATTO, segnalazioni=("citazioni_non_verificate_scartate",)), "alta")
    assert con_flag.confidenza == "media" and con_flag.richiede_revisione
    assert valuta_affidabilita(risultato(Stato.NON_TROVATO), "alta").confidenza == ""
    assert valuta_affidabilita(risultato(Stato.CONFLITTO), "alta").confidenza == "bassa"


def test_il_modello_non_alza_la_sicurezza_e_la_sezione_arriva_nella_citazione() -> None:
    chunk = [ChunkTrovato(chunk_id="c", documentName="d.pdf", pageIds=[], pagine=[2, 2], sezione="Art. 4 - Dati",
                          percorso="", gruppi=[], trovato_da=[], coseno=0.9, testo="I dati sono conservati in Italia.")]
    risposta = RispostaCampoLLM(stato=Stato.FATTO, valore="Italia", confidenza="bassa",
                                citazioni=[CitazioneLLM(documento="d.pdf", estratto="I dati sono conservati in Italia.")])
    r = rivedi_campo(CampoCloud.DATA_LOCATIONS, risposta, chunk, lambda n, p, e: f"pag. {p}")
    assert r.confidenza == "bassa" and r.richiede_revisione
    assert r.citazioni[0].sezione == "Art. 4 - Dati" and r.citazioni[0].posizione == "pag. 2"


@pytest.mark.parametrize("campo", list(CampoCloud))
def test_ogni_campo_cloud_ha_una_riga_nel_documento(campo: CampoCloud, tmp_path: Path) -> None:
    guida_analizzata(tmp_path, 3)
    assert campo.value in {r[0] for r in righe(tmp_path / "casi" / "FEI-0001" / "bozza_agente.docx")}


def test_decisioni_dell_utente_aggiornano_sicurezza_e_revisione(tmp_path: Path) -> None:
    guida = guida_analizzata(tmp_path, 8)
    voci = {v.campo: v for v in guida.caso.voci}
    assert voci["SERVICE_COUNTRIES"].confidenza == "alta" and not voci["SERVICE_COUNTRIES"].richiede_revisione
    guida.lascia_non_trovato("SERVICE_COUNTRIES")  # era "alta": ora è non trovato
    assert voci["SERVICE_COUNTRIES"].confidenza == "" and voci["SERVICE_COUNTRIES"].richiede_revisione
    assert "da compilare a mano" in voci["SERVICE_COUNTRIES"].motivi_revisione[0]
    guida.correggi("CLOUD_SERVICE_MODELS", "PaaS")  # era "alta": il valore dell'utente non ha fonte
    assert voci["CLOUD_SERVICE_MODELS"].confidenza == "" and "senza fonte" in voci["CLOUD_SERVICE_MODELS"].motivi_revisione[0]
    guida.scegli_alternativa("DATA_LOCATIONS", 1)
    assert voci["DATA_LOCATIONS"].confidenza == "media" and "scelto dall'utente" in voci["DATA_LOCATIONS"].motivi_revisione[0]
    guida.correggi("SENSITIVE_DATA_TRANSFER", "sì")  # era non trovato: niente motivo "non trovato"
    assert "senza fonte" in voci["SENSITIVE_DATA_TRANSFER"].motivi_revisione[0]


def test_caratteri_di_controllo_non_rompono_il_word(tmp_path: Path) -> None:
    guida = guida_analizzata(tmp_path, 1)
    guida.caso.etichetta = "Cliente\x0b X"
    guida.caso.voci[0].citazioni = [{"documento": "d\x00.pdf", "posizione": "pag. 1", "estratto": "testo\x0c strano", "sezione": "A\x08"}]
    guida.caso.voci[0].valore = "Italia\x01"
    percorso = guida.esporta_word("prova.docx")
    assert percorso.is_file() and "strano" in docx.Document(str(percorso)).tables[0].rows[1].cells[2].text


def test_caso_salvato_senza_i_campi_di_affidabilita_si_carica(tmp_path: Path) -> None:
    import json

    guida = guida_analizzata(tmp_path, 1)
    percorso = tmp_path / "casi" / "FEI-0001" / "caso.json"
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    for v in dati["voci"]:
        for chiave in ("confidenza", "richiede_revisione", "motivi_revisione"):
            v.pop(chiave)
    percorso.write_text(json.dumps(dati), encoding="utf-8")
    vecchio = RegistroCasi(tmp_path / "casi").carica("FEI-0001")
    assert vecchio.voci[0].richiede_revisione and vecchio.voci[0].confidenza == ""  # prudenza: tutto da rivedere
    Guida(RegistroCasi(tmp_path / "casi"), vecchio).esporta_word("vecchio.docx")


def test_intestazione_conta_i_campi_decisi_dall_analista(tmp_path: Path) -> None:
    guida = guida_analizzata(tmp_path, 7)
    guida.correggi("SENSITIVE_DATA_TRANSFER", "sì")
    guida.lascia_non_trovato("SERVICE_COUNTRIES")
    guida.conferma("CLOUD_SERVICE_MODELS")
    percorso = guida.esporta_word("prova.docx")
    testo = "\n".join(p.text for p in docx.Document(str(percorso)).paragraphs)
    assert "Decisi dall'analista: 3 (scritti a mano: 1, da compilare a mano: 1)" in testo
