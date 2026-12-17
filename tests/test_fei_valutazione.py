"""Test del confronto con i valori attesi: equivalenze, assenze, conflitti, soglia."""

from fei_agent.schemi import Alternativa, CampoCloud, Citazione, Costi, EsitoCaso, RisultatoCampo, Stato
from fei_agent.valutazione import e_corretto, normalizza_valore, valuta

C = Citazione("d.pdf", "pag. 1", "estratto")


def ris(campo: CampoCloud, stato: Stato, valore: str | None, alternative: tuple[Alternativa, ...] = ()) -> RisultatoCampo:
    return RisultatoCampo(campo, stato, valore, (C,) if valore else (), alternative)


def test_valori_equivalenti() -> None:
    assert normalizza_valore(CampoCloud.SERVICE_COUNTRIES, "Italy; Spain") == normalizza_valore(CampoCloud.SERVICE_COUNTRIES, "Spagna, Italia")
    assert normalizza_valore(CampoCloud.DATA_LOCATIONS, "Milano (Italia); Dublin") == {"italia", "irlanda"}
    assert normalizza_valore(CampoCloud.CLOUD_SERVICE_MODELS, "Software as a Service") == {"saas"}
    assert normalizza_valore(CampoCloud.CLOUD_DEPLOYMENT_MODELS, "cloud pubblico") == {"public"}
    assert normalizza_valore(CampoCloud.SENSITIVE_DATA_TRANSFER, "Sì, dall'India") == {"sì"}
    assert normalizza_valore(CampoCloud.SENSITIVE_DATA_TRANSFER, "No") == {"no"}


def test_corretto_e_sbagliato() -> None:
    atteso = {"stato": "fatto", "valore": "Italia; Spagna"}
    assert e_corretto(CampoCloud.SERVICE_COUNTRIES, atteso, ris(CampoCloud.SERVICE_COUNTRIES, Stato.FATTO, "Spain, Italy"))
    assert e_corretto(CampoCloud.SERVICE_COUNTRIES, atteso, ris(CampoCloud.SERVICE_COUNTRIES, Stato.INFERENZA, "Italia; Spagna"))
    assert not e_corretto(CampoCloud.SERVICE_COUNTRIES, atteso, ris(CampoCloud.SERVICE_COUNTRIES, Stato.FATTO, "Italia"))
    assert not e_corretto(CampoCloud.SERVICE_COUNTRIES, atteso, ris(CampoCloud.SERVICE_COUNTRIES, Stato.NON_TROVATO, None))


def test_assenza_e_conflitto() -> None:
    campo = CampoCloud.DATA_LOCATIONS
    assert e_corretto(campo, {"stato": "non_trovato"}, ris(campo, Stato.NON_TROVATO, None))
    assert not e_corretto(campo, {"stato": "non_trovato"}, ris(campo, Stato.FATTO, "Italia"))
    alt = (Alternativa("Italia", (C,)), Alternativa("Irlanda", (C,)))
    atteso = {"stato": "conflitto", "alternative": ["Irlanda", "Italia"]}
    assert e_corretto(campo, atteso, ris(campo, Stato.CONFLITTO, None, alt))
    assert not e_corretto(campo, atteso, ris(campo, Stato.FATTO, "Italia; Irlanda"))


def test_riepilogo_aggregato_senza_testi() -> None:
    campi = tuple(ris(c, Stato.FATTO, "SaaS" if c is CampoCloud.CLOUD_SERVICE_MODELS else None) for c in CampoCloud)
    campi = tuple(r if r.valore else ris(r.campo, Stato.NON_TROVATO, None) for r in campi)
    costi = Costi(token_ingresso=1000, token_uscita=100, chiamate=4)
    esito = EsitoCaso("FEI-0001", "Cliente Segreto", campi, costi)
    gold = {"1": {c.value: {"stato": "non_trovato"} for c in CampoCloud}}
    gold["1"]["CLOUD_SERVICE_MODELS"] = {"stato": "fatto", "valore": "SaaS"}
    riepilogo = valuta({"1": esito}, gold)
    assert (riepilogo.campi, riepilogo.corretti, riepilogo.errori_gravi) == (5, 5, 0)
    testo = riepilogo.testo()
    assert "Cliente Segreto" not in testo and "SaaS" not in testo
    assert "1000 token in ingresso, 100 in uscita" in testo


