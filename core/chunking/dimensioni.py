"""Regole di dimensione: chunk unico, unione delle sezioni corte, divisione con overlap."""

import re
from collections.abc import Sequence

from core.chunking.contatore import ContatoreToken
from core.chunking.layout import layout_di
from core.chunking.paragrafi import chiude_frase
from core.chunking.tipi import Blocco, Frammento, ParteChunk, Sezione, TipoBlocco
from core.config import ConfigChunking
from core.schemi import CodiceAvviso

SEPARATORE_PERCORSO = " › "
RE_MARCATORE = re.compile(r"\[pag\. \d+\] ")

ParolaPagina = tuple[str, int, int | None]


def renderizza(blocchi: Sequence[Blocco]) -> str:
    """Compone il testo, inserendo "[pag. N]" nel punto in cui cambia pagina."""
    parti: list[str] = []
    pagina_corrente: int | None = None
    for i, blocco in enumerate(blocchi):
        if i > 0:
            parti.append(" " if blocco.continua else "\n")
        for j, frammento in enumerate(blocco.frammenti):
            if j > 0:
                parti.append(frammento.separatore)
            if pagina_corrente is not None and frammento.pagina != pagina_corrente:
                parti.append(f"[pag. {frammento.pagina}] ")
            parti.append(frammento.testo)
            pagina_corrente = frammento.pagina
    return "".join(parti)


def testo_indicizzato(percorso: str, testo: str, cfg: ConfigChunking) -> str:
    """Testo da indicizzare: percorso dei titoli più testo del chunk."""
    corpo = testo if cfg.marcatori_in_indice else RE_MARCATORE.sub("", testo)
    return f"{percorso}\n{corpo}"


def percorso_di(radice: str, sezione: Sezione) -> str:
    """Percorso leggibile: radice del documento e titoli della sezione."""
    voci = [voce for voce in (radice, *sezione.percorso) if voce]
    return SEPARATORE_PERCORSO.join(voci)


def blocchi_di(sezioni: Sequence[Sezione]) -> list[Blocco]:
    """Blocchi di più sezioni; dalla seconda in poi i titoli restano nel testo."""
    risultato: list[Blocco] = []
    for i, sezione in enumerate(sezioni):
        if i > 0:
            risultato.extend(sezione.titoli_padre)
            if sezione.blocco_titolo is not None and not sezione.solo_titolo:
                risultato.append(sezione.blocco_titolo)
        risultato.extend(sezione.blocchi)
    return risultato


