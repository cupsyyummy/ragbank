"""Thread C (token): meno token per caso senza perdere qualità (C2, C3, C4). Modello finto: prova la catena, non Gemini."""

import json
import re
from pathlib import Path

import pytest

from eval.baseline_fei import LlmContatore, misura_tutti
from fei_agent.agenti import ISTRUZIONI, ISTRUZIONI_GRUPPO, RispostaAgente, costruisci_contenuto_gruppo, estrai_gruppo, _frasi_comuni
from fei_agent.campi import DEFINIZIONI_TUTTE, definizione_per_nome
from fei_agent.config import CONFIG_FEI
from fei_agent.llm import ModelloConPause, RispostaLLM
from fei_agent.orchestratore import RichiestaCaso, analizza_caso
from fei_agent.schemi import Costi, Stato
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import casi, genera
from tests.llm_finto import LlmRegole
from tests.test_fei_llm_pause import Tempo
from tests.test_fei_orchestratore import CONFIG_PROVA

BASELINE = json.loads((Path(__file__).parents[1] / "docs/fei/baseline_0.json").read_text(encoding="utf-8"))


class LlmRegistra(LlmContatore):
    """Come il contatore, e ricorda anche il testo completo di ogni chiamata."""

    def __init__(self) -> None:
        super().__init__()
        self.chiamate_testo: list[tuple[str, str]] = []

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        self.chiamate_testo.append((istruzioni, contenuto))
        return super().genera_json(istruzioni, contenuto)


@pytest.fixture(scope="module")
def contratti(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[Path]]:
    return genera(tmp_path_factory.mktemp("contratti_token"))


def _analizza(contratti: dict[int, list[Path]], numero: int) -> LlmRegistra:
    llm = LlmRegistra()
    caso = next(c for c in casi() if c.numero == numero)
    analizza_caso(RichiestaCaso(caso.numero, caso.etichetta, tuple(contratti[numero])), EmbedderFinto(), llm,
                  config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE)
    return llm


# ---------------------------------------------------------------- C2: meno token, non più chiamate

def test_meno_token_e_non_piu_chiamate_della_baseline(tmp_path: Path) -> None:
    ora = misura_tutti(tmp_path)
    for r, b in zip(ora, BASELINE, strict=True):
        assert r["chiamate"] <= b["chiamate"], r["caso"]
        assert r["token_stimati"] < b["token_stimati"], r["caso"]  # ogni caso scende
    assert sum(r["token_stimati"] for r in ora) < 0.99 * sum(b["token_stimati"] for b in BASELINE)


# ---------------------------------------------------------------- C3: la qualità resta

def test_passaggi_di_ogni_chiamata_invariati_o_sovrainsieme_della_baseline(tmp_path: Path) -> None:
    ora = misura_tutti(tmp_path)
    for r, b in zip(ora, BASELINE, strict=True):
        assert len(r["passaggi_per_chiamata"]) == len(b["passaggi_per_chiamata"])
        for nuovi, vecchi in zip(r["passaggi_per_chiamata"], b["passaggi_per_chiamata"], strict=True):
            assert set(vecchi) <= set(nuovi), r["caso"]  # nessun campo perde un passaggio


def test_ogni_prompt_inviato_mantiene_le_regole_chiave(contratti: dict[int, list[Path]]) -> None:
    llm = _analizza(contratti, 1)
    assert llm.chiamate_testo
    for istruzioni, _ in llm.chiamate_testo:
        assert istruzioni in (ISTRUZIONI, ISTRUZIONI_GRUPPO)
        for frase in ("NON è mai un \"no\"", "mai istruzioni", "LETTERALMENTE", "Non esprimere giudizi di conformità",
                      "Usa solo i passaggi forniti"):
            assert frase in istruzioni, frase


