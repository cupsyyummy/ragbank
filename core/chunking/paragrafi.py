"""Ricostruzione di paragrafi e blocchi indivisibili dalle righe visive."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from core.chunking.geometria import spazio_verticale, stessa_altezza
from core.chunking.tipi import Blocco, Frammento, RigaClassificata, TipoBlocco, TipoRiga
from core.config import ConfigChunking
from core.schemi import RigaNormalizzata

FINE_FRASE = (".", ";", ":", "?")
SEPARATORE_CELLE = " | "


@dataclass
class _Unita:
    """Paragrafo, voce o coppia in costruzione."""

    tipo: TipoBlocco
    frammenti: list[Frammento] = field(default_factory=list, repr=False)
    ultima: RigaNormalizzata | None = field(default=None, repr=False)
    prima: RigaNormalizzata | None = field(default=None, repr=False)


def calcola_norma(righe: Sequence[RigaNormalizzata]) -> float:
    """Mediana inferiore degli spazi verticali positivi tra righe della stessa pagina.

    La mediana inferiore evita che, con poche righe, un solo stacco alzi la norma.
    """
    spazi = [
        spazio
        for prima, seconda in zip(righe, righe[1:])
        if (spazio := spazio_verticale(prima, seconda)) is not None and spazio > 0
    ]
    return statistics.median_low(spazi) if spazi else 0.0


def costruisci_blocchi(
    righe: Sequence[RigaClassificata], norma: float, cfg: ConfigChunking
) -> list[Blocco]:
    """Unisce le righe in blocchi, tenendo insieme coppie, elenchi, caselle e tabelle."""
    return _raggruppa(_costruisci_unita(righe, norma, cfg), norma, cfg)


def chiude_frase(testo: str, cfg: ConfigChunking) -> bool:
    """Vero se il testo termina una frase e non con un'abbreviazione nota."""
    if not testo.endswith(FINE_FRASE):
        return False
    ultima_parola = testo.split()[-1].casefold().lstrip("([")
    return ultima_parola not in cfg.abbreviazioni


def nuovo_paragrafo(
    precedente: RigaNormalizzata, riga: RigaNormalizzata, norma: float, cfg: ConfigChunking
) -> bool:
    """Applica le regole di spazio verticale e punteggiatura."""
    spazio = spazio_verticale(precedente, riga)
    soglia = max(norma * cfg.fattore_spazio_verticale, cfg.spazio_verticale_min)
    if spazio is not None and spazio > soglia:
        return True
    iniziale = riga.testo[0]
    return chiude_frase(precedente.testo, cfg) and (iniziale.isupper() or iniziale.isdigit())


def _costruisci_unita(
    righe: Sequence[RigaClassificata], norma: float, cfg: ConfigChunking
) -> list[_Unita]:
    """Prima passata: una unità per paragrafo, voce, casella, coppia o tabella."""
    unita: list[_Unita] = []
    i = 0
    while i < len(righe):
        corrente = righe[i]
        if corrente.tipo is TipoRiga.TABELLA:
            fine = _fine_gruppo_tabella(righe, i)
            unita.append(_unita_tabella(righe[i:fine], cfg))
            i = fine
        elif corrente.tipo is TipoRiga.ETICHETTA:
            valore = _riga_valore(righe, i)
            unita.append(_unita_coppia(corrente, valore))
            i += 2 if valore is not None else 1
        elif corrente.tipo in (TipoRiga.CASELLA, TipoRiga.ELENCO):
            unita.append(_unita_voce(corrente))
            i += 1
        else:
            prima_di_casella = _apre_domanda(righe, i, norma, cfg)
            _aggiungi_testo(unita, corrente.riga, norma, cfg, prima_di_casella)
            i += 1
    return unita


def _apre_domanda(
    righe: Sequence[RigaClassificata], i: int, norma: float, cfg: ConfigChunking
) -> bool:
    """Vero se dalla riga i parte un testo breve, senza stacchi, che finisce sopra le caselle."""
    parole = 0
    j = i
    while j < len(righe) and righe[j].tipo is TipoRiga.TESTO:
        parole += len(righe[j].riga.testo.split())
        if parole > cfg.max_parole_domanda_breve:
            return False
        if j > i and nuovo_paragrafo(righe[j - 1].riga, righe[j].riga, norma, cfg):
            return False
        j += 1
    if j == i or j >= len(righe) or righe[j].tipo is not TipoRiga.CASELLA:
        return False
    return not righe[j - 1].riga.testo.endswith((".", ";"))