def test_errore_grave_se_valore_dove_atteso_non_trovato() -> None:
    campi = tuple(ris(c, Stato.FATTO, "no") if c is CampoCloud.SENSITIVE_DATA_TRANSFER else ris(c, Stato.NON_TROVATO, None) for c in CampoCloud)
    gold = {"1": {c.value: {"stato": "non_trovato"} for c in CampoCloud}}
    r = valuta({"1": EsitoCaso("FEI-0001", "x", campi, Costi())}, gold)
    assert r.errori_gravi == 1 and r.corretti == 4


def test_soglia_25_su_30() -> None:
    from fei_agent.valutazione import Riepilogo

    assert Riepilogo(campi=30, corretti=25).esito().startswith("SOPRA")
    assert Riepilogo(campi=30, corretti=24).esito().startswith("SOTTO")
    assert Riepilogo(campi=40, corretti=33).esito().startswith("SOPRA")  # 25/30 in proporzione


def test_paese_sconosciuto_non_ignorato_in_silenzio() -> None:
    campo = CampoCloud.SERVICE_COUNTRIES
    assert normalizza_valore(campo, "Italia; Atlantide") == {"italia", "atlantide"}
    atteso = {"stato": "fatto", "valore": "Italia"}
    assert not e_corretto(campo, atteso, ris(campo, Stato.FATTO, "Italia; Atlantide"))
    assert e_corretto(campo, {"stato": "fatto", "valore": "Atlantide"}, ris(campo, Stato.FATTO, "atlantide"))


def test_nessun_dato_non_supera_la_soglia() -> None:
    from fei_agent.valutazione import Riepilogo

    assert Riepilogo().esito() == "NESSUN DATO"


def test_confronti_per_data_telefoni_email_e_testo() -> None:
    from fei_agent.schemi import CampoContatti, CampoCriticita
    from fei_agent.valutazione import equivalenti

    d = CampoCriticita.DATA_VALUTAZIONE_CRITICITA
    assert equivalenti(d, "14 marzo 2026", "14/03/2026") and equivalenti(d, "14.3.2026", "14/03/2026")
    assert not equivalenti(d, "15/03/2026", "14/03/2026") and not equivalenti(d, "boh", "14/03/2026")
    t = CampoContatti.TELEFONO
    assert equivalenti(t, "+39 000 0000002; +39 000 0000001", "+39 000 0000001, +39 000 0000002")
    assert not equivalenti(t, "+39 000 0000001", "+39 000 0000001; +39 000 0000002")
    e = CampoContatti.EMAIL
    assert equivalenti(e, "M.Esempio@Fornitore.example", "m.esempio@fornitore.example")
    x = CampoCriticita.MOTIVI_CRITICITA
    assert equivalenti(x, "impatto diretto sui clienti e forte dipendenza", "forte dipendenza operativa e impatto diretto sui clienti")
    assert not equivalenti(x, "nessun impatto", "impatto diretto sui clienti")
    s = CampoCriticita.FUNZIONE_CRITICA_IMPORTANTE
    assert equivalenti(s, "Sì (confermata)", "sì") and not equivalenti(s, "no", "sì")


def test_descrizioni_brevi_e_formati_alternativi() -> None:
    from fei_agent.schemi import CampoContatti, CampoCriticita
    from fei_agent.valutazione import equivalenti

    assert equivalenti(CampoCriticita.SERVIZIO_NON_CORE, "No", "no")
    assert equivalenti(CampoContatti.TELEFONO, "0039 000 0000001", "+39 000 0000001")
    assert equivalenti(CampoContatti.TELEFONO, "+39 000 0000001 int. 12", "+39 000 0000001")
    assert equivalenti(CampoCriticita.DATA_VALUTAZIONE_CRITICITA, "2026-03-14", "14/03/2026")
