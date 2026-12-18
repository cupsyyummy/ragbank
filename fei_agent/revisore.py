"""Revisore deterministico (codice, senza modello): citazioni, assenze, linguaggio, bozza.

Regole: nessuna risposta senza citazione verificata; "non trovato" non diventa mai "no";
il linguaggio di conformità viene segnalato e tolto; l'esito resta BOZZA.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from core.schemi import ChunkTrovato
from fei_agent.campi import Confronto, DefinizioneCampo, definizione
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.formati import data_iso, giorni, numero
from fei_agent.schemi import (
    Alternativa,
    Campo,
    Citazione,
    CitazioneLLM,
    RispostaCampoLLM,
    RisultatoCampo,
    Stato,
)

EtichettaPosizione = Callable[[str, int, str], str]  # (documento, pagina, estratto) -> "pag. 3" o "par. 4"
RE_MARCATORE_PAGINA = re.compile(r"\[pag\. (\d+)\]\s*")
RE_SPAZI = re.compile(r"\s+")


@dataclass(frozen=True)
class ChunkPulito:
    """Testo di un chunk senza marcatori di pagina, con i punti in cui cambia pagina."""

    documento: str
    testo: str  # normalizzato: spazi compattati, minuscolo
    pagine: tuple[tuple[int, int], ...]  # (offset, pagina): dalla posizione `offset` vale `pagina`
    pagina_iniziale: int
    chunk_id: str
    sezione: str = ""


def normalizza(testo: str) -> str:
    """Spazi compattati, minuscolo, virgolette uniformate: per confrontare un estratto col testo."""
    uniformato = testo.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    return RE_SPAZI.sub(" ", uniformato).strip().casefold()


def prepara_chunk(chunk: Sequence[ChunkTrovato]) -> list[ChunkPulito]:
    """Toglie i marcatori "[pag. N]" ricordando dove cambia pagina."""
    risultato: list[ChunkPulito] = []
    for c in chunk:
        pezzi: list[str] = []
        punti: list[tuple[int, int]] = []
        lunghezza = 0
        ultimo = 0
        for corrispondenza in RE_MARCATORE_PAGINA.finditer(c.testo):
            pezzo = normalizza_parziale(c.testo[ultimo : corrispondenza.start()])
            pezzi.append(pezzo)
            lunghezza += len(pezzo)
            punti.append((lunghezza, int(corrispondenza.group(1))))
            ultimo = corrispondenza.end()
        pezzi.append(normalizza_parziale(c.testo[ultimo:]))
        testo = normalizza("".join(pezzi))
        risultato.append(ChunkPulito(c.documentName, testo, tuple(punti), c.pagine[0], c.chunk_id, c.sezione))
    return risultato


def normalizza_parziale(testo: str) -> str:
    """Come `normalizza` ma senza togliere gli spazi ai bordi (i pezzi si riuniscono)."""
    return RE_SPAZI.sub(" ", testo.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")).casefold()


def _pagina(chunk: ChunkPulito, offset: int) -> int:
    pagina = chunk.pagina_iniziale
    for inizio, numero in chunk.pagine:
        if inizio <= offset:
            pagina = numero
    return pagina


def verifica_citazione(
    citazione: CitazioneLLM,
    chunk: Sequence[ChunkPulito],
    etichetta: EtichettaPosizione,
    cfg: ConfigFEI = CONFIG_FEI,
) -> Citazione | None:
    """La citazione è valida se l'estratto compare nei passaggi del documento citato."""
    estratto = normalizza(citazione.estratto)
    if len(estratto) < cfg.lunghezza_min_estratto:
        return None
    nome = normalizza(citazione.documento)
    for c in chunk:
        if nome and normalizza(c.documento) != nome:
            continue
        posizione = c.testo.find(estratto)
        if posizione >= 0:
            return Citazione(c.documento, etichetta(c.documento, _pagina(c, posizione), citazione.estratto), citazione.estratto.strip(), c.sezione)
    return None


