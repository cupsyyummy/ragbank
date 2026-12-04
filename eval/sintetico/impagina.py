"""Impaginazione di un documento sintetico in righe OCR con coordinate (specifica sez. 3-4).

Produce il JSON del documento e le righe del gold con la pagina in cui inizia ogni estratto.
"""

import textwrap
from dataclasses import dataclass
from typing import Any

from eval.gold import RigaGold
from eval.sintetico.blocchi import (
    Blocco,
    Caselle,
    Documento,
    Elenco,
    Indice,
    Modulo,
    NuovaPagina,
    Paragrafo,
    Riga,
    Tabella,
    Titolo,
    Valore,
)


@dataclass(frozen=True)
class ConfigImpaginazione:
    """Misure della pagina, coerenti con le fasce e gli spazi attesi dal chunking."""

    caratteri_riga: int = 78
    sinistra: float = 0.10
    alto: float = 0.12
    fondo: float = 0.86
    passo: float = 0.02
    spazio_paragrafo: float = 0.03
    altezza: float = 0.015
    larghezza_carattere: float = 0.0105
    larghezza_max: float = 0.80
    top_intestazione: float = 0.04
    top_pie_pagina: float = 0.95
    passo_colonna: float = 0.22
    bordo_destro: float = 0.98
    righe_minime_dopo_titolo: int = 3
    caratteri_voce_indice: int = 70
    ogni_quante_righe_sillabare: int = 4
    min_lettere_sillaba: int = 9


@dataclass(frozen=True)
class _Linea:
    """Riga da posizionare: testo e colonna; le celle di una riga di tabella hanno più testi."""

    celle: tuple[str, ...]


@dataclass(frozen=True)
class _Posata:
    """Riga posizionata in una pagina."""

    pagina: int
    top: float
    left: float
    testo: str


def impagina(
    documento: Documento, set_id: str, cfg: ConfigImpaginazione = ConfigImpaginazione()
) -> tuple[dict[str, Any], list[RigaGold]]:
    """JSON del documento nel formato di POST /index e righe del gold."""
    pagine_titoli: dict[str, int] = {}
    for _ in range(2):  # la seconda passata scrive nell'indice le pagine vere dei titoli
        posate, valori, pagine_titoli = _posa(documento.blocchi, pagine_titoli, cfg)
    totale = max((p.pagina for p in posate), default=1)
    pagine = [
        _pagina_json(numero, [p for p in posate if p.pagina == numero], documento, totale, cfg)
        for numero in range(1, totale + 1)
    ]
    dati = {
        "documentId": documento.documentId,
        "documentName": documento.nome,
        "documentType": documento.document_type,
        "pageCount": totale,
        "pages": pagine,
    }
    gold = [
        RigaGold(set_id, v.famiglia, v.campo, v.valore, documento.nome, str(pagina), v.estratto)
        for v, pagina in valori
    ]
    return dati, gold


# ---------------------------------------------------------------- posa delle righe


def _posa(
    blocchi: tuple[Blocco, ...], pagine_titoli: dict[str, int], cfg: ConfigImpaginazione
) -> tuple[list[_Posata], list[tuple[Valore, int]], dict[str, int]]:
    """Posiziona i blocchi nelle pagine; restituisce righe, pagine dei valori e dei titoli."""
    posate: list[_Posata] = []
    valori: list[tuple[Valore, int]] = []
    titoli: dict[str, int] = {}
    pagina, top = 1, cfg.alto
    for blocco in blocchi:
        if isinstance(blocco, NuovaPagina):
            pagina, top = (pagina + 1, cfg.alto) if top > cfg.alto else (pagina, top)
            continue
        linee = _linee(blocco, blocchi, pagine_titoli, cfg)
        if not linee:
            continue
        if top > cfg.alto:
            top += cfg.spazio_paragrafo
        minime = len(linee) + (cfg.righe_minime_dopo_titolo if isinstance(blocco, Titolo) else 0)
        if top + cfg.passo * min(minime, 8) > cfg.fondo:
            pagina, top = pagina + 1, cfg.alto
        pagine_linee: list[int] = []
        for linea in linee:
            if top > cfg.fondo:
                pagina, top = pagina + 1, cfg.alto
            for colonna, cella in enumerate(linea.celle):
                if cella:  # cella vuota: nessuna riga OCR, la colonna resta al suo posto
                    posate.append(_Posata(pagina, top, cfg.sinistra + cfg.passo_colonna * colonna, cella))
            pagine_linee.append(pagina)
            top += cfg.passo
        if isinstance(blocco, Titolo) and blocco.numero:
            titoli[blocco.numero] = pagine_linee[0]
        valori.extend((v, _pagina_del_valore(v, linee, pagine_linee)) for v in getattr(blocco, "valori", ()))
    return posate, valori, titoli


