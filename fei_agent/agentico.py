"""Ricerca agentica a basso costo: solo per i campi ancora "non trovato" dopo il retrieval classico.

Per ogni campo da recuperare il modello propone una query nuova (poche decine di token), si cerca
sull'indice del caso e si ripete l'estrazione SOLO sui passaggi non ancora visti. Tetti in
`ConfigFEI`: `max_ricerche_agentiche` per caso e `max_ricerche_per_campo`.
"""

import json
import re
from collections.abc import Mapping, Sequence

from core.config import ConfigModalita, Modalita
from core.embedding import Embedder
from core.famiglie import CatalogoFamiglie
from core.ricerca import cerca
from core.schemi import ChunkTrovato, GruppoQuery, RichiestaRicerca
from core.storage import ArchivioLocale
from fei_agent.campi import DefinizioneCampo
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.llm import ModelloLinguistico
from fei_agent.schemi import Costi

ISTRUZIONI_QUERY = """Aiuti a cercare in un contratto bancario un'informazione che la prima ricerca non ha trovato.
Scrivi UNA query di ricerca in italiano (massimo {max_parole} parole), con sinonimi e termini tecnici del contratto
(anche in inglese), diversa da quelle già usate. Non inserire nomi di persone o aziende.
Rispondi solo con JSON: {{"query": "..."}}"""


def proponi_query(
    definizione: DefinizioneCampo,
    gia_usate: Sequence[str],
    llm: ModelloLinguistico,
    costi: Costi,
    cfg: ConfigFEI = CONFIG_FEI,
) -> str | None:
    """Una query nuova per il campo, o None se il modello non ne dà una utilizzabile."""
    contenuto = (
        f"COMPITO: PROPONI_QUERY\nCAMPO: {definizione.campo.value}\nDESCRIZIONE: {definizione.descrizione}\n"
        f"QUERY GIÀ USATE: {json.dumps(list(gia_usate), ensure_ascii=False)}"
    )
    try:
        risposta = llm.genera_json(ISTRUZIONI_QUERY.format(max_parole=cfg.max_parole_query), contenuto)
    except Exception:  # rete, quota, timeout: si rinuncia al recupero di questo campo
        return None
    costi.aggiungi(f"{definizione.campo.value}:query", risposta.token_ingresso, risposta.token_uscita)
    try:
        dati = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", risposta.testo.strip()))
        query = " ".join(str(dati["query"]).split())
    except (ValueError, KeyError, TypeError):
        return None
    query = query[: cfg.max_caratteri_query]
    if not any(c.isalnum() for c in query) or query.casefold() in {q.casefold() for q in gia_usate}:
        return None
    return query


def cerca_aggiuntiva(
    archivio: ArchivioLocale,
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    config_ricerca: Mapping[Modalita, ConfigModalita],
    case_id: str,
    definizione: DefinizioneCampo,
    query: str,
) -> list[ChunkTrovato]:
    """Una ricerca sull'indice del caso con la query proposta (modalità "domanda").

    Gli avvisi della ricerca (query ufficiali, ecc.) non servono qui e si ignorano.
    """
    richiesta = RichiestaRicerca(
        index_id=case_id,
        modalita=Modalita.DOMANDA,
        gruppi=[GruppoQuery(nome=definizione.campo.value, query=[query])],
    )
    return cerca(richiesta, archivio, embedder, catalogo, config_ricerca).chunk
