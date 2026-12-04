"""Famiglie di campi: query ufficiali, verifica delle query ricevute e tipi di documento attesi."""

import hashlib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from core.config import CONFIG_RICERCA, ConfigTipiDocumento
from core.schemi import Avviso, CodiceAvviso, GruppoQuery

_NON_ALFANUMERICO = re.compile(r"[\W_]+")


class ErroreFamiglie(ValueError):
    """File delle famiglie mancante o non valido."""


class _FamigliaFile(BaseModel):
    """Una famiglia come scritta in config/famiglie.json."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nome: Annotated[str, Field(min_length=1)]
    query: Annotated[list[Annotated[str, Field(min_length=1)]], Field(min_length=1)]
    tipi_attesi: list[Annotated[str, Field(min_length=1)]] = []


class _FileFamiglie(BaseModel):
    """Contenuto di config/famiglie.json."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    famiglie: Annotated[list[_FamigliaFile], Field(min_length=1)]

    @model_validator(mode="after")
    def _nomi_unici(self) -> "_FileFamiglie":
        """Rifiuta due famiglie con lo stesso nome."""
        nomi = [famiglia.nome for famiglia in self.famiglie]
        if len(nomi) != len(set(nomi)):
            raise ValueError("nome di famiglia duplicato")
        return self


@dataclass(frozen=True)
class Famiglia:
    """Famiglia di campi del form; i nomi di tipo sono già puliti come i documentType (A32)."""

    nome: str
    query: tuple[str, ...]
    tipi_attesi: tuple[str, ...]


@dataclass(frozen=True)
class CatalogoFamiglie:
    """Famiglie note e hash delle loro query ufficiali."""

    famiglie: tuple[Famiglia, ...]
    hash_query: str
    _per_nome: dict[str, Famiglia] = field(repr=False, compare=False, default_factory=dict)

    def __post_init__(self) -> None:
        self._per_nome.update({famiglia.nome: famiglia for famiglia in self.famiglie})

    def famiglia(self, nome: str) -> Famiglia | None:
        """La famiglia con questo nome, se è nota."""
        return self._per_nome.get(nome)


def crea_catalogo(
    famiglie: Sequence[Famiglia], cfg: ConfigTipiDocumento = CONFIG_RICERCA.tipi_documento
) -> CatalogoFamiglie:
    """Catalogo con i nomi di tipo puliti e l'hash delle query ufficiali."""
    pulite = tuple(
        Famiglia(f.nome, tuple(f.query), tuple(pulisci_tipo(t, cfg) for t in f.tipi_attesi))
        for f in famiglie
    )
    return CatalogoFamiglie(pulite, hash_gruppi([(f.nome, f.query) for f in pulite]))


def carica_famiglie(
    percorso: Path = CONFIG_RICERCA.percorso_famiglie,
    cfg: ConfigTipiDocumento = CONFIG_RICERCA.tipi_documento,
) -> CatalogoFamiglie:
    """Legge e valida il file delle famiglie."""
    try:
        dati = _FileFamiglie.model_validate_json(percorso.read_bytes())
    except (OSError, ValidationError) as errore:
        raise ErroreFamiglie(f"file delle famiglie non valido: {percorso.name}") from errore
    return crea_catalogo(
        [Famiglia(f.nome, tuple(f.query), tuple(f.tipi_attesi)) for f in dati.famiglie], cfg
    )


# ---------------------------------------------------------------- query ufficiali (B20)


def hash_gruppi(gruppi: Sequence[tuple[str, Sequence[str]]]) -> str:
    """SHA-256 del JSON canonico: ignora l'ordine di gruppi e query, normalizza gli spazi."""
    canonico = sorted(
        [nome, sorted(" ".join(query.split()) for query in elenco)] for nome, elenco in gruppi
    )
    testo = json.dumps(canonico, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def verifica_query_ufficiali(
    gruppi: Sequence[GruppoQuery], catalogo: CatalogoFamiglie
) -> tuple[bool, list[Avviso]]:
    """Vero se le query coincidono con quelle ufficiali; altrimenti avvisi che spiegano perché.

    Non blocca la ricerca. Gli avvisi contengono solo nomi di gruppi e conteggi, mai le query.
    """
    if hash_gruppi([(g.nome, g.query) for g in gruppi]) == catalogo.hash_query:
        return True, []
    avvisi: list[Avviso] = []
    conteggi = Counter(gruppo.nome for gruppo in gruppi)
    for nome in sorted(nome for nome, volte in conteggi.items() if volte > 1):
        avvisi.append(_avviso(CodiceAvviso.GRUPPO_DUPLICATO, f"gruppo ripetuto: {nome}"))
    for nome in sorted(nome for nome in conteggi if catalogo.famiglia(nome) is None):
        avvisi.append(_avviso(CodiceAvviso.GRUPPO_SCONOSCIUTO, f"gruppo non tra le famiglie: {nome}"))
    mancanti = [f.nome for f in catalogo.famiglie if f.nome not in conteggi]
    if mancanti:
        avvisi.append(
            _avviso(CodiceAvviso.FAMIGLIE_MANCANTI, f"famiglie assenti: {', '.join(mancanti)}")
        )
    for gruppo in sorted(gruppi, key=lambda g: g.nome):
        famiglia = catalogo.famiglia(gruppo.nome)
        if famiglia is not None and conteggi[gruppo.nome] == 1:
            if hash_gruppi([(gruppo.nome, gruppo.query)]) != hash_gruppi(
                [(famiglia.nome, famiglia.query)]
            ):
                avvisi.append(
                    _avviso(CodiceAvviso.QUERY_DIVERSE, f"query diverse da quelle ufficiali: {gruppo.nome}")
                )
    avvisi.insert(0, _avviso(CodiceAvviso.QUERY_NON_UFFICIALI, "le query non sono quelle ufficiali"))
    return False, avvisi


def _avviso(codice: CodiceAvviso, messaggio: str) -> Avviso:
    """Avviso di ricerca, senza documento né pagina."""
    return Avviso(codice=codice, messaggio=messaggio)


# ---------------------------------------------------------------- tipi di documento (A32)


def pulisci_tipo(testo: str, cfg: ConfigTipiDocumento = CONFIG_RICERCA.tipi_documento) -> str:
    """Nome di tipo confrontabile: minuscole, senza accenti né punteggiatura, senza estensione
    e senza il prefisso dell'allegato ("All. F - Polizze.pdf" → "polizze")."""
    senza_accenti = "".join(
        c for c in unicodedata.normalize("NFKD", testo.casefold()) if not unicodedata.combining(c)
    )
    parole = _NON_ALFANUMERICO.sub(" ", senza_accenti).split()
    if parole and parole[-1] in cfg.estensioni:
        parole = parole[:-1]
    if (
        len(parole) >= 2
        and parole[0] in cfg.parole_allegato
        and len(parole[1]) <= cfg.max_caratteri_lettera_allegato
    ):
        parole = parole[2:]
    return " ".join(parole)


def e_tipo_atteso(
    document_type: str,
    tipi_attesi: Sequence[str],
    cfg: ConfigTipiDocumento = CONFIG_RICERCA.tipi_documento,
) -> bool:
    """Vero se il nome pulito contiene un nome di tipo atteso come sequenza di parole intere.

    I tipi attesi devono essere già puliti (lo fa crea_catalogo). Tipo vuoto: nessuna preferenza.
    """
    nome = pulisci_tipo(document_type, cfg)
    if not nome:
        return False
    return any(tipo and f" {tipo} " in f" {nome} " for tipo in tipi_attesi)
