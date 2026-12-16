"""Pause e nuovi tentativi sulle chiamate al modello (nessuna attesa vera: orologio e sonno finti)."""

from dataclasses import replace

import pytest

from fei_agent.config import CONFIG_FEI
from fei_agent.llm import ModelloConPause, RispostaLLM

OK = RispostaLLM("{}", 1, 1)


class ErroreServizio(Exception):
    def __init__(self, codice: int, messaggio: str = "") -> None:
        super().__init__(messaggio)
        self.code = codice


class ModelloDaCopione:
    nome_modello = "copione"

    def __init__(self, *esiti: object) -> None:
        self._esiti = list(esiti)
        self.chiamate = 0

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        esito = self._esiti[min(self.chiamate, len(self._esiti) - 1)]
        self.chiamate += 1
        if isinstance(esito, Exception):
            raise esito
        return esito  # type: ignore[return-value]


class Tempo:
    """Orologio finto: `dormi` fa avanzare il tempo senza aspettare."""

    def __init__(self) -> None:
        self.adesso = 0.0
        self.soste: list[float] = []

    def dormi(self, secondi: float) -> None:
        self.soste.append(secondi)
        self.adesso += secondi

    def orologio(self) -> float:
        return self.adesso


def avvolgi(modello: ModelloDaCopione, tempo: Tempo, **cfg: float) -> ModelloConPause:
    return ModelloConPause(modello, replace(CONFIG_FEI, pausa_minima_chiamate_s=12.0, **cfg), tempo.dormi, tempo.orologio)  # type: ignore[arg-type]


def test_errori_503_ritentati_con_attesa_crescente() -> None:
    tempo, modello = Tempo(), ModelloDaCopione(ErroreServizio(503), ErroreServizio(504), OK)
    assert avvolgi(modello, tempo).genera_json("i", "c") is OK
    assert modello.chiamate == 3
    assert 10.0 in tempo.soste and 20.0 in tempo.soste  # attesa che raddoppia (più la pausa minima tra le chiamate)


def test_errore_non_ritentabile_passa_subito() -> None:
    tempo, modello = Tempo(), ModelloDaCopione(ErroreServizio(401), OK)
    with pytest.raises(ErroreServizio):
        avvolgi(modello, tempo).genera_json("i", "c")
    assert modello.chiamate == 1 and not tempo.soste
    with pytest.raises(ValueError):
        avvolgi(ModelloDaCopione(ValueError("x")), Tempo()).genera_json("i", "c")


def test_dopo_i_tentativi_l_errore_arriva_a_chi_chiama() -> None:
    modello = ModelloDaCopione(ErroreServizio(429))
    with pytest.raises(ErroreServizio):
        avvolgi(modello, Tempo()).genera_json("i", "c")
    assert modello.chiamate == CONFIG_FEI.tentativi_errori_servizio


def test_pausa_minima_tra_chiamate_riuscite() -> None:
    tempo, modello = Tempo(), ModelloDaCopione(OK)
    avvolto = avvolgi(modello, tempo)
    avvolto.genera_json("i", "c")
    avvolto.genera_json("i", "c")
    assert tempo.soste == [12.0]  # la prima parte subito, la seconda aspetta la pausa minima


def test_attesa_indicata_dal_servizio_con_tetto() -> None:
    tempo = Tempo()
    modello = ModelloDaCopione(ErroreServizio(429, "Please retry in 33.5s."), ErroreServizio(429, "retryDelay: '500s'"), OK)
    avvolgi(modello, tempo).genera_json("i", "c")
    assert 33.5 in tempo.soste and CONFIG_FEI.attesa_massima_errori_s in tempo.soste  # l'attesa indicata, ma con un tetto


def test_il_nome_del_modello_resta_quello_avvolto() -> None:
    assert avvolgi(ModelloDaCopione(OK), Tempo()).nome_modello == "copione"


def test_attesa_indicata_solo_con_frasi_di_retry_vere() -> None:
    indicata = ModelloConPause._indicata_dal_servizio
    assert indicata(Exception("Please retry in 12.3s")) == 12.3
    assert indicata(Exception("retryDelay: '40s'")) == 40.0
    assert indicata(Exception("retry after 2 sessions")) is None
    assert indicata(Exception("nessun suggerimento")) is None


def test_codice_come_status_code_e_500_ritentati_e_un_solo_tentativo() -> None:
    class ErroreConStatus(Exception):
        status_code = 500

    modello = ModelloDaCopione(ErroreConStatus(), OK)
    assert avvolgi(modello, Tempo()).genera_json("i", "c") is OK and modello.chiamate == 2
    unico = ModelloDaCopione(ErroreServizio(503), OK)
    with pytest.raises(ErroreServizio):
        avvolgi(unico, Tempo(), tentativi_errori_servizio=1).genera_json("i", "c")
    assert unico.chiamate == 1


def test_pausa_condivisa_tra_richieste_con_la_stessa_istanza() -> None:
    tempo, modello = Tempo(), ModelloDaCopione(OK)
    condiviso = avvolgi(modello, tempo)
    for _ in range(3):  # chat, analisi e rianalisi usano lo stesso avvolgitore: le pause si sommano
        condiviso.genera_json("i", "c")
    assert tempo.soste == [12.0, 12.0]


def test_quota_giornaliera_finita_non_si_ritenta() -> None:
    modello = ModelloDaCopione(ErroreServizio(429, "Quota exceeded for metric ... PerDay"), OK)
    with pytest.raises(ErroreServizio):
        avvolgi(modello, Tempo()).genera_json("i", "c")
    assert modello.chiamate == 1  # un 429 al minuto invece si ritenta (test sopra)


def test_statistiche_per_la_pagina() -> None:
    avvolto = avvolgi(ModelloDaCopione(ErroreServizio(503, "overloaded " + "x" * 400), OK), Tempo())
    avvolto.genera_json("i", "c")
    s = avvolto.statistiche()
    assert s["chiamate"] == 2 and s["riuscite"] == 1 and s["errori"] == {"503": 1}
    assert str(s["ultimo_errore"]).startswith("503: overloaded") and len(str(s["ultimo_errore"])) < 200