def _rivedi_campo(
    campo: Campo,
    risposta: RispostaCampoLLM,
    chunk: Sequence[ChunkTrovato],
    etichetta: EtichettaPosizione,
    segnalazioni_iniziali: Sequence[str] = (),
    cfg: ConfigFEI = CONFIG_FEI,
) -> RisultatoCampo:
    """Applica le regole al risultato di un campo."""
    segnalazioni = list(segnalazioni_iniziali)
    pulito = prepara_chunk(chunk)
    note = risposta.note
    if note and _ha_conformita(note, cfg):
        segnalazioni.append("linguaggio_di_conformita_nelle_note")
        note = None
    valore = risposta.valore.strip() if risposta.valore else None
    if valore and _ha_conformita(valore, cfg):
        segnalazioni.append("linguaggio_di_conformita_nel_valore")

    if risposta.stato is Stato.NON_TROVATO:
        if valore:
            segnalazioni.append("valore_con_stato_non_trovato_scartato")
        return RisultatoCampo(campo, Stato.NON_TROVATO, None, note=note, segnalazioni=tuple(segnalazioni))

    if risposta.stato is Stato.CONFLITTO:
        alternative, fuori_tema = _alternative_verificate(risposta, pulito, etichetta, cfg, definizione(campo).termini_pertinenti)
        if fuori_tema:  # il valore resta, segnalato: decide l'analista (decisione del 17/12)
            segnalazioni.append("citazione_non_pertinente")
        if len(alternative) == 1:  # l'altra non regge: resta il valore citato, segnalato
            segnalazioni.append("conflitto_ridotto_a_una_alternativa")
            unica = alternative[0]
            return RisultatoCampo(campo, Stato.INFERENZA, unica.valore, unica.citazioni, (), note, tuple(segnalazioni))
        if len(alternative) < 2:
            segnalazioni.append("conflitto_senza_alternative_citate")
            return RisultatoCampo(campo, Stato.NON_TROVATO, None, note=note, segnalazioni=tuple(segnalazioni))
        return RisultatoCampo(campo, Stato.CONFLITTO, None, (), tuple(alternative), note, tuple(segnalazioni))

    if not valore or normalizza(valore) in cfg.valori_assenza_vietati:
        segnalazioni.append("assenza_scritta_come_valore")
        return RisultatoCampo(campo, Stato.NON_TROVATO, None, note=note, segnalazioni=tuple(segnalazioni))
    definita = definizione(campo)
    if definita.solo_dichiarato and risposta.stato is not Stato.FATTO:
        # criticità e applicabilità normativa: mai dedotte, né "sì" né "no"; serve una dichiarazione esplicita nei documenti
        segnalazioni.append("sino_senza_affermazione_esplicita")
        return RisultatoCampo(campo, Stato.NON_TROVATO, None, note=note, segnalazioni=tuple(segnalazioni))
    if definita.confronto is Confronto.SINO and normalizza(valore).startswith("no") and risposta.stato is not Stato.FATTO:
        # in ogni campo sì/no, "no" solo se il testo lo afferma: una deduzione non basta, il silenzio è "non trovato"
        segnalazioni.append("no_senza_affermazione_esplicita")
        return RisultatoCampo(campo, Stato.NON_TROVATO, None, note=note, segnalazioni=tuple(segnalazioni))
    citazioni, scartate = _citazioni_verificate(risposta.citazioni, pulito, etichetta, cfg)
    if not citazioni:
        segnalazioni.append("senza_citazione_verificata")
        return RisultatoCampo(campo, Stato.NON_TROVATO, None, note=None, segnalazioni=tuple(segnalazioni))
    if scartate:
        segnalazioni.append("citazioni_non_verificate_scartate")
    citazioni, fuori_tema = _separa_pertinenti(citazioni, definita.termini_pertinenti)
    if fuori_tema:  # nessuna citazione parla dell'argomento: il valore resta, segnalato e mai con sicurezza alta
        segnalazioni.append("citazione_non_pertinente")
    valore, stato = _nel_formato_del_modulo(definita, valore, risposta.stato, segnalazioni, cfg)
    return RisultatoCampo(campo, stato, valore, tuple(citazioni), (), note, tuple(segnalazioni))


def _nel_formato_del_modulo(
    definita: DefinizioneCampo, valore: str, stato: Stato, segnalazioni: list[str], cfg: ConfigFEI
) -> tuple[str, Stato]:
    """Porta il valore nel formato del modulo BCE (date AAAA-MM-GG, giorni, importi) o lo segnala.

    La conversione di un preavviso in mesi o settimane in giorni è una deduzione: stato "inferenza".
    """
    tipo = definita.confronto
    if tipo is Confronto.DATA:
        iso = data_iso(valore)
        if iso is None:
            segnalazioni.append("formato_non_conforme_al_modulo")
            return valore, stato
        return iso, stato
    if tipo is Confronto.GIORNI:
        trovato = giorni(valore, cfg)
        if trovato is None:
            segnalazioni.append("formato_non_conforme_al_modulo")
            return valore, stato
        numero_giorni, convertito = trovato
        if convertito:
            segnalazioni.append("convertito_in_giorni")
            return numero_giorni, Stato.INFERENZA
        return numero_giorni, stato
    if tipo is Confronto.NUMERO:
        cifre = numero(valore)
        if cifre is None:
            segnalazioni.append("formato_non_conforme_al_modulo")
            return valore, stato
        return cifre, stato
    if definita.opzioni:
        ammesse = {normalizza(o) for o in definita.opzioni}
        usate = [normalizza(o).strip(" .") for o in valore.split(";") if o.strip()]
        if not usate or any(o not in ammesse for o in usate):
            segnalazioni.append("opzione_fuori_modulo")
    return valore, stato


def _citazioni_verificate(
    citazioni: Sequence[CitazioneLLM],
    chunk: Sequence[ChunkPulito],
    etichetta: EtichettaPosizione,
    cfg: ConfigFEI = CONFIG_FEI,
) -> tuple[list[Citazione], int]:
    """Citazioni verificate (senza doppioni) e numero di quelle non ritrovate nei passaggi."""
    viste: set[tuple[str, str]] = set()
    risultato: list[Citazione] = []
    scartate = 0
    for c in citazioni:
        valida = verifica_citazione(c, chunk, etichetta, cfg)
        if valida is None:
            scartate += 1
        elif (valida.documento, valida.estratto) not in viste:
            viste.add((valida.documento, valida.estratto))
            risultato.append(valida)
    return risultato, scartate


