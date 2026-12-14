"""Orchestratore: un caso alla volta, isolato per Case ID.

Flusso: lettura documenti -> indice del caso -> UNA ricerca per tutti i campi -> un agente per
campo -> revisione -> esito BOZZA con i costi. Nessuno stato resta tra un caso e l'altro.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

from collections.abc import Mapping

from core.config import CONFIG, ConfigArchivio, ConfigModalita, Modalita
from core.embedding import Embedder
from core.indice import indicizza_pratica
from core.ricerca import cerca
from core.schemi import ChunkTrovato, GruppoQuery, RichiestaRicerca
from core.storage import ArchivioLocale
from fei_agent.agenti import estrai_campo
from fei_agent.campi import DEFINIZIONI, catalogo_cloud
from fei_agent.caricamento import DocumentoCaricato, carica_caso, pratica_da_documenti
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.llm import ModelloLinguistico
from fei_agent.revisore import rivedi_campo
from fei_agent.schemi import Costi, EsitoCaso


@dataclass(frozen=True)
class RichiestaCaso:
    """Un caso FEI: nome assegnato da noi (progressivo + etichetta del cliente) e i suoi file."""

    numero: int  # progressivo assegnato da noi
    etichetta: str  # nome del cliente, solo come etichetta
    percorsi: tuple[Path, ...]

    @property
    def case_id(self) -> str:
        """Identificativo unico del caso, usato come caseID dell'indice."""
        return f"FEI-{self.numero:04d}"


def analizza_caso(
    richiesta: RichiestaCaso,
    embedder: Embedder,
    llm: ModelloLinguistico,
    cfg: ConfigFEI = CONFIG_FEI,
    config_ricerca: Mapping[Modalita, ConfigModalita] = CONFIG,
) -> EsitoCaso:
    """Analizza un caso. Indice e documenti vivono solo per la durata della chiamata."""
    documenti = carica_caso(list(richiesta.percorsi), cfg)
    with tempfile.TemporaryDirectory(prefix="fei_") as cartella:  # un archivio per caso
        archivio = ArchivioLocale(ConfigArchivio(cartella=Path(cartella)))
        risposta_indice = indicizza_pratica(
            pratica_da_documenti(richiesta.case_id, documenti), embedder, archivio
        )
        catalogo = catalogo_cloud()
        ricerca = cerca(
            RichiestaRicerca(
                index_id=richiesta.case_id,
                modalita=Modalita.FORM,
                gruppi=[GruppoQuery(nome=d.campo.value, query=list(d.query)) for d in DEFINIZIONI],
            ),
            archivio,
            embedder,
            catalogo,
            config_ricerca,
        )
    avvisi = tuple(f"{a.codice}" for a in (*risposta_indice.avvisi, *ricerca.avvisi))
    per_nome = {d.documentName: d for d in documenti}

    def etichetta(nome: str, pagina: int, estratto: str) -> str:
        documento = per_nome.get(nome)
        return documento.etichetta_posizione(pagina, estratto) if documento else f"pag. {pagina}"

    etichette = {
        c.chunk_id: _posizione_chunk(c, per_nome) for c in ricerca.chunk
    }
    costi = Costi(ricerche=1)
    risultati = []
    for definizione in DEFINIZIONI:
        propri = [c for c in ricerca.chunk if definizione.campo.value in c.gruppi]
        agente = estrai_campo(definizione, propri, etichette, llm, costi, cfg)
        risultati.append(
            rivedi_campo(definizione.campo, agente.risposta, propri, etichetta, agente.segnalazioni, cfg)
        )
    return EsitoCaso(richiesta.case_id, richiesta.etichetta, tuple(risultati), costi, avvisi)


def _posizione_chunk(chunk: ChunkTrovato, documenti: dict[str, DocumentoCaricato]) -> str:
    documento = documenti.get(chunk.documentName)
    primo, ultimo = chunk.pagine[0], chunk.pagine[-1]
    if documento is None:
        return f"pag. {primo}"
    inizio = documento.etichetta_posizione(primo)
    return inizio if primo == ultimo else f"{inizio} … {documento.etichetta_posizione(ultimo)}"


def costo_in_valuta(costi: Costi, cfg: ConfigFEI = CONFIG_FEI) -> float:
    """Costo del caso col listino in configurazione (0 se il listino non è impostato)."""
    return (
        costi.token_ingresso * cfg.prezzo_ingresso_milione
        + costi.token_uscita * cfg.prezzo_uscita_milione
    ) / 1_000_000
