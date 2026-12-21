"""LEI da GLEIF (adattatore finto, nessuna rete) e data del prossimo rinnovo calcolata. Dati sintetici."""

import json
from datetime import date
from pathlib import Path

import pytest

from fei_agent.anagrafica import ErroreRicerca, EsitoRicerca
from fei_agent.config import CONFIG_FEI
from fei_agent.gleif import RicercaGleif
from fei_agent.guida import Fonte, Guida, RegistroCasi
from fei_agent.rinnovo import calcola_rinnovo, leggi_periodo
from fei_agent.schemi import Stato
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.test_fei_anagrafica import LEI_FINTO, LlmConFornitore
from tests.test_fei_orchestratore import CONFIG_PROVA

OGGI = date(2031, 6, 1)


# ---- rinnovo: regola pura

def test_scadenza_futura_e_il_prossimo_rinnovo() -> None:
    assert calcola_rinnovo("2032-01-31", "sì", None, OGGI).data == "2032-01-31"  # la durata non serve


def test_scadenza_passata_si_aggiunge_la_durata_finche_e_futura() -> None:
    esito = calcola_rinnovo("2030-01-31", "sì", "dodici mesi", OGGI)
    assert esito.data == "2032-01-31" and "2 rinnovi" in esito.spiegazione
    assert calcola_rinnovo("2030-01-31", "sì", "1 anno", OGGI).data == "2032-01-31"
    assert calcola_rinnovo("2031-06-01", "sì", "12 mesi", OGGI).data == "2032-06-01"  # scadere oggi non è futuro


def test_mesi_corti_senza_deriva() -> None:
    assert calcola_rinnovo("2031-01-31", "sì", "1 mese", date(2031, 2, 10)).data == "2031-02-28"
    assert calcola_rinnovo("2031-01-31", "sì", "1 mese", date(2031, 3, 1)).data == "2031-03-31"  # dall'originale, non da febbraio


def test_senza_rinnovo_o_dati_resta_non_trovato() -> None:
    assert calcola_rinnovo("2032-01-31", "no", "12 mesi", OGGI).data is None
    assert calcola_rinnovo("2032-01-31", None, "12 mesi", OGGI).data is None
    assert calcola_rinnovo(None, "sì", "12 mesi", OGGI).data is None
    assert calcola_rinnovo("data non leggibile", "sì", "12 mesi", OGGI).data is None
    assert calcola_rinnovo("2030-01-31", "sì", None, OGGI).data is None  # passata e senza durata
    assert calcola_rinnovo("2030-01-31", "sì", "periodi successivi", OGGI).data is None


def test_periodi_letti() -> None:
    assert leggi_periodo("12 mesi") == leggi_periodo("dodici mesi") == leggi_periodo("1 anno")
    assert leggi_periodo("2 settimane").giorni == 14  # type: ignore[union-attr]
    assert leggi_periodo("qualche tempo") is None and leggi_periodo("0 mesi") is None
    assert leggi_periodo("si rinnova per tre anni").mesi == 36  # type: ignore[union-attr]
    assert leggi_periodo("si rinnova per dodici mesi").mesi == 12  # type: ignore[union-attr]
    assert leggi_periodo("1 anno e 6 mesi") is None  # più durate: non si indovina


def test_scadenza_uguale_a_oggi_si_rinnova_oggi() -> None:
    assert calcola_rinnovo("2026-12-21", "sì", "12 mesi", date(2026, 12, 21)).data == "2027-12-21"


# ---- GLEIF: adattatore con risposte finte

def _risposta(*societa: tuple[str, str, str], registrazione: tuple[str, str] | None = None) -> bytes:
    def entita(nome: str, paese: str) -> dict[str, object]:
        base: dict[str, object] = {"legalName": {"name": nome}, "legalAddress": {"country": paese}}
        if registrazione:
            base |= {"registeredAs": registrazione[0], "registeredAt": {"id": registrazione[1]}}
        return base

    return json.dumps({"data": [{"attributes": {"lei": lei, "entity": entita(nome, paese)} } for lei, nome, paese in societa]}).encode()


def _gleif(corpo: bytes | Exception) -> tuple[RicercaGleif, list[str]]:
    richieste: list[str] = []

    def scarica(url: str) -> bytes:
        richieste.append(url)
        if isinstance(corpo, Exception):
            raise corpo
        return corpo

    return RicercaGleif(CONFIG_FEI, scarica), richieste