def _separa_pertinenti(citazioni: Sequence[Citazione], termini: Sequence[str]) -> tuple[list[Citazione], bool]:
    """Le citazioni che parlano dell'argomento del campo; se nessuna lo fa restano tutte, con `fuori_tema` vero.

    Senza termini di pertinenza per il campo non si controlla nulla.
    """
    if not termini:
        return list(citazioni), False
    pertinenti = [c for c in citazioni if any(re.search(t, c.estratto, re.IGNORECASE) for t in termini)]
    return (pertinenti, False) if pertinenti else (list(citazioni), True)


def _alternative_verificate(
    risposta: RispostaCampoLLM, chunk: Sequence[ChunkPulito], etichetta: EtichettaPosizione, cfg: ConfigFEI,
    termini_pertinenti: Sequence[str] = (),
) -> tuple[list[Alternativa], bool]:
    """Alternative con citazione verificata e valori diversi tra loro; vero se qualcuna ha solo citazioni fuori tema."""
    risultato: list[Alternativa] = []
    fuori_tema = False
    visti: set[str] = set()
    for alternativa in risposta.alternative:
        valore = alternativa.valore.strip()
        chiave = normalizza(valore)
        citazioni, _ = _citazioni_verificate(alternativa.citazioni, chunk, etichetta, cfg)
        citazioni, fuori = _separa_pertinenti(citazioni, termini_pertinenti)
        if valore and citazioni and chiave not in cfg.valori_assenza_vietati and chiave not in visti:
            visti.add(chiave)
            risultato.append(Alternativa(valore, tuple(citazioni)))
            fuori_tema = fuori_tema or fuori
    return risultato, fuori_tema


def _ha_conformita(testo: str, cfg: ConfigFEI) -> bool:
    return any(re.search(termine, testo, re.IGNORECASE) for termine in cfg.termini_conformita)


def risultato_non_nei_contratti(campo: Campo) -> RisultatoCampo:
    """Campo che non sta nei contratti: "non trovato" da compilare a mano, senza ricerca né modello."""
    return RisultatoCampo(
        campo, Stato.NON_TROVATO, None, segnalazioni=("non_presente_nei_contratti",),
        richiede_revisione=True, motivi_revisione=("non presente nei contratti: da compilare a mano",),
    )


def rivedi_campo(
    campo: Campo,
    risposta: RispostaCampoLLM,
    chunk: Sequence[ChunkTrovato],
    etichetta: EtichettaPosizione,
    segnalazioni_iniziali: Sequence[str] = (),
    cfg: ConfigFEI = CONFIG_FEI,
) -> RisultatoCampo:
    """Applica le regole al risultato di un campo e valuta quanto è affidabile (sicurezza e revisione)."""
    risultato = _rivedi_campo(campo, risposta, chunk, etichetta, segnalazioni_iniziali, cfg)
    return valuta_affidabilita(risultato, risposta.confidenza, cfg)


def valuta_affidabilita(risultato: RisultatoCampo, confidenza_llm: str | None, cfg: ConfigFEI = CONFIG_FEI) -> RisultatoCampo:
    """Sicurezza (alta/media/bassa) e bisogno di revisione, con regole in codice.

    Non trovato e conflitto vanno sempre rivisti; un valore dedotto non supera "media"; la sicurezza
    dichiarata dal modello è un tetto, mai un aumento; segnalazioni del revisore abbassano a "media".
    """
    motivi: list[str] = []
    if risultato.stato is Stato.NON_TROVATO:
        return replace(risultato, confidenza="", richiede_revisione=True, motivi_revisione=("non trovato: da compilare a mano",))
    da_rivedere = [s for s in risultato.segnalazioni if s in cfg.segnalazioni_da_rivedere]
    if risultato.stato is Stato.CONFLITTO:
        motivo_segnalazioni = ("segnalazioni: " + ", ".join(da_rivedere),) if da_rivedere else ()
        return replace(risultato, confidenza="bassa", richiede_revisione=True,
                       motivi_revisione=("le fonti dicono cose diverse: serve una scelta", *motivo_segnalazioni))
    ordine = cfg.ordine_confidenza
    livello = confidenza_llm if confidenza_llm in ordine else cfg.confidenza_predefinita
    if risultato.stato is Stato.INFERENZA:
        livello = min(livello, cfg.confidenza_tetto_dedotto, key=ordine.index)
        motivi.append("valore dedotto, non dichiarato nel testo")
    if da_rivedere:
        livello = min(livello, cfg.confidenza_tetto_dedotto, key=ordine.index)
        motivi.append("segnalazioni: " + ", ".join(da_rivedere))
    if livello != ordine[-1] and not motivi:
        motivi.append(f"sicurezza {livello}")
    return replace(risultato, confidenza=livello, richiede_revisione=bool(motivi),
                   motivi_revisione=tuple(motivi))
