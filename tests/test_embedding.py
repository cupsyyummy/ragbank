"""Test dell'interfaccia di embedding, dell'adattatore e dell'embedder finto."""

import sys
import types
from collections.abc import Sequence
from typing import Any

import numpy as np
import pytest

from core.config import ConfigEmbedding
from core.embedding import EmbedderSentenceTransformers, ErroreEmbedding, normalizza
from tests.embedder_finto import EmbedderFinto


def test_normalizza_porta_a_norma_uno() -> None:
    matrice = normalizza([[3.0, 4.0], [0.0, 2.0]], 2, 2)
    assert matrice.dtype == np.float32
    assert np.allclose(np.linalg.norm(matrice, axis=1), 1.0)


@pytest.mark.parametrize("valore", [1e30, 1e-30, 1e300, 5e-320])
def test_normalizza_valori_estremi(valore: float) -> None:
    matrice = normalizza([[valore, valore]], 2, 1)
    assert np.allclose(np.linalg.norm(matrice, axis=1), 1.0)


def test_normalizza_lascia_nulle_le_righe_nulle() -> None:
    assert np.array_equal(normalizza([[0.0, 0.0]], 2, 1), np.zeros((1, 2), dtype=np.float32))


@pytest.mark.parametrize(
    ("vettori", "dimensione", "righe"),
    [([[1.0, 2.0]], 3, 1), ([[1.0, 2.0]], 2, 2), ([[np.nan, 1.0]], 2, 1), ([[np.inf, 1.0]], 2, 1)],
)
def test_normalizza_rifiuta_vettori_non_validi(vettori: Any, dimensione: int, righe: int) -> None:
    with pytest.raises(ErroreEmbedding):
        normalizza(vettori, dimensione, righe)


def test_embedder_finto_deterministico_e_normalizzato() -> None:
    embedder = EmbedderFinto()
    primo = embedder.codifica_passaggi(["durata del contratto", "canone"])
    secondo = embedder.codifica_passaggi(["durata del contratto", "canone"])
    assert np.array_equal(primo, secondo)
    assert np.allclose(np.linalg.norm(primo, axis=1), 1.0)


def test_embedder_finto_testi_simili_hanno_coseno_maggiore() -> None:
    embedder = EmbedderFinto(dimensione=64)
    query = embedder.codifica_query(["durata del contratto"])[0]
    vicino, lontano = embedder.codifica_passaggi(["la durata del contratto", "canone mensile"])
    assert float(query @ vicino) > float(query @ lontano)


class _ModelloFinto:
    """Sostituto di SentenceTransformer che registra le chiamate."""

    ultimo: "_ModelloFinto"

    def __init__(
        self,
        nome: str,
        device: str | None = None,
        revision: str | None = None,
        model_kwargs: dict[str, Any] | None = None,
    ) -> None:
        self.nome = nome
        self.device = device
        self.revision = revision
        self.model_kwargs = model_kwargs
        self.chiamate: list[dict[str, Any]] = []
        self.deprecato_usato = False
        _ModelloFinto.ultimo = self

    def get_embedding_dimension(self) -> int:
        return 3

    def get_sentence_embedding_dimension(self) -> int:
        self.deprecato_usato = True
        return 3

    def encode(self, testi: Sequence[str], **opzioni: Any) -> Any:
        self.chiamate.append({"testi": list(testi), **opzioni})
        return np.array([[1.0, 1.0, 0.0]] * len(testi))


class _TipoFinto:
    """Sostituto di torch.dtype."""

    def __init__(self, nome: str, decimale: bool) -> None:
        self.nome = nome
        self.is_floating_point = decimale

    def __repr__(self) -> str:
        return f"torch.{self.nome}"


@pytest.fixture
def libreria_finta(monkeypatch: pytest.MonkeyPatch) -> None:
    """Installa moduli sentence_transformers e torch finti: i test non usano le librerie vere."""
    modulo = types.ModuleType("sentence_transformers")
    modulo.SentenceTransformer = _ModelloFinto  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", modulo)
    torch_finto = types.ModuleType("torch")
    torch_finto.dtype = _TipoFinto  # type: ignore[attr-defined]
    for nome, decimale in (("float32", True), ("bfloat16", True), ("int8", False)):
        setattr(torch_finto, nome, _TipoFinto(nome, decimale))
    monkeypatch.setitem(sys.modules, "torch", torch_finto)