def test_gleif_una_sola_societa_da_il_lei() -> None:
    ricerca, richieste = _gleif(_risposta((LEI_FINTO, "FORNITORE ESEMPIO S.R.L.", "IT"), ("ZZZZ1234EFGH5678IJ90", "Fornitore Esempio Holding S.p.A.", "IT")))
    esito = ricerca.cerca("Fornitore Esempio S.r.l.")
    assert esito.valori == {"fornitore_lei": LEI_FINTO} and "IT" in esito.candidati[0]
    assert len(richieste) == 1 and richieste[0].startswith(CONFIG_FEI.gleif_url) and "Fornitore+Esempio" in richieste[0]
    ricerca.cerca("fornitore esempio srl")  # stessa denominazione normalizzata: nessuna seconda richiesta
    assert len(richieste) == 1


def test_gleif_numero_di_registrazione_con_registro() -> None:
    ricerca, _ = _gleif(_risposta((LEI_FINTO, "Fornitore Esempio S.r.l.", "IT"), registrazione=("RM-0000000", "RA000407")))
    valori = ricerca.cerca("Fornitore Esempio S.r.l.").valori
    assert valori["fornitore_registrazione"] == "RM-0000000" and ricerca.cerca("Fornitore Esempio S.r.l.").registro == "RA000407"
    assert "fornitore_autorita" not in valori  # il registro non è l'autorità di vigilanza


def test_gleif_piu_societe_con_lo_stesso_nome_e_ambiguo() -> None:
    ricerca, _ = _gleif(_risposta((LEI_FINTO, "Fornitore Esempio S.r.l.", "IT"), ("ZZZZ1234EFGH5678IJ90", "Fornitore Esempio SRL", "RO")))
    esito = ricerca.cerca("Fornitore Esempio S.r.l.")
    assert esito.valori == {} and len(esito.candidati) == 2


def test_gleif_nessuna_corrispondenza_e_nome_vuoto() -> None:
    ricerca, richieste = _gleif(_risposta(("ZZZZ1234EFGH5678IJ90", "Altra Societa S.p.A.", "IT")))
    assert ricerca.cerca("Fornitore Esempio S.r.l.") == EsitoRicerca(CONFIG_FEI.gleif_fonte)
    assert ricerca.cerca("   ").valori == {} and len(richieste) == 1


def test_gleif_scarta_lei_non_validi() -> None:
    corpo = json.dumps({"data": [{"attributes": {"lei": None, "entity": {"legalName": {"name": "Fornitore Esempio S.r.l."}}}},
                                 {"attributes": {"lei": "CORTO", "entity": {"legalName": {"name": "Fornitore Esempio S.r.l."}}}}]}).encode()
    esito = _gleif(corpo)[0].cerca("Fornitore Esempio S.r.l.")
    assert esito.valori == {} and esito.candidati == ()


def test_gleif_errori_di_rete_e_risposta_illeggibile() -> None:
    with pytest.raises(ErroreRicerca):
        _gleif(ErroreRicerca("rete"))[0].cerca("Fornitore Esempio S.r.l.")
    for corpo in (b"non json", b'{"data": [{"attributes": {}}]}', b'{"altro": 1}'):
        with pytest.raises(ErroreRicerca):
            _gleif(corpo)[0].cerca("Fornitore Esempio S.r.l.")


def test_gleif_http_incompleto_e_risposta_troppo_grande() -> None:
    import http.client

    from fei_agent.gleif import _scarica_http

    class Finta:
        def __init__(self, errore: Exception | None) -> None:
            self.errore = errore

        def __enter__(self) -> "Finta":
            return self

        def __exit__(self, *a: object) -> None:
            return None

        def read(self, n: int) -> bytes:
            if self.errore:
                raise self.errore
            return b"x" * n

    import urllib.request
    originale = urllib.request.urlopen
    try:
        urllib.request.urlopen = lambda *a, **k: Finta(http.client.IncompleteRead(b""))  # type: ignore[assignment]
        with pytest.raises(ErroreRicerca):
            _scarica_http("https://esempio.invalid", CONFIG_FEI)
        urllib.request.urlopen = lambda *a, **k: Finta(None)  # type: ignore[assignment]
        with pytest.raises(ErroreRicerca):
            _scarica_http("https://esempio.invalid", CONFIG_FEI)
    finally:
        urllib.request.urlopen = originale  # type: ignore[assignment]


