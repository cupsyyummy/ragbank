"""Valutazione di una configurazione di ricerca sul gold set: modalità "form" e "domanda".

Gli indici si costruiscono una volta; i vettori delle query sono riusati tra le configurazioni,
così la taratura prova molte combinazioni senza ricodificare nulla.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from core.chunking.contatore import ContatoreStimato
from core.config import CONFIG_INDICE, ConfigModalita
from core.storage import ArchivioIndici
from core.embedding import Embedder, Matrice
from core.famiglie import CatalogoFamiglie
from core.indice import IndiceNonDisponibile, IndicePratica, costruisci_indice
from core.input import analizza_pratica, valida_pratica
from core.ricerca import Candidato, DocumentoPreparato, prepara_documenti, trova_candidati
from core.schemi import GruppoQuery
from eval.gold import CasoDomanda, RigaGold
from eval.metriche import EsitoCampo, Riepilogo, riepiloga, valuta_pratica

GRUPPO_DOMANDA = "domanda"  # nome neutro: nessuna preferenza per tipo (A9), caso peggiore


class EmbedderConMemoria:
    """Avvolge un embedder e ricorda i vettori delle query già codificate."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self._memoria: dict[str, Matrice] = {}

    @property
    def nome_modello(self) -> str:
        """Nome del modello avvolto."""
        return self._embedder.nome_modello

    @property
    def dimensione(self) -> int:
        """Dimensione dei vettori."""
        return self._embedder.dimensione

    def codifica_passaggi(self, testi: Sequence[str]) -> Matrice:
        """Passaggi: nessuna memoria, si codificano una volta per indice."""
        return self._embedder.codifica_passaggi(testi)

    def codifica_query(self, testi: Sequence[str]) -> Matrice:
        """Query: codifica solo quelle mai viste, nell'ordine ordinato (deterministico)."""
        nuovi = sorted({t for t in testi if t not in self._memoria})
        if nuovi:
            for testo, vettore in zip(nuovi, self._embedder.codifica_query(nuovi), strict=True):
                self._memoria[testo] = vettore
        return np.stack([self._memoria[t] for t in testi]).astype(np.float32)


@dataclass(frozen=True)
class Valutazione:
    """Riepilogo aggregato ed esiti per campo (questi ultimi solo per l'analisi locale)."""

    riepilogo: Riepilogo
    esiti: tuple[EsitoCampo, ...]


def carica_indici(
    percorsi: Sequence[Path], embedder: Embedder, archivio: ArchivioIndici | None = None
) -> list[IndicePratica]:
    """Indicizza le pratiche (JSON nel formato di POST /index); con un archivio riusa gli indici
    già salvati per lo stesso modello."""
    indici: list[IndicePratica] = []
    for percorso in percorsi:
        pratica, _ = valida_pratica(analizza_pratica(json.loads(percorso.read_text(encoding="utf-8"))))
        indice = _da_archivio(archivio, pratica.caseID, embedder)
        if indice is None:
            indice = costruisci_indice(pratica, embedder).indice
            if archivio is not None:
                archivio.salva(indice)
        indici.append(indice)
    return indici


def _da_archivio(archivio: ArchivioIndici | None, case_id: str, embedder: Embedder) -> IndicePratica | None:
    """Indice salvato per lo stesso modello, se c'è."""
    if archivio is None:
        return None
    try:
        indice = archivio.carica(case_id)
    except IndiceNonDisponibile:
        return None
    return indice if indice.modello == embedder.nome_modello else None


_PREPARATI: dict[int, tuple[IndicePratica, dict[str, DocumentoPreparato]]] = {}


def _preparati(indice: IndicePratica) -> dict[str, DocumentoPreparato]:
    """BM25 e vettori per documento, preparati una volta per indice."""
    voce = _PREPARATI.get(id(indice))
    if voce is None or voce[0] is not indice:
        voce = (indice, prepara_documenti(indice))
        _PREPARATI[id(indice)] = voce
    return voce[1]


def valuta_form(
    indici: Sequence[IndicePratica],
    gold: Sequence[RigaGold],
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    cfg: ConfigModalita,
) -> Valutazione:
    """Modalità "form": una ricerca per pratica con tutte le famiglie e le query ufficiali."""
    gruppi = [GruppoQuery(nome=f.nome, query=list(f.query)) for f in catalogo.famiglie]
    return _valuta(indici, gold, [(indice, gruppi) for indice in indici], embedder, catalogo, cfg)


def valuta_domande(
    indici: Sequence[IndicePratica],
    gold: Sequence[RigaGold],
    casi: Sequence[CasoDomanda],
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    cfg: ConfigModalita,
) -> Valutazione:
    """Modalità "domanda": una ricerca per caso; trovato se esce un estratto del suo campo."""
    esiti: list[EsitoCampo] = []
    giusti: list[float] = []
    sbagliati: list[float] = []
    chunk: list[int] = []
    token: list[int] = []
    per_id = {indice.caseID: indice for indice in indici}
    contatore = ContatoreStimato(CONFIG_INDICE.chunking.fattore_token)
    for caso in casi:
        indice = per_id[caso.set_id]
        righe = [
            RigaGold(r.set_id, GRUPPO_DOMANDA, r.campo, r.valore, r.file, r.pagina, r.estratto)
            for r in gold
            if r.set_id == caso.set_id and r.famiglia == caso.famiglia and r.campo == caso.campo
        ]
        if not righe or all(r.assente for r in righe):
            continue
        gruppi = [GruppoQuery(nome=GRUPPO_DOMANDA, query=[caso.query])]
        candidati = trova_candidati(
            indice, gruppi, embedder, catalogo, cfg, documenti=_preparati(indice)
        )
        e, g, s, restituiti = valuta_pratica(indice, righe, candidati)
        esiti.extend(
            EsitoCampo(x.set_id, caso.famiglia, x.campo, x.trovato, x.coseno_giusto, x.estratto_nell_indice)
            for x in e
        )
        giusti.extend(g)
        sbagliati.extend(s)
        chunk.append(len(restituiti))
        token.append(sum(contatore.conta(indice.chunk[p].testo) for p in restituiti))
    return Valutazione(riepiloga(esiti, giusti, sbagliati, chunk, token), tuple(esiti))


def _valuta(
    indici: Sequence[IndicePratica],
    gold: Sequence[RigaGold],
    ricerche: Sequence[tuple[IndicePratica, list[GruppoQuery]]],
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    cfg: ConfigModalita,
) -> Valutazione:
    """Esegue le ricerche e aggrega."""
    esiti: list[EsitoCampo] = []
    giusti: list[float] = []
    sbagliati: list[float] = []
    chunk: list[int] = []
    token: list[int] = []
    contatore = ContatoreStimato(CONFIG_INDICE.chunking.fattore_token)
    for indice, gruppi in ricerche:
        candidati: list[Candidato] = trova_candidati(
            indice, gruppi, embedder, catalogo, cfg, documenti=_preparati(indice)
        )
        e, g, s, restituiti = valuta_pratica(indice, gold, candidati)
        esiti.extend(e)
        giusti.extend(g)
        sbagliati.extend(s)
        chunk.append(len(restituiti))
        token.append(sum(contatore.conta(indice.chunk[p].testo) for p in restituiti))
    return Valutazione(riepiloga(esiti, giusti, sbagliati, chunk, token), tuple(esiti))
