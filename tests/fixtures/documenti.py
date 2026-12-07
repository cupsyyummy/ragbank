"""Costruttori di documenti OCR interamente sintetici per i test di chunking."""

from dataclasses import dataclass
from typing import Any

from core.input import analizza_pratica, valida_pratica
from core.schemi import DocumentoNormalizzato

ALTEZZA = 0.015
PASSO = 0.02
SALTO_EXTRA = 0.03
INIZIO = 0.15
SINISTRA = 0.10
PASSO_COLONNA = 0.30


class _Salto:
    """Spazio verticale maggiore della norma."""


SALTO = _Salto()


@dataclass(frozen=True)
class Riga:
    """Riga in una posizione esplicita."""

    testo: str
    top: float
    left: float = SINISTRA


def linea(testo: str, top: float, left: float = SINISTRA) -> dict[str, Any]:
    """Crea una riga OCR."""
    return {"text": testo, "top": top, "left": left, "width": 0.2, "height": ALTEZZA}


def pagina(*voci: Any, inizio: float = INIZIO) -> list[dict[str, Any]]:
    """Crea le righe di una pagina; una lista di stringhe è una riga di tabella."""
    righe: list[dict[str, Any]] = []
    top = inizio
    for voce in voci:
        if voce is SALTO:
            top += SALTO_EXTRA
        elif isinstance(voce, Riga):
            righe.append(linea(voce.testo, voce.top, voce.left))
        elif isinstance(voce, list):
            righe.extend(
                linea(cella, top, SINISTRA + PASSO_COLONNA * i) for i, cella in enumerate(voce)
            )
            top += PASSO
        else:
            righe.append(linea(voce, top))
            top += PASSO
    return righe


def documento(
    *pagine: list[dict[str, Any]],
    tipo: str = "contratto",
    nome: str = "documento_sintetico.pdf",
    identificativo: str = "DOC1",
) -> DocumentoNormalizzato:
    """Costruisce un documento passando dalla vera validazione dell'input."""
    dati = {
        "caseID": "CASO_SINTETICO",
        "documents": [
            {
                "documentID": identificativo,
                "documentName": nome,
                "documentType": tipo,
                "pageCount": len(pagine),
                "pages": [
                    {
                        "pageNumber": numero,
                        "pageText": "\n".join(riga["text"] for riga in righe),
                        "lines": righe,
                    }
                    for numero, righe in enumerate(pagine, start=1)
                ],
            }
        ],
    }
    pratica, _ = valida_pratica(analizza_pratica(dati))
    return pratica.documenti[0]


def frase(numero_parole: int, parola: str = "clausola") -> str:
    """Frase inventata di lunghezza nota, con iniziale maiuscola e punto finale."""
    parole = [f"{parola}{i}" for i in range(numero_parole)]
    return " ".join(parole).capitalize() + "."
