"""Blocchi di contenuto di un documento sintetico, con i valori del gold che contengono."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Valore:
    """Valore di un campo contenuto in un blocco; estratto = frase esatta presente nel testo."""

    famiglia: str
    campo: str
    valore: str
    estratto: str


@dataclass(frozen=True)
class Titolo:
    """Titolo di sezione; numerato su due righe ("12." e poi il titolo) se due_righe."""

    testo: str
    numero: str | None = None
    due_righe: bool = True
    valori: tuple[Valore, ...] = ()


@dataclass(frozen=True)
class Paragrafo:
    """Paragrafo di testo; con rumore riceve qualche errore OCR (mai nei valori del gold)."""

    testo: str
    valori: tuple[Valore, ...] = ()
    rumore: bool = False


@dataclass(frozen=True)
class Elenco:
    """Elenco puntato, una voce per riga (o più righe se lunga)."""

    voci: tuple[str, ...]
    valori: tuple[Valore, ...] = ()


@dataclass(frozen=True)
class Modulo:
    """Coppia etichetta-valore del modulo: etichetta in maiuscolo, poi ": valore"."""

    etichetta: str
    valore: str
    valori: tuple[Valore, ...] = ()


@dataclass(frozen=True)
class Caselle:
    """Domanda breve con caselle: "[X] Sì [ ] No"."""

    domanda: str
    opzioni: tuple[str, ...]
    scelte: frozenset[int]
    valori: tuple[Valore, ...] = ()


@dataclass(frozen=True)
class Tabella:
    """Tabella: celle della stessa riga alla stessa altezza; celle brevi."""

    righe: tuple[tuple[str, ...], ...]
    valori: tuple[Valore, ...] = ()


@dataclass(frozen=True)
class Riga:
    """Riga isolata (per esempio "TRA", "E", una firma)."""

    testo: str
    valori: tuple[Valore, ...] = ()


@dataclass(frozen=True)
class Indice:
    """Pagina di indice: le voci sono i titoli numerati del documento, con la loro pagina."""


@dataclass(frozen=True)
class NuovaPagina:
    """Forza l'inizio di una pagina nuova."""


Blocco = Titolo | Paragrafo | Elenco | Modulo | Caselle | Tabella | Riga | Indice | NuovaPagina


@dataclass(frozen=True)
class Documento:
    """Documento sintetico: nome del file (= documentType, A32) e blocchi."""

    documentId: str
    nome: str
    blocchi: tuple[Blocco, ...]
    intestazione: str | None = None
    tipo: str | None = field(default=None)  # None: il tipo è il nome del file

    @property
    def document_type(self) -> str:
        """documentType come lo produce il flusso OCR: il nome del file."""
        return self.nome if self.tipo is None else self.tipo
