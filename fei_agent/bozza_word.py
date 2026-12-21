"""Bozza Word della notifica: valore, fonte, sicurezza e revisione per ogni campo.

Il documento è sempre una BOZZA da revisionare: nessuna approvazione, nessun parere di conformità.
Ogni valore indica dove è stato trovato (documento, pagina o paragrafo, sezione, frase), quanto
l'agente è sicuro e se serve una revisione, con il motivo.
"""

import re
from pathlib import Path

import docx
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from fei_agent.campi import definizione_per_nome, etichetta_modulo
from fei_agent.guida import CasoGuidato, Fonte, VoceCampo
from fei_agent.schemi import NON_TROVATO, Stato

TITOLI_FAMIGLIA = {
    "cloud_data_location": "Cloud e localizzazione dei dati",
    "regulatory_criticality": "Criticità e aspetti regolamentari",
    "contacts": "Contatti",
    "corporate_parties": "Parti coinvolte",
    "contract_date_notice": "Contratto, date e preavvisi",
    "contract_clauses": "Clausole del contratto",
    "valutazioni_interne": "Valutazioni interne della banca e date di audit (non nei contratti: da compilare a mano)",
    "valutazioni": "Cinque valutazioni separate (evidenze nei documenti, non pareri)",
}
COLONNE = ("Campo", "Valore", "Dove è stato trovato", "Sicurezza", "Revisione")
LARGHEZZE_CM = (4.6, 5.0, 8.4, 2.0, 5.0)
RE_NON_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")  # caratteri che Word non accetta
GIALLO = "FFF2CC"  # righe da rivedere
GRIGIO = "D9D9D9"  # intestazione


def _pulito(testo: str) -> str:
    """Toglie i caratteri di controllo (da PDF o modello) che farebbero fallire la scrittura del Word."""
    return RE_NON_XML.sub(" ", testo)


def scrivi_bozza_word(caso: CasoGuidato, percorso: Path) -> None:
    """Scrive il documento Word della bozza per il caso (anche prima che l'utente abbia deciso)."""
    documento = docx.Document()
    sezione = documento.sections[0]
    sezione.orientation = WD_ORIENT.LANDSCAPE
    sezione.page_width, sezione.page_height = sezione.page_height, sezione.page_width
    for margine in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sezione, margine, Cm(1.5))

    documento.add_heading("BOZZA - Notifica BCE", level=0)
    avviso = documento.add_paragraph()
    corsivo = avviso.add_run(
        "BOZZA DA REVISIONARE. Compilata da un agente a partire dai documenti del caso. "
        "Non è un'approvazione né un parere di conformità o legale."
    )
    corsivo.bold = True
    corsivo.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
    documento.add_paragraph(_pulito(f"Caso: {caso.case_id} - {caso.etichetta}"))
    documento.add_paragraph(_pulito("Documenti analizzati: " + (", ".join(Path(p).name for p in caso.documenti) or "nessuno")))
    documento.add_paragraph(_riepilogo(caso.voci))

    famiglie: dict[str, list[VoceCampo]] = {}
    for voce in caso.voci:
        definita = definizione_per_nome(voce.campo)
        famiglie.setdefault(definita.famiglia if definita else "altro", []).append(voce)
    for famiglia, voci in famiglie.items():
        documento.add_heading(TITOLI_FAMIGLIA.get(famiglia, famiglia), level=1)
        _tabella(documento, voci)

    documento.add_paragraph()
    legenda = documento.add_paragraph(
        "Sicurezza: alta = il testo lo afferma in modo chiaro; media = serve interpretare o ci sono segnalazioni; "
        "bassa = ambiguo. Le righe gialle richiedono una revisione. \"non trovato\" significa che l'informazione "
        "non è nei documenti analizzati: va compilata a mano."
    )
    legenda.runs[0].font.size = Pt(8)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    documento.save(str(percorso))


def _riepilogo(voci: list[VoceCampo]) -> str:
    da_rivedere = sum(v.richiede_revisione for v in voci)
    non_trovati = sum(v.stato == Stato.NON_TROVATO.value for v in voci)
    conflitti = sum(v.stato == Stato.CONFLITTO.value for v in voci)
    decisi = [v for v in voci if v.confermato]
    scritti = sum(v.fonte == Fonte.UTENTE.value for v in decisi)
    da_anagrafica = sum(v.fonte == Fonte.ANAGRAFICA.value for v in decisi)
    calcolati = sum(v.fonte == Fonte.CALCOLATO.value for v in decisi)
    a_mano = sum(v.fonte == Fonte.MANCANTE.value for v in decisi)
    return (
        f"Campi: {len(voci)}. Da rivedere: {da_rivedere} (non trovati: {non_trovati}, in conflitto: {conflitti}). "
        f"Decisi dall'analista: {len(decisi)} (scritti a mano: {scritti}, da compilare a mano: {a_mano}). "
        + (f"Da anagrafica (non dai contratti): {da_anagrafica}. " if da_anagrafica else "") +
        (f"Calcolati dal codice con valori dei contratti: {calcolati}. " if calcolati else "") +
        "\"Da rivedere\" conta anche i campi già decisi che restano senza fonte nei documenti."
    )


