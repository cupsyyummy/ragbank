"""Test degli aiuti dello script locale: famiglie e riepilogo per famiglia."""

from fei_agent.esegui_reali import FAMIGLIE, _gruppi, _solo
from fei_agent.schemi import Costi, EsitoCaso, RisultatoCampo, Stato


def test_gruppi_per_famiglia() -> None:
    gruppi = dict(_gruppi(FAMIGLIE["tutte"]))
    assert {n: len(c) for n, c in gruppi.items()} == {"cloud_data_location": 5, "regulatory_criticality": 9, "contacts": 5,
                                                      "corporate_parties": 14, "contract_date_notice": 11, "contract_clauses": 18,
                                                      "valutazioni_interne": 17, "valutazioni": 5}
    assert len(dict(_gruppi(FAMIGLIE["cloud"]))) == 1


def test_solo_tiene_i_campi_della_famiglia() -> None:
    from fei_agent.campi import DEFINIZIONI_TUTTE

    esito = EsitoCaso("FEI-0001", "x", tuple(RisultatoCampo(d.campo, Stato.NON_TROVATO, None) for d in DEFINIZIONI_TUTTE), Costi())
    contatti = dict(_gruppi(FAMIGLIE["tutte"]))["contacts"]
    assert {r.campo.value for r in _solo(esito, contatti).campi} == set(contatti)


def test_dettaglio_non_scrive_dati_di_contatto() -> None:
    from fei_agent.esegui_reali import _riga_dettaglio
    from fei_agent.schemi import CampoCloud, CampoContatti

    contatto = RisultatoCampo(CampoContatti.EMAIL, Stato.FATTO, "x@fornitore.example")
    assert "x@" not in str(_riga_dettaglio(contatto)) and _riga_dettaglio(contatto)["stato"] == "fatto"
    cloud = RisultatoCampo(CampoCloud.SERVICE_COUNTRIES, Stato.FATTO, "Italia")
    assert _riga_dettaglio(cloud)["valore"] == "Italia"


def test_prepara_cartella_per_la_prova_sintetica(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import json

    from tests.fixtures.fei.contratti import prepara

    prepara(tmp_path)
    gold = json.loads((tmp_path / "gold.json").read_text(encoding="utf-8"))
    cartelle = {p.name for p in tmp_path.iterdir() if p.is_dir()}
    assert set(gold) == cartelle == {f"caso_{n}" for n in range(1, 10)}
    assert all(len(v) == 84 for v in gold.values())