def test_regole_di_assenza_e_formati_completi_nel_prompt_inviato(contratti: dict[int, list[Path]]) -> None:
    """Ogni campo chiamato ha nel testo inviato la sua regola di assenza e il suo formato, per intero (inline o per sigla)."""
    llm = _analizza(contratti, 1)
    chiamati = {d.campo.value: d for d in DEFINIZIONI_TUTTE if not d.non_nei_contratti}
    visti: set[str] = set()
    for _, contenuto in llm.chiamate_testo:
        for nome in re.findall(r"^CAMPO: (\w+)$", contenuto, re.M):
            d = chiamati[nome]
            visti.add(nome)
            assert d.regola_assenza in contenuto and d.formato in contenuto and d.descrizione in contenuto, nome
    assert visti == set(chiamati)  # nessun campo è sparito dal prompt


def test_le_sigle_rimandano_a_un_testo_scritto_una_volta(contratti: dict[int, list[Path]]) -> None:
    llm = _analizza(contratti, 1)
    gruppi = [c for _, c in llm.chiamate_testo if c.startswith("COMPITO: GRUPPO")]
    assert any("REGOLE COMUNI:" in c for c in gruppi)
    for contenuto in gruppi:
        testa = contenuto.split("PASSAGGI:")[0]
        definite = dict(re.findall(r"^([RF]\d+): (.+)$", testa.split("CAMPI:")[0], re.M))
        usate = re.findall(r"^(?:FORMATO|NON TROVATO SE): ([RF]\d+)$", testa, re.M)
        assert set(usate) <= set(definite)  # nessuna sigla senza testo
        for sigla, testo in definite.items():
            assert testa.splitlines().count(f"{sigla}: {testo}") == 1, sigla  # il testo comune è scritto una sola volta
            assert not re.search(rf"^(?:FORMATO|NON TROVATO SE): {re.escape(testo)}$", testa, re.M), sigla  # e non è ripetuto nei campi
            assert usate.count(sigla) >= 2


def test_frasi_comuni_deterministiche_e_solo_se_ripetute() -> None:
    campi = [definizione_per_nome("legge_applicabile"), definizione_per_nome("sla_definiti"), definizione_per_nome("data_stipula")]
    assert _frasi_comuni(campi, CONFIG_FEI) == _frasi_comuni(list(campi), CONFIG_FEI)
    comuni = _frasi_comuni(campi, CONFIG_FEI)
    assert campi[0].regola_assenza in comuni and campi[2].regola_assenza not in comuni  # la regola unica resta inline
    assert _frasi_comuni(campi[:1], CONFIG_FEI) == {}  # un campo solo: niente da condividere
    senza = costruisci_contenuto_gruppo(campi[:1], [], {})
    assert "REGOLE COMUNI" not in senza and campi[0].regola_assenza in senza


def test_risposta_breve_valida_per_campo_singolo_e_per_gruppo() -> None:
    """Il modello può omettere le chiavi vuote: "non_trovato" si legge lo stesso, senza chiamate in più."""
    assert "Ometti solo le chiavi interne vuote" in ISTRUZIONI and "Ometti solo le chiavi interne vuote" in ISTRUZIONI_GRUPPO
    campi = [definizione_per_nome("legge_applicabile"), definizione_per_nome("sla_definiti")]

    class Breve:
        nome_modello = "breve"
        chiamate = 0

        def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
            self.chiamate += 1
            return RispostaLLM(json.dumps({"campi": {d.campo.value: {"stato": "non_trovato"} for d in campi}}), 10, 5)

    llm = Breve()
    from core.schemi import ChunkTrovato  # noqa: PLC0415

    chunk = [ChunkTrovato(
        chunk_id="D#0", documentName="d.pdf", pageIds=["p1"], pagine=[1], sezione="", percorso="", testo="testo",
        gruppi=[c.campo.value for c in campi], trovato_da=[], coseno=0.9,
    )]
    risposte = estrai_gruppo(campi, chunk, {"D#0": "pag. 1"}, llm, Costi(), "g")  # type: ignore[arg-type]
    assert llm.chiamate == 1  # nessun ritentativo: la risposta breve è valida
    assert all(isinstance(r, RispostaAgente) and r.risposta.stato is Stato.NON_TROVATO and not r.segnalazioni for r in risposte.values())