def test_adattatore_passa_configurazione_e_normalizza(libreria_finta: None) -> None:
    cfg = ConfigEmbedding(
        modello="modello-prova", revisione=None, batch_size=7, prompt_query="q: ", dispositivo="cpu"
    )
    embedder = EmbedderSentenceTransformers(cfg)
    vettori = embedder.codifica_query(["uno", "due"])
    chiamata = _ModelloFinto.ultimo.chiamate[-1]
    assert embedder.nome_modello == "modello-prova"
    assert embedder.dimensione == 3
    assert _ModelloFinto.ultimo.device == "cpu"
    assert chiamata["prompt"] == "q: "
    assert chiamata["batch_size"] == 7
    assert chiamata["normalize_embeddings"] is True
    assert vettori.shape == (2, 3)
    assert np.allclose(np.linalg.norm(vettori, axis=1), 1.0)


def test_adattatore_prompt_passaggi(libreria_finta: None) -> None:
    embedder = EmbedderSentenceTransformers(ConfigEmbedding(modello="m", prompt_passaggi="p: "))
    embedder.codifica_passaggi(["testo"])
    assert _ModelloFinto.ultimo.chiamate[-1]["prompt"] == "p: "


def test_adattatore_lista_vuota_non_chiama_il_modello(libreria_finta: None) -> None:
    embedder = EmbedderSentenceTransformers(ConfigEmbedding(modello="m"))
    assert embedder.codifica_passaggi([]).shape == (0, 3)
    assert _ModelloFinto.ultimo.chiamate == []


def test_adattatore_usa_il_metodo_non_deprecato(libreria_finta: None) -> None:
    EmbedderSentenceTransformers(ConfigEmbedding(modello="m"))
    assert _ModelloFinto.ultimo.deprecato_usato is False


def test_revisione_passata_e_salvata_nel_nome(libreria_finta: None) -> None:
    commit = "a" * 40
    embedder = EmbedderSentenceTransformers(ConfigEmbedding(modello="m", revisione=commit))
    assert _ModelloFinto.ultimo.revision == commit
    assert embedder.nome_modello == f"m@{commit}"
    senza = EmbedderSentenceTransformers(ConfigEmbedding(modello="m", revisione=None))
    assert senza.nome_modello == "m"
    assert _ModelloFinto.ultimo.revision is None


def test_tipo_di_dati_float32_predefinito(libreria_finta: None) -> None:
    EmbedderSentenceTransformers(ConfigEmbedding(modello="m"))
    assert repr(_ModelloFinto.ultimo.model_kwargs["dtype"]) == "torch.float32"


@pytest.mark.parametrize("revisione", ["main", "v1.0", "abc123", "A" * 40])
def test_revisione_che_non_e_un_commit_rifiutata(libreria_finta: None, revisione: str) -> None:
    with pytest.raises(ErroreEmbedding):
        EmbedderSentenceTransformers(ConfigEmbedding(modello="m", revisione=revisione))


def test_tipo_di_dati_non_decimale_rifiutato(libreria_finta: None) -> None:
    with pytest.raises(ErroreEmbedding):
        EmbedderSentenceTransformers(ConfigEmbedding(modello="m", tipo_dati="int8"))


def test_tipo_di_dati_del_modello(libreria_finta: None) -> None:
    EmbedderSentenceTransformers(ConfigEmbedding(modello="m", tipo_dati=None))
    assert _ModelloFinto.ultimo.model_kwargs == {}


def test_tipo_di_dati_non_valido(libreria_finta: None) -> None:
    with pytest.raises(ErroreEmbedding):
        EmbedderSentenceTransformers(ConfigEmbedding(modello="m", tipo_dati="float_inesistente"))


def test_configurazione_predefinita_granite() -> None:
    cfg = ConfigEmbedding()
    assert cfg.modello == "ibm-granite/granite-embedding-311m-multilingual-r2"
    assert cfg.revisione == "44399559930365213510b1ee2eb15ded83374f0e"
    assert cfg.prompt_query is None