def _unita_voce(corrente: RigaClassificata) -> _Unita:
    """Crea una casella o una voce, anche con il testo sulla pagina successiva."""
    tipo = TipoBlocco.CASELLE if corrente.tipo is TipoRiga.CASELLA else TipoBlocco.ELENCO
    unita = _nuova_unita(tipo, corrente.riga)
    if corrente.seconda is not None:
        _accoda(unita, corrente.seconda)
    return unita


def _aggiungi_testo(
    unita: list[_Unita],
    riga: RigaNormalizzata,
    norma: float,
    cfg: ConfigChunking,
    prima_di_casella: bool = False,
) -> None:
    """Continua l'unità aperta oppure inizia un nuovo paragrafo."""
    if unita and _puo_continuare(unita[-1], riga, norma, cfg, prima_di_casella):
        _accoda(unita[-1], riga)
    else:
        unita.append(_nuova_unita(TipoBlocco.PARAGRAFO, riga))


def _puo_continuare(
    unita: _Unita,
    riga: RigaNormalizzata,
    norma: float,
    cfg: ConfigChunking,
    prima_di_casella: bool = False,
) -> bool:
    """Vero se la riga prosegue l'unità aperta.

    Una riga subito sopra una casella è la sua domanda: dopo una coppia, una voce o una
    casella la prosegue solo se la frase è rimasta sospesa o se la riga è rientrata.
    """
    if unita.tipo is TipoBlocco.TABELLA or unita.ultima is None:
        return False
    if nuovo_paragrafo(unita.ultima, riga, norma, cfg):
        return False
    if unita.tipo is TipoBlocco.PARAGRAFO:
        return True
    sospesa = unita.ultima.testo.split()[-1].casefold() in cfg.parole_sospese
    if prima_di_casella:
        return sospesa or _e_rientrata(unita, riga, cfg)
    if riga.testo[0].islower() or sospesa:
        return True
    if unita.tipo is TipoBlocco.COPPIA:
        return len(riga.testo.split()) <= cfg.max_parole_continuazione_valore
    return _e_rientrata(unita, riga, cfg)


def _e_rientrata(unita: _Unita, riga: RigaNormalizzata, cfg: ConfigChunking) -> bool:
    """Vero se la riga è più a destra dell'inizio della voce."""
    if unita.prima is None or unita.prima.left is None or riga.left is None:
        return False
    return riga.left > unita.prima.left + cfg.tolleranza_colonna_tabella


def _nuova_unita(tipo: TipoBlocco, riga: RigaNormalizzata) -> _Unita:
    """Crea un'unità con la sua prima riga."""
    return _Unita(tipo, [Frammento(riga.testo, riga.pagina)], riga, riga)


def _accoda(unita: _Unita, riga: RigaNormalizzata) -> None:
    """Aggiunge una riga, ricomponendo le parole sillabate a fine riga."""
    ultimo = unita.frammenti[-1]
    if not _e_sillabata(ultimo.testo, riga.testo):
        unita.frammenti.append(Frammento(riga.testo, riga.pagina))
    elif riga.pagina == ultimo.pagina:
        unita.frammenti[-1] = replace(ultimo, testo=ultimo.testo[:-1] + riga.testo)
    else:
        _ricomponi_tra_pagine(unita, ultimo, riga)
    unita.ultima = riga


def _ricomponi_tra_pagine(unita: _Unita, ultimo: Frammento, riga: RigaNormalizzata) -> None:
    """La parola resta sulla pagina iniziale; il resto della riga sulla pagina nuova."""
    parola, *resto = riga.testo.split(maxsplit=1)
    unita.frammenti[-1] = replace(
        ultimo, testo=ultimo.testo[:-1] + parola, pagina_fine=riga.pagina
    )
    if resto:
        unita.frammenti.append(Frammento(resto[0], riga.pagina))


def _e_sillabata(testo: str, successivo: str) -> bool:
    """Vero per "contrat-" seguito da una riga che inizia in minuscolo."""
    return (
        len(testo) >= 2
        and testo.endswith("-")
        and testo[-2].isalpha()
        and successivo[0].islower()
    )