# ---- guida: LEI e rinnovo nel caso

class RicercaFinta:
    def __init__(self, esito: EsitoRicerca | Exception) -> None:
        self._esito, self.chiamate = esito, []

    def cerca(self, denominazione: str) -> EsitoRicerca:
        self.chiamate.append(denominazione)
        if isinstance(self._esito, Exception):
            raise self._esito
        return self._esito


@pytest.fixture(scope="module")
def contratti(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[Path]]:
    return genera(tmp_path_factory.mktemp("lei_rinnovo"))


def analizzato(tmp_path: Path, contratti: dict[int, list[Path]], ricerca: object = None, oggi: date = OGGI, numero: int = 1) -> Guida:
    registro = RegistroCasi(tmp_path / "casi")
    guida = Guida(registro, registro.nuovo("Cliente Prova"), ricerca=ricerca, oggi=lambda: oggi)  # type: ignore[arg-type]
    guida.aggiungi_documenti(contratti[numero])
    guida.analizza(EmbedderFinto(), LlmConFornitore(), config_ricerca=CONFIG_PROVA)
    return guida


def voce(guida: Guida, campo: str):  # type: ignore[no-untyped-def]
    return next(v for v in guida.caso.voci if v.campo == campo)


def test_lei_unico_e_inferenza_da_rivedere_con_fonte(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    ricerca = RicercaFinta(EsitoRicerca("GLEIF (finto)", {"fornitore_lei": LEI_FINTO}, (f"{LEI_FINTO} - Fornitore Esempio S.r.l. (IT)",)))
    guida = analizzato(tmp_path, contratti, ricerca)
    v = voce(guida, "fornitore_lei")
    assert (v.valore, v.stato, v.fonte, v.richiede_revisione) == (LEI_FINTO, Stato.INFERENZA.value, Fonte.ANAGRAFICA.value, True)
    assert "GLEIF (finto)" in v.fonte_dettaglio and "Fornitore Esempio S.r.l." in v.fonte_dettaglio
    assert ricerca.chiamate == ["Fornitore Esempio S.r.l."]  # solo la denominazione, nient'altro
    for campo in ("fornitore_registrazione", "fornitore_autorita"):  # restano a mano
        assert voce(guida, campo).stato == Stato.NON_TROVATO.value


def test_lei_ambiguo_resta_all_analista_con_i_candidati(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti, RicercaFinta(EsitoRicerca("GLEIF (finto)", {}, ("AAA - Uno (IT)", "BBB - Due (RO)"))))
    v = voce(guida, "fornitore_lei")
    assert v.valore is None and v.stato == Stato.NON_TROVATO.value and CONFIG_FEI.segnalazione_lei_ambiguo in v.segnalazioni
    assert "AAA - Uno (IT)" in v.motivi_revisione[0] and v.richiede_revisione


def test_errore_imprevisto_della_ricerca_non_fa_perdere_l_analisi(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti, RicercaFinta(RuntimeError("imprevisto")))
    assert guida.caso.voci and CONFIG_FEI.segnalazione_ricerca_non_riuscita in voce(guida, "fornitore_lei").segnalazioni


def test_ricerca_fallita_non_rompe_il_caso(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti, RicercaFinta(ErroreRicerca("rete")))
    v = voce(guida, "fornitore_lei")
    assert v.valore is None and CONFIG_FEI.segnalazione_ricerca_non_riuscita in v.segnalazioni
    assert voce(guida, "fornitore_denominazione").valore  # il resto del caso è intatto


def test_senza_ricerca_il_lei_resta_non_trovato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    v = voce(analizzato(tmp_path, contratti), "fornitore_lei")
    assert v.stato == Stato.NON_TROVATO.value and v.valore is None and not v.confermato and v.fonte != Fonte.ANAGRAFICA.value


def test_lei_deciso_dall_analista_non_si_tocca(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    ricerca = RicercaFinta(EsitoRicerca("GLEIF (finto)", {"fornitore_lei": LEI_FINTO}))
    guida = analizzato(tmp_path, contratti, ricerca)
    guida.correggi("fornitore_lei", "ZZZZ1234EFGH5678IJ90", "Bloomberg")
    guida.carica_elenco_gruppo(b"Altra Societa S.p.A.\n")  # riapplica l'anagrafica
    v = voce(guida, "fornitore_lei")
    assert v.valore == "ZZZZ1234EFGH5678IJ90" and v.fonte == Fonte.UTENTE.value


def test_rinnovo_calcolato_con_fonte_citazioni_e_da_rivedere(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti)  # caso 1: scadenza 31/01/2030, "si rinnova tacitamente per periodi di dodici mesi"
    v = voce(guida, "data_prossimo_rinnovo")
    assert v.valore == "2032-01-31" and v.stato == Stato.INFERENZA.value and v.fonte == Fonte.CALCOLATO.value and v.richiede_revisione
    assert "calcolato il 2031-06-01" in v.fonte_dettaglio and v.citazioni  # fonte visibile: date di riferimento e citazioni dei campi usati
    assert guida.riepilogo()["calcolati"] == 0  # non ancora deciso dall'analista


def test_rinnovo_cambia_con_la_data_di_riferimento_e_senza_dati_torna_non_trovato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    prima = analizzato(tmp_path / "a", contratti, oggi=date(2020, 1, 1))
    assert voce(prima, "data_prossimo_rinnovo").valore == "2030-01-31"  # scadenza ancora futura
    senza_dati = analizzato(tmp_path / "b", contratti, numero=7)  # caso 7: senza date
    v = voce(senza_dati, "data_prossimo_rinnovo")
    assert v.valore is None and v.stato == Stato.NON_TROVATO.value and not v.fonte == Fonte.CALCOLATO.value


def test_rinnovo_deciso_dall_analista_non_si_ricalcola(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti)
    guida.conferma("data_prossimo_rinnovo")
    guida.carica_elenco_gruppo(b"Altra Societa S.p.A.\n")
    v = voce(guida, "data_prossimo_rinnovo")
    assert v.confermato and v.valore == "2032-01-31" and guida.riepilogo()["calcolati"] == 1
    assert "calcolato: calcolato il 2031-06-01" in guida.testo_bozza()


def test_rinnovo_torna_non_trovato_se_i_dati_cambiano_e_word_mostra_calcolato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    import docx

    guida = analizzato(tmp_path, contratti)
    assert voce(guida, "data_prossimo_rinnovo").fonte == Fonte.CALCOLATO.value
    guida.correggi("rinnovo_automatico", "no")
    guida.carica_elenco_gruppo(b"Altra Societa S.p.A.\n")  # riapplica i calcoli
    v = voce(guida, "data_prossimo_rinnovo")
    assert v.valore is None and v.stato == Stato.NON_TROVATO.value and v.fonte != Fonte.CALCOLATO.value
    guida.correggi("rinnovo_automatico", "sì")
    guida.carica_elenco_gruppo(b"Altra Societa S.p.A.\n")
    guida.conferma("data_prossimo_rinnovo")
    documento = docx.Document(str(guida.esporta_word("p.docx")))
    tutto = "\n".join([p.text for p in documento.paragraphs] + [c.text for t in documento.tables for r in t.rows for c in r.cells])
    assert "Calcolati dal codice" in tutto and "Confermato dall'utente (valore calcolato)" in tutto


def test_registrazione_da_gleif_in_guida_e_autorita_a_mano(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    valori = {"fornitore_lei": LEI_FINTO, "fornitore_registrazione": "RM-0000000"}
    guida = analizzato(tmp_path, contratti, RicercaFinta(EsitoRicerca("GLEIF (finto)", valori, ("x",), "RA000407")))
    v = voce(guida, "fornitore_registrazione")
    assert v.valore == "RM-0000000" and v.stato == Stato.INFERENZA.value and "RA000407" in v.fonte_dettaglio and v.richiede_revisione
    assert voce(guida, "fornitore_autorita").stato == Stato.NON_TROVATO.value
    guida.correggi("fornitore_registrazione", "RM-1", "Camera di commercio")  # deciso dall'analista: non si tocca più
    guida.carica_elenco_gruppo(b"Altra Societa S.p.A.\n")
    assert voce(guida, "fornitore_registrazione").valore == "RM-1" and voce(guida, "fornitore_lei").valore == LEI_FINTO


def test_rinnovo_si_aggiorna_subito_quando_l_analista_decide_un_campo_di_supporto(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti)
    assert voce(guida, "data_prossimo_rinnovo").valore == "2032-01-31"
    guida.correggi("data_scadenza", "2033-05-15")  # futura: il rinnovo è la scadenza
    assert voce(guida, "data_prossimo_rinnovo").valore == "2033-05-15"
    guida.correggi("rinnovo_automatico", "no")
    assert voce(guida, "data_prossimo_rinnovo").valore is None


def test_caso_vecchio_senza_campi_di_supporto_si_carica_e_si_puo_rianalizzare(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti)
    percorso = guida.cartella_caso() / "caso.json"
    dati = json.loads(percorso.read_text(encoding="utf-8"))
    dati["voci"] = [v for v in dati["voci"] if v["campo"] not in ("rinnovo_automatico", "durata_rinnovo")]
    percorso.write_text(json.dumps(dati), encoding="utf-8")
    registro = RegistroCasi(tmp_path / "casi")
    ricaricato = Guida(registro, registro.carica(guida.caso.case_id), oggi=lambda: OGGI)
    nuovi = {v.campo: v for v in ricaricato.caso.voci if v.campo in ("rinnovo_automatico", "durata_rinnovo")}
    assert set(nuovi) == {"rinnovo_automatico", "durata_rinnovo"} and all("non_analizzato" in v.segnalazioni for v in nuovi.values())
    ricaricato.rianalizza(EmbedderFinto(), LlmConFornitore(), config_ricerca=CONFIG_PROVA, famiglie=["contract_date_notice"])
    assert voce(ricaricato, "rinnovo_automatico").valore == "sì" and voce(ricaricato, "data_prossimo_rinnovo").valore == "2032-01-31"


def test_gleif_registrazione_con_barra_verticale_o_troppo_lunga() -> None:
    ricerca, _ = _gleif(_risposta((LEI_FINTO, "Fornitore Esempio S.r.l.", "IT"), registrazione=("RM|123", "RA|1")))
    assert ricerca.cerca("Fornitore Esempio S.r.l.").valori["fornitore_registrazione"] == "RM|123"  # il LEI non si perde
    lunga, _ = _gleif(_risposta((LEI_FINTO, "Fornitore Esempio S.r.l.", "IT"), registrazione=("9" * 500, "RA1")))
    esito = lunga.cerca("Fornitore Esempio S.r.l.")
    assert esito.valori == {"fornitore_lei": LEI_FINTO}  # senza registrazione, ma con il LEI
    senza, _ = _gleif(_risposta((LEI_FINTO, "Fornitore Esempio S.r.l.", "IT")))
    assert "fornitore_registrazione" not in senza.cerca("Fornitore Esempio S.r.l.").valori


def test_lei_deciso_diverso_dalla_ricerca_non_porta_la_registrazione(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    ricerca = RicercaFinta(EsitoRicerca("GLEIF (finto)", {"fornitore_lei": LEI_FINTO, "fornitore_registrazione": "RM-0"}, ("x",)))
    guida = analizzato(tmp_path, contratti, ricerca)
    guida.correggi("fornitore_lei", "ZZZZ1234EFGH5678IJ90", "Bloomberg")
    guida.rianalizza(EmbedderFinto(), LlmConFornitore(), config_ricerca=CONFIG_PROVA, famiglie=["corporate_parties"])
    assert voce(guida, "fornitore_registrazione").valore is None


def test_ricerca_fallita_segnala_lei_e_registrazione(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti, RicercaFinta(ErroreRicerca("rete")))
    for campo in ("fornitore_lei", "fornitore_registrazione"):
        assert CONFIG_FEI.segnalazione_ricerca_non_riuscita in voce(guida, campo).segnalazioni


def test_rinnovo_ricalcolato_anche_dopo_conferma_e_lascia_non_trovato(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    guida = analizzato(tmp_path, contratti)
    guida.lascia_non_trovato("rinnovo_automatico")
    assert voce(guida, "data_prossimo_rinnovo").valore is None
    guida2 = analizzato(tmp_path / "b", contratti)
    guida2.conferma("data_scadenza")
    assert voce(guida2, "data_prossimo_rinnovo").valore == "2032-01-31"


def test_bozza_chiusa_non_riceve_campi_nuovi(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    from fei_agent.guida import _con_campi_nuovi

    guida = analizzato(tmp_path, contratti)
    ridotte = [v for v in guida.caso.voci if v.campo != "durata_rinnovo"]
    assert len(_con_campi_nuovi(ridotte, "bozza")) == len(ridotte)
    assert len(_con_campi_nuovi(ridotte, "revisione")) == len(ridotte) + 1
