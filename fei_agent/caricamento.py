"""Lettura diretta di contratti digitali PDF e Word nel formato di input di `core/` (nessun OCR)."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.revisore import normalizza


class ErroreCaricamento(ValueError):
    """File non leggibile o di formato non supportato. Non riporta il contenuto."""


@dataclass(frozen=True)
class DocumentoCaricato:
    """Documento letto: dati per l'indice e mappa per citare la posizione."""

    documentID: str
    documentName: str
    dati: dict[str, Any]
    # Solo Word: pagina virtuale -> (primo, ultimo) numero di paragrafo
    paragrafi_per_pagina: dict[int, tuple[int, int]] = field(default_factory=dict)
    testi_paragrafi: tuple[str, ...] = ()  # solo Word: testo di ogni paragrafo, per citare il numero

    @property
    def e_word(self) -> bool:
        """Vero per i .docx."""
        return bool(self.paragrafi_per_pagina)

    def etichetta_posizione(self, pagina: int, estratto: str = "") -> str:
        """"pag. N" per i PDF; per i Word "par. N" se l'estratto è in un solo paragrafo, altrimenti "par. a-b"."""
        if self.e_word and pagina in self.paragrafi_per_pagina:
            if estratto:
                cercato = normalizza(estratto)
                primo, ultimo = self.paragrafi_per_pagina[pagina]
                for numero in range(primo, ultimo + 1):
                    if cercato in normalizza(self.testi_paragrafi[numero - 1]):
                        return f"par. {numero}"
            primo, ultimo = self.paragrafi_per_pagina[pagina]
            return f"par. {primo}" if primo == ultimo else f"par. {primo}-{ultimo}"
        return f"pag. {pagina}"


def carica_documento(percorso: Path, indice: int, cfg: ConfigFEI = CONFIG_FEI) -> DocumentoCaricato:
    """Legge un PDF o un .docx. L'estensione decide il lettore."""
    estensione = percorso.suffix.lower()
    identificativo = f"DOC{indice:02d}"
    try:
        if estensione == ".pdf":
            return _da_pdf(percorso, identificativo)
        if estensione == ".docx":
            return _da_word(percorso, identificativo, cfg)
    except ErroreCaricamento:
        raise
    except Exception as errore:  # librerie diverse, errori diversi; il messaggio non espone il testo
        raise ErroreCaricamento(f"documento n. {indice} non leggibile ({type(errore).__name__})") from None
    raise ErroreCaricamento(f"formato non supportato del documento n. {indice}: {percorso.suffix}")


def carica_caso(percorsi: list[Path], cfg: ConfigFEI = CONFIG_FEI) -> list[DocumentoCaricato]:
    """Legge tutti i documenti di un caso, in ordine di nome per avere risultati ripetibili."""
    ordinati = sorted(percorsi, key=lambda p: p.name)
    nomi = [p.name for p in ordinati]
    if len(set(nomi)) != len(nomi):
        raise ErroreCaricamento("due documenti con lo stesso nome nello stesso caso")
    return [carica_documento(p, i + 1, cfg) for i, p in enumerate(ordinati)]


def pratica_da_documenti(case_id: str, documenti: list[DocumentoCaricato]) -> dict[str, Any]:
    """JSON della pratica nel formato di POST /index."""
    return {"caseID": case_id, "documents": [d.dati for d in documenti]}


# ---------------------------------------------------------------- PDF


def _da_pdf(percorso: Path, identificativo: str) -> DocumentoCaricato:
    import pdfplumber  # importato qui: serve solo a chi legge PDF

    pagine: list[dict[str, Any]] = []
    with pdfplumber.open(percorso) as pdf:
        for numero, pagina in enumerate(pdf.pages, start=1):
            larghezza, altezza = float(pagina.width), float(pagina.height)
            righe = []
            for riga in pagina.extract_text_lines(layout=False, strip=True):
                testo = " ".join(str(riga["text"]).split())
                if not testo:
                    continue
                righe.append(
                    {
                        "text": testo,
                        "top": _limita(float(riga["top"]) / altezza),
                        "left": _limita(float(riga["x0"]) / larghezza),
                        "width": _limita((float(riga["x1"]) - float(riga["x0"])) / larghezza),
                        "height": _limita((float(riga["bottom"]) - float(riga["top"])) / altezza),
                    }
                )
            pagine.append(
                {"pageNumber": numero, "pageText": "\n".join(r["text"] for r in righe), "lines": righe}
            )
    if not any(p["pageText"] for p in pagine):
        raise ErroreCaricamento("PDF senza testo (forse scansionato): documento n. " + identificativo[3:])
    dati = _dati_documento(identificativo, percorso.name, pagine)
    return DocumentoCaricato(identificativo, percorso.name, dati)


def _limita(valore: float) -> float:
    return round(min(max(valore, 0.0), 1.0), 4)


# ---------------------------------------------------------------- Word


def _da_word(percorso: Path, identificativo: str, cfg: ConfigFEI) -> DocumentoCaricato:
    import docx

    documento = docx.Document(str(percorso))
    testi: list[str] = []
    for blocco in _blocchi(documento):
        testo = " ".join(blocco.split())
        if testo:
            testi.append(testo)
    if not testi:
        raise ErroreCaricamento("documento Word vuoto: documento n. " + identificativo[3:])
    pagine: list[dict[str, Any]] = []
    mappa: dict[int, tuple[int, int]] = {}
    n = cfg.paragrafi_per_pagina
    for inizio in range(0, len(testi), n):
        gruppo = testi[inizio : inizio + n]
        numero = inizio // n + 1
        passo = (cfg.margine_basso - cfg.margine_alto) / n
        righe = [
            {"text": t, "top": round(cfg.margine_alto + i * passo, 4), "left": cfg.sinistra_riga_word, "width": cfg.larghezza_riga_word, "height": round(passo * cfg.altezza_riga_word_rapporto, 4)}
            for i, t in enumerate(gruppo)
        ]
        pagine.append({"pageNumber": numero, "pageText": "\n".join(gruppo), "lines": righe})
        mappa[numero] = (inizio + 1, inizio + len(gruppo))
    dati = _dati_documento(identificativo, percorso.name, pagine)
    return DocumentoCaricato(identificativo, percorso.name, dati, mappa, tuple(testi))


def _blocchi(documento: Any) -> list[str]:
    """Paragrafi e righe di tabella nell'ordine del documento (una riga di tabella = un blocco)."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    risultato: list[str] = []
    for elemento in documento.element.body.iterchildren():
        if elemento.tag.endswith("}p"):
            risultato.append(Paragraph(elemento, documento).text)
        elif elemento.tag.endswith("}tbl"):
            for riga in Table(elemento, documento).rows:
                celle: list[str] = []
                for cella in riga.cells:
                    testo = " ".join(cella.text.split())
                    if testo and (not celle or celle[-1] != testo):  # celle unite: una volta sola
                        celle.append(testo)
                risultato.append(" : ".join(celle))
    return risultato


def _dati_documento(identificativo: str, nome: str, pagine: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "documentID": identificativo,
        "documentName": nome,
        "documentType": nome,
        "pageCount": len(pagine),
        "pages": pagine,
    }
