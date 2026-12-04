"""Test delle famiglie: file di configurazione, query ufficiali (B20), tipi di documento (A32)."""

import json
from pathlib import Path

import pytest

from core.config import ConfigTipiDocumento
from core.famiglie import (
    ErroreFamiglie,
    Famiglia,
    carica_famiglie,
    crea_catalogo,
    e_tipo_atteso,
    hash_gruppi,
    pulisci_tipo,
    verifica_query_ufficiali,
)
from core.schemi import CodiceAvviso, GruppoQuery

CATALOGO = crea_catalogo(
    [
        Famiglia("durata", ("durata del contratto", "recesso con preavviso"), ("Contratto di appalto",)),
        Famiglia("contatti", ("referente telefono",), ("All. N - Governance",)),
    ]
)


def gruppi(*coppie: tuple[str, list[str]]) -> list[GruppoQuery]:
    return [GruppoQuery(nome=nome, query=query) for nome, query in coppie]


UFFICIALI = gruppi(
    ("durata", ["durata del contratto", "recesso con preavviso"]), ("contatti", ["referente telefono"])
)


# ---------------------------------------------------------------- file delle famiglie


def test_file_del_progetto_valido() -> None:
    catalogo = carica_famiglie()
    assert [f.nome for f in catalogo.famiglie] == [
        "corporate_parties", "regulatory_criticality", "cloud_data_location", "contacts",
        "contract_date_notice",
    ]
    assert all(f.query and f.tipi_attesi for f in catalogo.famiglie)


@pytest.mark.parametrize(
    "contenuto",
    [
        {"famiglie": []},
        {"famiglie": [{"nome": "a", "query": []}]},
        {"famiglie": [{"nome": "a", "query": ["q"]}, {"nome": "a", "query": ["r"]}]},
        {"famiglie": [{"nome": "a", "query": [""]}]},
        {"famiglie": [{"nome": "a", "query": ["q"], "campo_ignoto": 1}]},
    ],
)
def test_file_non_valido(tmp_path: Path, contenuto: object) -> None:
    percorso = tmp_path / "famiglie.json"
    percorso.write_text(json.dumps(contenuto), encoding="utf-8")
    with pytest.raises(ErroreFamiglie):
        carica_famiglie(percorso)


def test_file_mancante(tmp_path: Path) -> None:
    with pytest.raises(ErroreFamiglie):
        carica_famiglie(tmp_path / "manca.json")


def test_tipi_attesi_puliti_nel_catalogo() -> None:
    assert CATALOGO.famiglia("contatti").tipi_attesi == ("governance",)  # type: ignore[union-attr]
    assert CATALOGO.famiglia("ignota") is None


# ---------------------------------------------------------------- query ufficiali


def test_hash_ignora_ordine_e_spazi() -> None:
    a = hash_gruppi([("x", ["uno due", "tre"]), ("y", ["quattro"])])
    b = hash_gruppi([("y", ["  quattro "]), ("x", ["tre", "uno   due"])])
    assert a == b
    assert a != hash_gruppi([("x", ["uno due", "tre"]), ("y", ["Quattro"])])


def test_query_ufficiali_in_qualsiasi_ordine() -> None:
    assert verifica_query_ufficiali(list(reversed(UFFICIALI)), CATALOGO) == (True, [])


def _codici(gruppi_ricevuti: list[GruppoQuery]) -> list[CodiceAvviso]:
    ufficiali, avvisi = verifica_query_ufficiali(gruppi_ricevuti, CATALOGO)
    assert ufficiali is False
    return [avviso.codice for avviso in avvisi]


def test_sottoinsieme_segnalato() -> None:
    assert _codici(UFFICIALI[:1]) == [CodiceAvviso.QUERY_NON_UFFICIALI, CodiceAvviso.FAMIGLIE_MANCANTI]


def test_gruppo_sconosciuto_segnalato() -> None:
    codici = _codici([*UFFICIALI, *gruppi(("altro", ["x"]))])
    assert codici == [CodiceAvviso.QUERY_NON_UFFICIALI, CodiceAvviso.GRUPPO_SCONOSCIUTO]


def test_gruppo_duplicato_segnalato() -> None:
    codici = _codici([*UFFICIALI, *gruppi(("contatti", ["referente telefono"]))])
    assert codici == [CodiceAvviso.QUERY_NON_UFFICIALI, CodiceAvviso.GRUPPO_DUPLICATO]


def test_query_diverse_segnalate() -> None:
    codici = _codici(gruppi(("durata", ["durata del contratto"]), ("contatti", ["referente telefono"])))
    assert codici == [CodiceAvviso.QUERY_NON_UFFICIALI, CodiceAvviso.QUERY_DIVERSE]


def test_avvisi_senza_testo_delle_query() -> None:
    _, avvisi = verifica_query_ufficiali(gruppi(("durata", ["parola segreta"])), CATALOGO)
    assert all("segreta" not in avviso.messaggio for avviso in avvisi)


# ---------------------------------------------------------------- tipi di documento (A32)


@pytest.mark.parametrize(
    ("nome", "atteso"),
    [
        ("All. F - Polizze assicurative - dichiarazione di assicurazione 2024.pdf",
         "polizze assicurative dichiarazione di assicurazione 2024"),
        ("Allegato 3 - Exit Plan.pdf", "exit plan"),
        ("All F Exit Plan", "exit plan"),
        ("ALL. 12 – Diritti di Accesso", "diritti di accesso"),
        ("All. M -Diritti di Accesso", "diritti di accesso"),
        ("Elenco società del Gruppo", "elenco societa del gruppo"),
        ("Informativa D.Lgs 81-08.pdf", "informativa d lgs 81 08"),
        ("Allegato tecnico", "allegato tecnico"),
        ("", ""),
    ],
)
def test_pulisci_tipo(nome: str, atteso: str) -> None:
    assert pulisci_tipo(nome) == atteso


@pytest.mark.parametrize(
    ("documento", "tipi", "atteso"),
    [
        ("All. N - Oversight Governance.pdf", ("governance",), True),
        ("All. B - Governancex.pdf", ("governance",), False),
        ("Contratto di Appalto di Servizi Ditta Esempio.pdf", ("contratto di appalto di servizi",), True),
        ("Appalto di servizi contratto.pdf", ("contratto di appalto di servizi",), False),
        ("", ("governance",), False),
        ("All. N - Governance.pdf", (), False),
    ],
)
def test_e_tipo_atteso(documento: str, tipi: tuple[str, ...], atteso: bool) -> None:
    assert e_tipo_atteso(documento, tipi) is atteso


def test_parametri_tipi_documento() -> None:
    cfg = ConfigTipiDocumento(parole_allegato=("annex",), estensioni=("docx",))
    assert pulisci_tipo("Annex B - Exit Plan.docx", cfg) == "exit plan"
    assert pulisci_tipo("All. B - Exit Plan.pdf", cfg) == "all b exit plan pdf"
    assert pulisci_tipo("Allegato 123 - x", ConfigTipiDocumento(max_caratteri_lettera_allegato=2)) == (
        "allegato 123 x"
    )
