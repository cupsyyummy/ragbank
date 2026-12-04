"""Costruzione delle sezioni e del percorso gerarchico dei titoli."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from core.chunking.paragrafi import costruisci_blocchi
from core.chunking.tipi import Blocco, Frammento, RigaClassificata, Sezione, TipoBlocco, TipoRiga
from core.config import ConfigChunking


@dataclass
class _SezioneGrezza:
    """Titolo e righe di una sezione in costruzione."""

    titolo: RigaClassificata | None
    percorso: tuple[str, ...] = field(repr=False)
    righe: list[RigaClassificata] = field(default_factory=list, repr=False)


def costruisci_sezioni(
    righe: Sequence[RigaClassificata], norma: float, cfg: ConfigChunking
) -> list[Sezione]:
    """Divide le righe per titolo e scarta i titoli che hanno solo sottosezioni."""
    grezze = _dividi_per_titolo(righe)
    sezioni = [_sezione_da_grezza(grezza, norma, cfg) for grezza in grezze]
    return _tieni_con_contenuto(sezioni)


def _dividi_per_titolo(righe: Sequence[RigaClassificata]) -> list[_SezioneGrezza]:
    """Crea una sezione per titolo, mantenendo la pila dei titoli aperti."""
    pila: list[RigaClassificata] = []
    grezze = [_SezioneGrezza(None, ())]
    for riga in righe:
        if riga.tipo is not TipoRiga.TITOLO:
            grezze[-1].righe.append(riga)
            continue
        while pila and pila[-1].livello >= riga.livello:
            pila.pop()
        pila.append(riga)
        grezze.append(_SezioneGrezza(riga, tuple(voce.riga.testo for voce in pila)))
    return grezze


def _sezione_da_grezza(grezza: _SezioneGrezza, norma: float, cfg: ConfigChunking) -> Sezione:
    """Costruisce i blocchi della sezione."""
    blocchi = tuple(costruisci_blocchi(grezza.righe, norma, cfg))
    if grezza.titolo is None:
        return Sezione("", (), 0, blocchi)
    riga = grezza.titolo.riga
    blocco_titolo = Blocco(TipoBlocco.PARAGRAFO, (Frammento(riga.testo, riga.pagina),))
    return Sezione(riga.testo, grezza.percorso, grezza.titolo.livello, blocchi, blocco_titolo)


def _tieni_con_contenuto(sezioni: Sequence[Sezione]) -> list[Sezione]:
    """Tiene le sezioni con testo; i titoli padre senza testo passano alla sezione figlia."""
    risultato: list[Sezione] = []
    padri: list[Blocco] = []
    for i, sezione in enumerate(sezioni):
        if sezione.blocchi:
            risultato.append(replace(sezione, titoli_padre=tuple(padri)))
            padri = []
        elif sezione.blocco_titolo is not None and _ha_figli(sezioni, i):
            padri.append(sezione.blocco_titolo)
        elif sezione.blocco_titolo is not None:
            risultato.append(
                replace(
                    sezione,
                    blocchi=(sezione.blocco_titolo,),
                    solo_titolo=True,
                    titoli_padre=tuple(padri),
                )
            )
            padri = []
    return risultato


def _ha_figli(sezioni: Sequence[Sezione], i: int) -> bool:
    """Vero se la sezione successiva è di livello più profondo."""
    return i + 1 < len(sezioni) and sezioni[i + 1].livello > sezioni[i].livello
