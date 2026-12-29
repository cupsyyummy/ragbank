"""Orchestratore: un caso alla volta, isolato per Case ID.

Flusso: lettura documenti -> indice del caso -> UNA ricerca per tutti i campi -> un agente per
campo -> revisione -> esito BOZZA con i costi. Nessuno stato resta tra un caso e l'altro.
"""

import tempfile
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from core.config import CONFIG, ConfigArchivio, ConfigModalita, Modalita
from core.embedding import Embedder
from core.indice import indicizza_pratica
from core.ricerca import cerca
from core.schemi import ChunkTrovato, GruppoQuery, RichiestaRicerca
from core.storage import ArchivioLocale
from core.famiglie import CatalogoFamiglie
from fei_agent.agenti import RispostaAgente, estrai_campo, estrai_gruppo
from fei_agent.agentico import cerca_aggiuntiva, proponi_query
from fei_agent.agentico_ampio import StrumentiAgentici, recupera_con_agentico_ampio
from fei_agent.campi import DEFINIZIONI_CLOUD, DefinizioneCampo, catalogo
from fei_agent.caricamento import DocumentoCaricato, carica_caso, pratica_da_documenti
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.llm import ModelloLinguistico
from fei_agent.revisore import EtichettaPosizione, rivedi_campo, risultato_non_nei_contratti, valuta_affidabilita
from fei_agent.schemi import Costi, EsitoCaso, RispostaCampoLLM, RisultatoCampo, Stato


MODO_AMPIO = "ampio"  # valore di ConfigFEI.modo_agentico per il recupero agentico ampio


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


def config_ricerca_fei(cfg: ConfigFEI = CONFIG_FEI) -> Mapping[Modalita, ConfigModalita]:
    """Configurazione di ricerca dell'agente FEI: quella di ragbank con la tau "form" di `ConfigFEI`."""
    if cfg.tau_form is None:
        return CONFIG
    return {**CONFIG, Modalita.FORM: replace(CONFIG[Modalita.FORM], tau=cfg.tau_form)}


def analizza_caso(
    richiesta: RichiestaCaso,
    embedder: Embedder,
    llm: ModelloLinguistico,
    cfg: ConfigFEI = CONFIG_FEI,
    config_ricerca: Mapping[Modalita, ConfigModalita] | None = None,
    agentico: bool = False,
    definizioni: Sequence[DefinizioneCampo] = DEFINIZIONI_CLOUD,
) -> EsitoCaso:
    """Analizza un caso. Indice e documenti vivono solo per la durata della chiamata.

    Con `agentico=True`, dopo il retrieval classico i campi ancora "non trovato" provano alcune
    ricerche aggiuntive (tetti in `ConfigFEI`); l'esito riporta anche il risultato classico.
    """
    config_ricerca = config_ricerca if config_ricerca is not None else config_ricerca_fei(cfg)
    documenti = carica_caso(list(richiesta.percorsi), cfg)
    per_nome = {d.documentName: d for d in documenti}

    def etichetta(nome: str, pagina: int, estratto: str) -> str:
        documento = per_nome.get(nome)
        return documento.etichetta_posizione(pagina, estratto) if documento else f"pag. {pagina}"

    with tempfile.TemporaryDirectory(prefix="fei_") as cartella:  # un archivio per caso
        archivio = ArchivioLocale(ConfigArchivio(cartella=Path(cartella)))
        risposta_indice = indicizza_pratica(
            pratica_da_documenti(richiesta.case_id, documenti), embedder, archivio
        )
        cat = catalogo(definizioni)
        ricerca = cerca(
            RichiestaRicerca(
                index_id=richiesta.case_id,
                modalita=Modalita.FORM,
                gruppi=[GruppoQuery(nome=d.campo.value, query=list(d.query)) for d in definizioni if not d.non_nei_contratti],
            ),
            archivio,
            embedder,
            cat,
            config_ricerca,
        )
        avvisi = tuple(f"{a.codice}" for a in (*risposta_indice.avvisi, *ricerca.avvisi))
        etichette = {c.chunk_id: _posizione_chunk(c, per_nome) for c in ricerca.chunk}
        costi = Costi(ricerche=1)
        propri_per_campo = {
            d.campo.value: [c for c in ricerca.chunk if d.campo.value in c.gruppi] for d in definizioni
        }
        visti = {campo: {c.chunk_id for c in propri} for campo, propri in propri_per_campo.items()}

        unita = _unita_di_estrazione(definizioni, cfg)

        def elabora(unita_campi: list[DefinizioneCampo]) -> tuple[list[RisultatoCampo], Costi]:
            """Una chiamata per unità: un gruppo di campi della stessa famiglia, o una valutazione da sola."""
            costi_unita = Costi()  # un contatore per unità: nessuna scrittura condivisa tra thread
            if len(unita_campi) == 1:  # campo singolo (valutazioni indipendenti): prompt solo suo
                d = unita_campi[0]
                propri = propri_per_campo[d.campo.value]
                agente = estrai_campo(d, propri, etichette, llm, costi_unita, cfg)
                return [rivedi_campo(d.campo, agente.risposta, propri, etichetta, agente.segnalazioni, cfg)], costi_unita
            con_passaggi = [d for d in unita_campi if propri_per_campo[d.campo.value]]
            unione: dict[str, ChunkTrovato] = {}  # i passaggi di tutti i campi del gruppo, una volta sola
            for d in con_passaggi:
                for c in propri_per_campo[d.campo.value]:
                    unione.setdefault(c.chunk_id, c)
            passaggi = list(unione.values())
            for d in con_passaggi:  # l'agentico non rilegge ciò che il modello ha già visto
                visti[d.campo.value] = set(unione)
            risposte = estrai_gruppo(con_passaggi, passaggi, etichette, llm, costi_unita, f"gruppo:{unita_campi[0].famiglia}", cfg)
            risultati_unita: list[RisultatoCampo] = []
            for d in unita_campi:
                agente = risposte.get(d.campo.value) or RispostaAgente(RispostaCampoLLM(stato=Stato.NON_TROVATO), ("nessun_passaggio",))
                risultati_unita.append(rivedi_campo(d.campo, agente.risposta, passaggi, etichetta, agente.segnalazioni, cfg))
            return risultati_unita, costi_unita

        # Le chiamate al modello sono indipendenti tra unità: partono insieme (tetto in config).
        # `map` restituisce i risultati nell'ordine delle unità, quindi l'esito resta deterministico.
        with ThreadPoolExecutor(max_workers=max(1, cfg.chiamate_parallele)) as pool:
            elaborati = list(pool.map(elabora, unita))
        per_campo_risultato: dict[str, RisultatoCampo] = {}
        for risultati_unita, costi_unita in elaborati:
            costi.unisci(costi_unita)
            per_campo_risultato.update({r.campo.value: r for r in risultati_unita})
        risultati: list[RisultatoCampo] = [
            risultato_non_nei_contratti(d.campo) if d.non_nei_contratti else per_campo_risultato[d.campo.value]
            for d in definizioni
        ]
        classico = EsitoCaso(richiesta.case_id, richiesta.etichetta, tuple(risultati), replace(costi, per_campo=dict(costi.per_campo)), avvisi)
        if not agentico:
            return classico
        if cfg.modo_agentico == MODO_AMPIO:
            strumenti = StrumentiAgentici(
                archivio, embedder, cat, config_ricerca, richiesta.case_id, per_nome, etichette,
                lambda c: _posizione_chunk(c, per_nome), cfg,
            )
            risultati = recupera_con_agentico_ampio(
                risultati, definizioni, unita, propri_per_campo, strumenti, llm, costi, etichetta,
            )
        else:
            risultati = recupera_con_agentico(
                risultati, richiesta.case_id, archivio, embedder, cat, config_ricerca, llm, costi,
                visti, etichette, per_nome, etichetta, cfg, definizioni,
            )
    return EsitoCaso(
        richiesta.case_id, richiesta.etichetta, tuple(risultati), costi, avvisi, esito_classico=classico
    )


