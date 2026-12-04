"""Tipi interni del chunking. Il testo resta fuori da repr per non finire nei log."""

from dataclasses import dataclass, field
from enum import StrEnum

from core.schemi import Layout, RigaNormalizzata


class TipoRiga(StrEnum):
    """Ruolo di una riga visiva."""

    TESTO = "testo"
    TITOLO = "titolo"
    ETICHETTA = "etichetta"
    VALORE = "valore"
    ELENCO = "elenco"
    CASELLA = "casella"
    TABELLA = "tabella"


class TipoBlocco(StrEnum):
    """Unità che non viene mai spezzata, salvo i paragrafi oltre il massimo."""

    PARAGRAFO = "paragrafo"
    ELENCO = "elenco"
    COPPIA = "coppia"
    CASELLE = "caselle"
    TABELLA = "tabella"


@dataclass(frozen=True)
class RigaClassificata:
    """Riga con il suo ruolo; livello vale solo per i titoli."""

    riga: RigaNormalizzata
    tipo: TipoRiga
    livello: int = 0
    gruppo_tabella: int | None = None
    seconda: RigaNormalizzata | None = None  # testo della voce sulla pagina successiva


@dataclass(frozen=True)
class Frammento:
    """Porzione di testo su una pagina, con il separatore dal frammento precedente."""

    testo: str = field(repr=False)
    pagina: int
    separatore: str = " "
    pagina_fine: int | None = None  # valorizzata se una parola sillabata cambia pagina


@dataclass(frozen=True)
class Blocco:
    """Gruppo di frammenti; continua indica una frase dello stesso paragrafo."""

    tipo: TipoBlocco
    frammenti: tuple[Frammento, ...] = field(repr=False)
    continua: bool = False

    @property
    def pagine(self) -> set[int]:
        """Pagine toccate dal blocco."""
        numeri = {frammento.pagina for frammento in self.frammenti}
        numeri.update(f.pagina_fine for f in self.frammenti if f.pagina_fine is not None)
        return numeri


@dataclass(frozen=True)
class Sezione:
    """Contenuto sotto un titolo, con il percorso gerarchico dei titoli."""

    titolo: str = field(repr=False)
    percorso: tuple[str, ...] = field(repr=False)
    livello: int
    blocchi: tuple[Blocco, ...] = field(repr=False)
    blocco_titolo: Blocco | None = field(default=None, repr=False)
    solo_titolo: bool = False
    titoli_padre: tuple[Blocco, ...] = field(default=(), repr=False)  # titoli senza testo proprio


@dataclass(frozen=True)
class ParteChunk:
    """Contenuto di un chunk prima della creazione dei metadati."""

    blocchi: tuple[Blocco, ...] = field(repr=False)
    sezione: Sezione = field(repr=False)
    parte: str | None
    layout: Layout