def _tabella(documento: "docx.document.Document", voci: list[VoceCampo]) -> None:
    tabella = documento.add_table(rows=1, cols=len(COLONNE))
    tabella.style = "Table Grid"
    tabella.autofit = False
    for colonna, larghezza in zip(tabella.columns, LARGHEZZE_CM, strict=True):
        colonna.width = Cm(larghezza)  # senza questo Word e LibreOffice dividono le colonne in parti uguali
    for cella, testo, larghezza in zip(tabella.rows[0].cells, COLONNE, LARGHEZZE_CM, strict=True):
        cella.text = ""
        cella.paragraphs[0].add_run(testo).bold = True
        cella.width = Cm(larghezza)
        _sfondo(cella, GRIGIO)
    for voce in voci:
        celle = tabella.add_row().cells
        valori = (_campo(voce.campo), _valore(voce), _fonte(voce), voce.confidenza or "-", _revisione(voce))
        for cella, testo, larghezza in zip(celle, valori, LARGHEZZE_CM, strict=True):
            cella.text = _pulito(testo)
            cella.width = Cm(larghezza)
            for paragrafo in cella.paragraphs:
                paragrafo.paragraph_format.space_after = Pt(2)
                for run in paragrafo.runs:
                    run.font.size = Pt(9)
        if voce.richiede_revisione:
            for cella in celle:
                _sfondo(cella, GIALLO)


def _campo(nome: str) -> str:
    """Testo del modulo BCE con il nome interno tra parentesi.

    Se il campo non è nel modulo ufficiale (valutazioni, campi interni, date di firma) si mostra la descrizione
    in italiano al posto del testo del modulo.
    """
    testo = etichetta_modulo(nome)
    if testo == nome:
        definita = definizione_per_nome(nome)
        testo = _prima_frase(definita.descrizione) if definita else nome
    return nome if testo == nome else f"{testo}\n({nome})"


def _prima_frase(descrizione: str, massimo: int = 140) -> str:
    """Prima frase della descrizione, accorciata: serve come titolo del campo."""
    frase = re.split(r"(?<=[.:;])\s", " ".join(descrizione.split()), maxsplit=1)[0].rstrip(".")
    return frase if len(frase) <= massimo else frase[: massimo - 1].rstrip() + "…"


def _valore(voce: VoceCampo) -> str:
    if voce.stato == Stato.CONFLITTO.value:
        return "\n".join(f"{chr(65 + n)}) {a['valore']}" for n, a in enumerate(voce.alternative))
    return voce.valore or NON_TROVATO


def _fonte(voce: VoceCampo) -> str:
    if voce.fonte == Fonte.ANAGRAFICA.value:
        return f"Anagrafica (non dai contratti): {voce.fonte_dettaglio}"
    if voce.fonte == Fonte.UTENTE.value and not voce.citazioni:
        return "Inserito dall'utente" + (f" (fonte indicata: {voce.fonte_dettaglio})" if voce.fonte_dettaglio else "")
    if voce.stato == Stato.CONFLITTO.value:
        return "\n".join(
            f"{chr(65 + n)}) " + _citazioni(a["citazioni"]) for n, a in enumerate(voce.alternative)
        )
    return _citazioni(voce.citazioni) if voce.citazioni else "-"


def _citazioni(citazioni: list[dict[str, str]]) -> str:
    righe = []
    for c in citazioni:
        sezione = f"; sezione: {c['sezione']}" if c.get("sezione") else ""
        righe.append(f"{c['documento']}, {c['posizione']}{sezione}\n\"{c['estratto']}\"")
    return "\n".join(righe)


def _revisione(voce: VoceCampo) -> str:
    parti = []
    if voce.richiede_revisione:
        parti.append("Da rivedere: " + "; ".join(voce.motivi_revisione or ("controllare",)))
    else:
        parti.append("Nessuna segnalazione")
    if voce.confermato:
        parti.append({"estratto": "Confermato dall'utente", "utente": "Deciso dall'utente",
                      "mancante": "Lasciato da compilare a mano", "anagrafica": "Confermato dall'utente (valore da anagrafica)",
                      "calcolato": "Confermato dall'utente (valore calcolato)"}[voce.fonte])
    return "\n".join(parti)


def _sfondo(cella: "docx.table._Cell", colore: str) -> None:
    proprieta = cella._tc.get_or_add_tcPr()  # noqa: SLF001
    ombra = OxmlElement("w:shd")
    ombra.set(qn("w:val"), "clear")
    ombra.set(qn("w:color"), "auto")
    ombra.set(qn("w:fill"), colore)
    proprieta.append(ombra)