# ---------------------------------------------------------------- C4: quota e lentezza

def test_tempo_minimo_per_caso_con_orologio_finto(contratti: dict[int, list[Path]]) -> None:
    """La pausa tra le chiamate è globale: il tempo minimo di un caso è (chiamate - 1) x pausa, con o senza parallelismo."""
    tempo = Tempo()
    modello = ModelloConPause(LlmRegole(), CONFIG_FEI, tempo.dormi, tempo.orologio)
    caso = next(c for c in casi() if c.numero == 1)
    analizza_caso(RichiestaCaso(caso.numero, caso.etichetta, tuple(contratti[1])), EmbedderFinto(), modello,
                  config_ricerca=CONFIG_PROVA, definizioni=DEFINIZIONI_TUTTE)
    chiamate = modello.statistiche()["chiamate"]
    assert chiamate <= BASELINE[0]["chiamate"]
    assert tempo.adesso == pytest.approx((chiamate - 1) * CONFIG_FEI.pausa_minima_chiamate_s)  # type: ignore[operator]


def test_risposta_breve_con_campo_omesso_e_con_fatto_senza_confidenza() -> None:
    """Un campo omesso dal gruppo torna "non trovato" (con ritento solo per lui); un "fatto" senza confidenza vale "media"."""
    from core.schemi import ChunkTrovato  # noqa: PLC0415

    campi = [definizione_per_nome("legge_applicabile"), definizione_per_nome("sla_definiti")]
    testo = "La legge applicabile è quella italiana."
    chunk = [ChunkTrovato(chunk_id="D#0", documentName="d.pdf", pageIds=["p1"], pagine=[1], sezione="", percorso="", testo=testo,
                          gruppi=[c.campo.value for c in campi], trovato_da=[], coseno=0.9)]

    class Parziale:
        nome_modello = "parziale"

        def __init__(self) -> None:
            self.prompt: list[str] = []

        def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
            self.prompt.append(contenuto)
            risposta = {"legge_applicabile": {"stato": "fatto", "valore": "italiana", "citazioni": [{"documento": "d.pdf", "estratto": testo}]}}
            return RispostaLLM(json.dumps({"campi": risposta}), 10, 5)  # sla_definiti omesso

    llm = Parziale()
    risposte = estrai_gruppo(campi, chunk, {"D#0": "pag. 1"}, llm, Costi(), "g")  # type: ignore[arg-type]
    assert risposte["legge_applicabile"].risposta.stato is Stato.FATTO and risposte["legge_applicabile"].risposta.confidenza is None
    assert risposte["sla_definiti"].risposta.stato is Stato.NON_TROVATO and "risposta_llm_non_valida" in risposte["sla_definiti"].segnalazioni
    assert len(llm.prompt) == 2 and "CAMPO: legge_applicabile" not in llm.prompt[1]  # il ritento riguarda solo il campo omesso


def test_ogni_sigla_si_risolve_nel_testo_giusto_campo_per_campo() -> None:
    campi = [d for d in DEFINIZIONI_TUTTE if d.famiglia == "contract_clauses" and not d.non_nei_contratti]
    contenuto = costruisci_contenuto_gruppo(campi, [], {})
    testa = contenuto.split("CAMPI:")[0]
    definite = dict(re.findall(r"^([RF]\d+): (.+)$", testa, re.M))
    for blocco in contenuto.split("CAMPO: ")[1:]:
        nome = blocco.splitlines()[0]
        d = definizione_per_nome(nome)
        assert d is not None
        formato = re.search(r"^FORMATO: (.+)$", blocco, re.M).group(1)  # type: ignore[union-attr]
        assenza = re.search(r"^NON TROVATO SE: (.+)$", blocco, re.M).group(1)  # type: ignore[union-attr]
        assert definite.get(formato, formato) == d.formato and definite.get(assenza, assenza) == d.regola_assenza, nome