def _pagina_del_valore(valore: Valore, linee: list[_Linea], pagine: list[int]) -> int:
    """Pagina della riga in cui inizia l'estratto; errore se l'estratto non è nel blocco."""
    testi = [" ".join(linea.celle) for linea in linee]
    piatto = " ".join(testi)
    inizio = piatto.find(valore.estratto)
    if inizio < 0:
        raise ValueError(f"estratto non presente nel blocco: {valore.campo}")
    posizione = 0
    for indice, testo in enumerate(testi):
        posizione += len(testo) + 1
        if inizio < posizione:
            return pagine[indice]
    return pagine[-1]


def _linee(
    blocco: Blocco, blocchi: tuple[Blocco, ...], pagine_titoli: dict[str, int], cfg: ConfigImpaginazione
) -> list[_Linea]:
    """Righe visive di un blocco."""
    match blocco:
        case Titolo(testo=testo, numero=numero, due_righe=due):
            if numero and due:
                return [_Linea((numero,)), _Linea((testo,))]
            return [_Linea((f"{numero} {testo}" if numero else testo,))]
        case Paragrafo(testo=testo, rumore=rumore):
            righe = _a_capo(testo, cfg)
            return [_Linea((r,)) for r in (_sillaba(righe, cfg) if rumore else righe)]
        case Elenco(voci=voci):
            return [_Linea((r,)) for voce in voci for r in _a_capo(f"- {voce}", cfg)]
        case Modulo(etichetta=etichetta, valore=valore):
            return [_Linea((etichetta.upper(),)), *(_Linea((r,)) for r in _a_capo(f": {valore}", cfg))]
        case Caselle(domanda=domanda, opzioni=opzioni, scelte=scelte):
            caselle = " ".join(f"[{'X' if i in scelte else ' '}] {o}" for i, o in enumerate(opzioni))
            return [*(_Linea((r,)) for r in _a_capo(domanda, cfg)), _Linea((caselle,))]
        case Tabella(righe=righe):
            return [_Linea(tuple(riga)) for riga in righe]
        case Riga(testo=testo):
            return [_Linea((testo,))]
        case Indice():
            return [_Linea((r,)) for r in _voci_indice(blocchi, pagine_titoli, cfg)]
    return []


def _voci_indice(
    blocchi: tuple[Blocco, ...], pagine_titoli: dict[str, int], cfg: ConfigImpaginazione
) -> list[str]:
    """Voci "12. DURATA E RECESSO.........7" dei titoli numerati."""
    voci: list[str] = []
    for blocco in blocchi:
        if isinstance(blocco, Titolo) and blocco.numero and "." not in blocco.numero.rstrip("."):
            testa = f"{blocco.numero} {blocco.testo.upper()}"
            pagina = str(pagine_titoli.get(blocco.numero, 1))
            puntini = "." * max(3, cfg.caratteri_voce_indice - len(testa) - len(pagina))
            voci.append(f"{testa}{puntini}{pagina}")
    return voci


def _a_capo(testo: str, cfg: ConfigImpaginazione) -> list[str]:
    """Righe visive di larghezza massima fissa, divise solo sugli spazi."""
    return textwrap.wrap(
        " ".join(testo.split()), cfg.caratteri_riga, break_long_words=False, break_on_hyphens=False
    )


def _sillaba(righe: list[str], cfg: ConfigImpaginazione) -> list[str]:
    """Errore OCR tipico: ogni tanto l'ultima parola lunga è divisa con il trattino a fine riga."""
    risultato = list(righe)
    for i in range(cfg.ogni_quante_righe_sillabare - 1, len(risultato) - 1, cfg.ogni_quante_righe_sillabare):
        parole = risultato[i].split(" ")
        ultima = parole[-1]
        if len(ultima) >= cfg.min_lettere_sillaba and ultima.isalpha() and ultima.islower():
            meta = len(ultima) // 2
            risultato[i] = " ".join([*parole[:-1], ultima[:meta] + "-"])
            risultato[i + 1] = ultima[meta:] + " " + risultato[i + 1]
    return risultato


# ---------------------------------------------------------------- pagine


def _pagina_json(
    numero: int, posate: list[_Posata], documento: Documento, totale: int, cfg: ConfigImpaginazione
) -> dict[str, Any]:
    """Pagina nel formato OCR, con intestazione ripetuta e piè di pagina."""
    righe: list[tuple[float, float, str]] = [(p.top, p.left, p.testo) for p in posate]
    if documento.intestazione and totale > 1:
        righe.insert(0, (cfg.top_intestazione, cfg.sinistra, documento.intestazione))
    if totale > 1:
        righe.append((cfg.top_pie_pagina, cfg.sinistra + 0.35, f"Pagina {numero} di {totale}"))
    linee = [
        {
            "text": testo,
            "top": round(top, 4),
            "left": round(left, 4),
            "width": round(min(cfg.larghezza_max, len(testo) * cfg.larghezza_carattere, cfg.bordo_destro - left), 4),
            "height": cfg.altezza,
        }
        for top, left, testo in righe
    ]
    return {"pageNumber": numero, "pageText": "\n".join(r[2] for r in righe), "lines": linee}