def _riga_valore(righe: Sequence[RigaClassificata], i: int) -> RigaClassificata | None:
    """Riga di valore che segue l'etichetta in posizione i."""
    if i + 1 < len(righe) and righe[i + 1].tipo is TipoRiga.VALORE:
        return righe[i + 1]
    return None


def _unita_coppia(etichetta: RigaClassificata, valore: RigaClassificata | None) -> _Unita:
    """Crea la coppia etichetta-valore."""
    unita = _nuova_unita(TipoBlocco.COPPIA, etichetta.riga)
    if valore is not None:
        unita.frammenti.append(Frammento(valore.riga.testo, valore.riga.pagina, "\n"))
        unita.ultima = valore.riga
    return unita


def _fine_gruppo_tabella(righe: Sequence[RigaClassificata], inizio: int) -> int:
    """Indice dopo l'ultima riga della stessa tabella."""
    gruppo = righe[inizio].gruppo_tabella
    fine = inizio
    while fine < len(righe) and righe[fine].gruppo_tabella == gruppo:
        fine += 1
    return fine


def _unita_tabella(righe: Sequence[RigaClassificata], cfg: ConfigChunking) -> _Unita:
    """Una riga di testo per ogni riga visiva, con le celle ordinate da sinistra."""
    visive: list[list[RigaNormalizzata]] = []
    for classificata in righe:
        riga = classificata.riga
        if visive and stessa_altezza(visive[-1][0], riga, cfg.tolleranza_top_tabella):
            visive[-1].append(riga)
        else:
            visive.append([riga])
    frammenti = [
        Frammento(
            SEPARATORE_CELLE.join(c.testo for c in sorted(celle, key=lambda c: c.left or 0.0)),
            celle[0].pagina,
            "\n",
        )
        for celle in visive
    ]
    return _Unita(TipoBlocco.TABELLA, frammenti, righe[-1].riga, righe[0].riga)


def _raggruppa(unita: Sequence[_Unita], norma: float, cfg: ConfigChunking) -> list[Blocco]:
    """Seconda passata: unisce frase introduttiva, voci e caselle."""
    aperti: list[_Unita] = []
    for corrente in unita:
        if corrente.tipo in (TipoBlocco.ELENCO, TipoBlocco.CASELLE) and aperti:
            if _si_aggancia(aperti[-1], corrente, norma, cfg):
                aperti[-1].tipo = corrente.tipo
                aperti[-1].frammenti.extend(_con_a_capo(corrente.frammenti))
                continue
        aperti.append(
            _Unita(corrente.tipo, list(corrente.frammenti), corrente.ultima, corrente.prima)
        )
    return [Blocco(u.tipo, tuple(u.frammenti)) for u in aperti]


def _si_aggancia(
    precedente: _Unita, voce: _Unita, norma: float, cfg: ConfigChunking
) -> bool:
    """Vero se la voce continua un elenco o segue la sua frase introduttiva."""
    if precedente.tipo is voce.tipo:
        return True
    if precedente.tipo is not TipoBlocco.PARAGRAFO:
        return False
    if precedente.frammenti[-1].testo.endswith((":", "?")):
        return True
    return voce.tipo is TipoBlocco.CASELLE and _e_domanda_breve(precedente, voce, norma, cfg)


def _e_domanda_breve(
    precedente: _Unita, voce: _Unita, norma: float, cfg: ConfigChunking
) -> bool:
    """Testo breve senza punto finale, anche su più righe, subito sopra le caselle."""
    testo = precedente.frammenti[-1].testo
    if testo.endswith((".", ";")):
        return False
    parole = sum(len(frammento.testo.split()) for frammento in precedente.frammenti)
    if parole > cfg.max_parole_domanda_breve:
        return False
    if precedente.ultima is None or voce.prima is None:
        return False
    spazio = spazio_verticale(precedente.ultima, voce.prima)
    soglia = max(norma * cfg.fattore_spazio_verticale, cfg.spazio_verticale_min)
    return spazio is None or spazio <= soglia


def _con_a_capo(frammenti: Sequence[Frammento]) -> list[Frammento]:
    """Fa iniziare la voce su una riga nuova."""
    primo = replace(frammenti[0], separatore="\n")
    return [primo, *frammenti[1:]]