def _unita_di_estrazione(definizioni: Sequence[DefinizioneCampo], cfg: ConfigFEI) -> list[list[DefinizioneCampo]]:
    """Unità di chiamata: i campi di una famiglia insieme (a gruppi di `campi_per_chiamata`), le valutazioni da sole."""
    unita: list[list[DefinizioneCampo]] = []
    per_famiglia: dict[str, list[DefinizioneCampo]] = {}
    for d in definizioni:
        if d.non_nei_contratti:
            continue
        if d.chiamata_separata:
            unita.append([d])
        else:
            per_famiglia.setdefault(d.famiglia, []).append(d)
    for campi in per_famiglia.values():
        passo = max(1, cfg.campi_per_chiamata)
        unita.extend(campi[i : i + passo] for i in range(0, len(campi), passo))
    return unita


def recupera_con_agentico(
    risultati: list[RisultatoCampo],
    case_id: str,
    archivio: ArchivioLocale,
    embedder: Embedder,
    catalogo: CatalogoFamiglie,
    config_ricerca: Mapping[Modalita, ConfigModalita],
    llm: ModelloLinguistico,
    costi: Costi,
    visti: dict[str, set[str]],
    etichette: dict[str, str],
    per_nome: dict[str, DocumentoCaricato],
    etichetta: EtichettaPosizione,
    cfg: ConfigFEI,
    definizioni: Sequence[DefinizioneCampo] = DEFINIZIONI_CLOUD,
) -> list[RisultatoCampo]:
    """Ricerche aggiuntive per i campi "non trovato", entro i tetti; estrazione solo sui chunk nuovi."""
    risultati = list(risultati)
    for indice, definizione in enumerate(definizioni):
        if definizione.non_nei_contratti:  # non sta nei contratti: nessuna ricerca aggiuntiva
            continue
        if any(s.startswith("errore_llm") for s in risultati[indice].segnalazioni):  # servizio giù: altre chiamate sarebbero sprecate
            continue
        usate: list[str] = list(definizione.query)  # anche le query classiche: niente ricerche ripetute
        for _ in range(cfg.max_ricerche_per_campo):
            if risultati[indice].stato is not Stato.NON_TROVATO or costi.ricerche_agentiche >= cfg.max_ricerche_agentiche:
                break
            query = proponi_query(definizione, usate, llm, costi, cfg)
            if query is None:
                break
            usate.append(query)
            costi.ricerche_agentiche += 1
            trovati = cerca_aggiuntiva(archivio, embedder, catalogo, config_ricerca, case_id, definizione, query)
            nuovi = [c for c in trovati if c.chunk_id not in visti[definizione.campo.value]]
            if not nuovi:  # niente di nuovo: nessuna chiamata di estrazione, nessun costo
                continue
            visti[definizione.campo.value].update(c.chunk_id for c in nuovi)
            etichette.update({c.chunk_id: _posizione_chunk(c, per_nome) for c in nuovi})
            agente = estrai_campo(definizione, nuovi, etichette, llm, costi, cfg)
            rivisto = rivedi_campo(definizione.campo, agente.risposta, nuovi, etichetta, agente.segnalazioni, cfg)
            if rivisto.stato is not Stato.NON_TROVATO:
                segnalato = replace(rivisto, segnalazioni=(*rivisto.segnalazioni, "recuperato_con_agentico"))
                risultati[indice] = valuta_affidabilita(segnalato, agente.risposta.confidenza, cfg)
    return risultati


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