def unisci_corte(
    sezioni: Sequence[Sezione], radice: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> list[list[Sezione]]:
    """Unisce le sezioni sotto il minimo alla successiva o, in mancanza, alla precedente."""
    gruppi: list[list[Sezione]] = []
    for sezione in sezioni:
        if gruppi and _sotto_minimo(gruppi[-1], radice, contatore, cfg) and _entra(
            [*gruppi[-1], sezione], radice, contatore, cfg
        ):
            gruppi[-1].append(sezione)
        else:
            gruppi.append([sezione])
    for i in range(len(gruppi) - 1, 0, -1):
        unito = [*gruppi[i - 1], *gruppi[i]]
        if _sotto_minimo(gruppi[i], radice, contatore, cfg) and _entra(
            unito, radice, contatore, cfg
        ):
            gruppi[i - 1] = unito
            del gruppi[i]
    return gruppi


def componi_parti(
    sezioni: Sequence[Sezione], radice: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> tuple[list[ParteChunk], list[CodiceAvviso]]:
    """Applica le regole nell'ordine: documento breve, unione, divisione."""
    if not sezioni:
        return [], []
    tutti = blocchi_di(sezioni)
    if _conta(tutti, percorso_di(radice, sezioni[0]), contatore, cfg) <= cfg.max_token:
        return [ParteChunk(tuple(tutti), sezioni[0], None, layout_di(tutti, cfg))], []

    parti: list[ParteChunk] = []
    codici: list[CodiceAvviso] = []
    for gruppo in unisci_corte(sezioni, radice, contatore, cfg):
        blocchi = blocchi_di(gruppo)
        divisi, codici_gruppo = dividi_blocchi(
            blocchi, percorso_di(radice, gruppo[0]), contatore, cfg
        )
        codici.extend(codici_gruppo)
        layout = layout_di(blocchi, cfg)
        for numero, contenuto in enumerate(divisi, start=1):
            etichetta = f"{numero}/{len(divisi)}" if len(divisi) > 1 else None
            parti.append(ParteChunk(tuple(contenuto), gruppo[0], etichetta, layout))
    return parti, codici


def dividi_blocchi(
    blocchi: Sequence[Blocco], percorso: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> tuple[list[list[Blocco]], list[CodiceAvviso]]:
    """Divide sui confini dei blocchi, con overlap di un blocco solo dove si divide."""
    espansi, codici = _espandi_blocchi_lunghi(blocchi, percorso, contatore, cfg)
    parti: list[list[Blocco]] = []
    corrente: list[Blocco] = []
    for blocco in espansi:
        if corrente and _conta([*corrente, blocco], percorso, contatore, cfg) > cfg.max_token:
            parti.append(corrente)
            ultimo = corrente[-1]
            entra = _conta([ultimo, blocco], percorso, contatore, cfg) <= cfg.max_token
            corrente = [ultimo] if entra else []
        corrente.append(blocco)
    if corrente:
        parti.append(corrente)
    return parti, codici


def dividi_per_frasi(blocco: Blocco, cfg: ConfigChunking) -> list[Blocco]:
    """Divide un paragrafo in frasi, conservando la pagina di ogni parola."""
    parole = _parole_con_pagina(blocco)
    frasi: list[list[ParolaPagina]] = [[]]
    for i, voce in enumerate(parole):
        frasi[-1].append(voce)
        if i + 1 < len(parole) and _fine_di_frase(voce[0], parole[i + 1][0], cfg):
            frasi.append([])
    return [
        Blocco(TipoBlocco.PARAGRAFO, _frammenti_da_parole(frase), continua=i > 0)
        for i, frase in enumerate(frasi)
    ]


def _parole_con_pagina(blocco: Blocco) -> list[ParolaPagina]:
    """Parole del blocco; pagina_fine resta sull'ultima parola del frammento."""
    parole: list[ParolaPagina] = []
    for frammento in blocco.frammenti:
        voci = frammento.testo.split()
        for i, parola in enumerate(voci):
            fine = frammento.pagina_fine if i == len(voci) - 1 else None
            parole.append((parola, frammento.pagina, fine))
    return parole


def _espandi_blocchi_lunghi(
    blocchi: Sequence[Blocco], percorso: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> tuple[list[Blocco], list[CodiceAvviso]]:
    """Divide per frasi i paragrafi oltre il massimo; gli altri blocchi restano interi."""
    risultato: list[Blocco] = []
    codici: list[CodiceAvviso] = []
    for blocco in blocchi:
        if _conta([blocco], percorso, contatore, cfg) <= cfg.max_token:
            risultato.append(blocco)
            continue
        pezzi = [blocco]
        if blocco.tipo is TipoBlocco.PARAGRAFO:
            pezzi = dividi_per_frasi(blocco, cfg)
            if len(pezzi) > 1:
                codici.append(CodiceAvviso.PARAGRAFO_DIVISO_PER_FRASI)
        lunghi = sum(
            1 for pezzo in pezzi if _conta([pezzo], percorso, contatore, cfg) > cfg.max_token
        )
        codici.extend([CodiceAvviso.BLOCCO_OLTRE_MASSIMO] * lunghi)
        risultato.extend(pezzi)
    return risultato, codici


def _fine_di_frase(parola: str, successiva: str, cfg: ConfigChunking) -> bool:
    """Vero se la parola chiude una frase e la successiva ne apre un'altra."""
    return chiude_frase(parola, cfg) and (successiva[0].isupper() or successiva[0].isdigit())


def _frammenti_da_parole(parole: Sequence[ParolaPagina]) -> tuple[Frammento, ...]:
    """Riunisce le parole consecutive della stessa pagina."""
    frammenti: list[Frammento] = []
    for parola, pagina, fine in parole:
        if frammenti and frammenti[-1].pagina == pagina:
            ultimo = frammenti[-1]
            pagina_fine = fine if fine is not None else ultimo.pagina_fine
            frammenti[-1] = Frammento(f"{ultimo.testo} {parola}", pagina, " ", pagina_fine)
        else:
            frammenti.append(Frammento(parola, pagina, " ", fine))
    return tuple(frammenti)


def _sotto_minimo(
    gruppo: Sequence[Sezione], radice: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> bool:
    """Vero se il gruppo di sezioni è sotto il minimo di token."""
    percorso = percorso_di(radice, gruppo[0])
    return _conta(blocchi_di(gruppo), percorso, contatore, cfg) < cfg.min_token


def _entra(
    gruppo: Sequence[Sezione], radice: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> bool:
    """Vero se il gruppo di sezioni non supera il massimo di token."""
    percorso = percorso_di(radice, gruppo[0])
    return _conta(blocchi_di(gruppo), percorso, contatore, cfg) <= cfg.max_token


def _conta(
    blocchi: Sequence[Blocco], percorso: str, contatore: ContatoreToken, cfg: ConfigChunking
) -> int:
    """Token del testo indicizzato, percorso compreso."""
    return contatore.conta(testo_indicizzato(percorso, renderizza(blocchi), cfg))
