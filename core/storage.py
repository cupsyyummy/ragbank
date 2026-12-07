"""Archivio degli indici: interfaccia e versione su disco locale (in futuro Azure Blob).

Formato di una pratica, in una cartella con nome derivato dal caseID:
  manifest.json            versione attiva, scritto per ultimo con una sostituzione atomica
  accesso.json             ultima ricerca e versione a cui si riferisce (decisione A11)
  versioni/<id>/meta.json  caseID, modello, dimensione, versione_formato, creato_il
  versioni/<id>/chunks.jsonl, tokens.jsonl, embeddings.npy
Le versioni hanno nomi ordinati nel tempo. Operazioni sovrapposte sulla stessa pratica:
  - due salvataggi: vince l'ultimo iniziato (il nome della versione viene dall'ora di inizio);
    il salvataggio superato non attiva la sua versione e `salva` restituisce False; nessuno
    cancella versioni più recenti della propria, quindi l'indice attivo resta sempre leggibile;
  - lettura durante un salvataggio: si legge il manifest una volta sola e, se la versione
    sparisce, si riprova sulla nuova;
  - scadenza durante un salvataggio: si cancella solo se il manifest punta ancora alla
    versione giudicata scaduta.
  - finestra residua: tra il controllo di `_attiva` e la scrittura del manifest un salvataggio più
    vecchio può sovrascrivere uno più nuovo. Il manifest resta leggibile, ma l'avviso al salvataggio
    sovrascritto può risultare errato. Rimedio: scrittura condizionale, da fare in Fase 6.
Nessun pickle: i file restano leggibili e sicuri anche su uno storage remoto.
"""

import hashlib
import json
import os
import shutil
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from pydantic import AwareDatetime, BaseModel, ConfigDict, StrictInt, StrictStr, ValidationError

from core.config import ConfigArchivio
from core.indice import IndiceNonDisponibile, IndicePratica
from core.schemi import Chunk, Layout

MANIFEST = "manifest.json"
ACCESSO = "accesso.json"
VERSIONI = "versioni"
META = "meta.json"
CHUNKS = "chunks.jsonl"
TOKENS = "tokens.jsonl"
EMBEDDINGS = "embeddings.npy"
ERRORI_DI_LETTURA = (OSError, ValueError, KeyError, TypeError, ValidationError)

Orologio = Callable[[], datetime]


def adesso_utc() -> datetime:
    """Ora corrente in UTC."""
    return datetime.now(timezone.utc)


class _VersioneSparita(Exception):
    """La versione letta dal manifest è stata tolta da un salvataggio più recente."""


class _Meta(BaseModel):
    """Metadati di una versione, validati per intero alla lettura."""

    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)

    caseID: StrictStr
    modello: StrictStr
    dimensione: StrictInt
    versione_formato: StrictInt
    creato_il: AwareDatetime


class ArchivioIndici(Protocol):
    """Salvataggio e caricamento degli indici di pratica, con scadenza."""

    def salva(self, indice: IndicePratica) -> bool:
        """Salva l'indice sostituendo in modo atomico quello precedente; False se superato."""
        ...

    def carica(self, case_id: str) -> IndicePratica:
        """Carica l'indice; solleva IndiceNonDisponibile se manca o è scaduto."""
        ...

    def esiste(self, case_id: str) -> bool:
        """Vero se l'indice esiste e non è scaduto."""
        ...

    def elimina(self, case_id: str) -> None:
        """Cancella l'indice, se esiste."""
        ...

    def registra_ricerca(self, case_id: str) -> None:
        """Annota l'ora della ricerca, da cui riparte la scadenza."""
        ...

    def elimina_scaduti(self) -> int:
        """Cancella gli indici scaduti e restituisce quanti sono."""
        ...


class ArchivioLocale:
    """Archivio su disco locale."""

    def __init__(self, cfg: ConfigArchivio, orologio: Orologio = adesso_utc) -> None:
        self._cfg = cfg
        self._radice = cfg.cartella
        self._ttl = timedelta(minutes=cfg.ttl_minuti)
        self._grazia = timedelta(seconds=cfg.grazia_secondi)
        self._orologio = orologio

    # ------------------------------------------------------------ scrittura

    def salva(self, indice: IndicePratica) -> bool:
        """Scrive una versione nuova, la attiva con il manifest e toglie solo le più vecchie.

        Restituisce False se la versione non è diventata attiva perché un salvataggio iniziato
        dopo l'ha superata: in quel caso la sua cartella viene tolta.
        """
        base = self._cartella(indice.caseID)
        versione = _scrivi_versione(base, indice, self._meta(indice))
        self._attiva(base, versione)
        attivata = _leggi_manifest_o_none(base) == versione
        _togli_versioni_precedenti(base, versione)
        return attivata

    def elimina(self, case_id: str) -> None:
        """Cancella l'indice, se esiste."""
        shutil.rmtree(self._cartella(case_id), ignore_errors=True)

    def registra_ricerca(self, case_id: str) -> None:
        """Annota l'ora della ricerca sulla versione attiva, se ancora valida."""
        base = self._cartella(case_id)
        versione, _ = self._versione_valida(base, case_id)
        dati = {"versione": versione, "ultima_ricerca": self._orologio().isoformat()}
        try:
            self._scrivi_atomico(base / ACCESSO, dati)
        except OSError as errore:
            raise IndiceNonDisponibile("indice non disponibile") from errore

    def elimina_scaduti(self) -> int:
        """Cancella gli indici scaduti e le cartelle senza indice attivo da oltre la grazia."""
        if not self._radice.exists():
            return 0
        return sum(self._pulisci(base) for base in sorted(self._radice.iterdir()) if base.is_dir())

    # ------------------------------------------------------------ lettura

    def carica(self, case_id: str) -> IndicePratica:
        """Carica tutta una sola versione; se sparisce durante la lettura riprova sulla nuova."""
        base = self._cartella(case_id)
        for _ in range(self._cfg.tentativi_lettura):
            versione, meta = self._versione_valida(base, case_id)
            try:
                return self._leggi_indice(base, versione, meta)
            except _VersioneSparita:
                continue
        raise IndiceNonDisponibile("indice non disponibile: riprovare")

    def esiste(self, case_id: str) -> bool:
        """Vero se l'indice esiste e non è scaduto."""
        try:
            self._versione_valida(self._cartella(case_id), case_id)
        except IndiceNonDisponibile:
            return False
        return True

    # ------------------------------------------------------------ interni

    def _cartella(self, case_id: str) -> Path:
        """Cartella della pratica: il caseID non entra mai nel percorso (B25)."""
        return self._radice / hashlib.sha256(case_id.encode("utf-8")).hexdigest()

    def _meta(self, indice: IndicePratica) -> dict[str, Any]:
        """Metadati della versione da salvare."""
        return {
            "caseID": indice.caseID,
            "modello": indice.modello,
            "dimensione": indice.dimensione,
            "versione_formato": self._cfg.versione_formato,
            "creato_il": self._orologio().isoformat(),
        }

    def _attiva(self, base: Path, versione: str) -> None:
        """Attiva la versione solo se è più recente di quella attiva: vince l'ultimo iniziato.

        Se nel frattempo la versione è stata tolta da un salvataggio più recente, si attiva
        la versione completa più recente, così il manifest non punta mai a una cartella assente.
        """
        attiva = _leggi_manifest_o_none(base)
        if attiva is not None and attiva > versione:
            return
        self._scrivi_atomico(base / MANIFEST, {"versione": versione})
        if not (base / VERSIONI / versione / META).exists():
            recente = _versione_completa_piu_recente(base)
            if recente is not None:
                self._scrivi_atomico(base / MANIFEST, {"versione": recente})

    def _versione_valida(self, base: Path, case_id: str) -> tuple[str, _Meta]:
        """Versione attiva e suoi metadati; uno scaduto viene cancellato al primo accesso."""
        versione = _leggi_manifest(base)
        meta = _leggi_meta(base, versione, self._cfg.versione_formato)
        if meta.caseID != case_id or meta.versione_formato != self._cfg.versione_formato:
            raise IndiceNonDisponibile("indice non compatibile: reindicizzare la pratica")
        if self._scaduto(base, versione, meta):
            _elimina_se_ancora_attiva(base, versione)
            raise IndiceNonDisponibile("indice scaduto: reindicizzare la pratica")
        return versione, meta

    def _leggi_indice(self, base: Path, versione: str, meta: _Meta) -> IndicePratica:
        """Legge chunk, token e vettori dalla stessa cartella dei metadati."""
        cartella = base / VERSIONI / versione
        try:
            chunk = tuple(_chunk_da_dizionario(voce) for voce in _leggi_righe(cartella / CHUNKS))
            token = tuple(_token_da_riga(voce) for voce in _leggi_righe(cartella / TOKENS))
            vettori = np.load(cartella / EMBEDDINGS, allow_pickle=False)
        except FileNotFoundError as errore:
            if _leggi_manifest_o_none(base) != versione:
                raise _VersioneSparita from errore
            raise IndiceNonDisponibile("indice danneggiato") from errore
        except ERRORI_DI_LETTURA as errore:
            raise IndiceNonDisponibile("indice danneggiato") from errore
        _verifica_coerenza(meta, chunk, token, vettori)
        return IndicePratica(
            caseID=meta.caseID,
            modello=meta.modello,
            dimensione=meta.dimensione,
            chunk=chunk,
            embeddings=vettori.astype(np.float32),
            token_per_chunk=token,
            creato_il=meta.creato_il,
            ultima_ricerca=_ultima_ricerca(base, versione),
        )

    def _scaduto(self, base: Path, versione: str, meta: _Meta) -> bool:
        """Scaduto se sono passati ttl dall'ultima ricerca o, in mancanza, dalla creazione."""
        riferimento = _ultima_ricerca(base, versione) or meta.creato_il
        return self._orologio() >= riferimento + self._ttl

    def _pulisci(self, base: Path) -> int:
        """Pulisce una pratica: 1 se l'ha cancellata, altrimenti 0."""
        try:
            versione = _leggi_manifest(base)
            meta = _leggi_meta(base, versione)
            scaduto = self._scaduto(base, versione, meta)
        except IndiceNonDisponibile:
            if _piu_vecchia_di(base, self._grazia):
                shutil.rmtree(base, ignore_errors=True)
                return 1
            return 0
        if scaduto and _elimina_se_ancora_attiva(base, versione):
            return 1
        return 0

    def _scrivi_atomico(self, percorso: Path, dati: Any) -> None:
        """Scrive su un temporaneo e lo sostituisce; riprova se un lettore tiene aperto il file."""
        temporaneo = percorso.with_name(f".{percorso.name}.{uuid.uuid4().hex}.tmp")
        _scrivi_json(temporaneo, dati)
        for tentativo in range(self._cfg.tentativi_sostituzione):
            try:
                os.replace(temporaneo, percorso)
                return
            except PermissionError:
                if tentativo == self._cfg.tentativi_sostituzione - 1:
                    temporaneo.unlink(missing_ok=True)
                    raise
                time.sleep(self._cfg.attesa_tentativo_secondi)


def _scrivi_versione(base: Path, indice: IndicePratica, meta: dict[str, Any]) -> str:
    """Scrive tutti i file in una cartella di versione nuova, con nome ordinato nel tempo."""
    versione = f"{time.time_ns():020d}{uuid.uuid4().hex[:12]}"  # solo nome, non entra nei risultati
    cartella = base / VERSIONI / versione
    cartella.mkdir(parents=True)
    _scrivi_json(cartella / META, meta)
    _scrivi_righe(cartella / CHUNKS, (_chunk_in_dizionario(c) for c in indice.chunk))
    _scrivi_righe(cartella / TOKENS, (list(token) for token in indice.token_per_chunk))
    np.save(cartella / EMBEDDINGS, np.asarray(indice.embeddings, dtype=np.float32), allow_pickle=False)
    return versione


def _togli_versioni_precedenti(base: Path, versione: str) -> None:
    """Toglie le versioni più vecchie dell'attiva; le più recenti sono salvataggi in corso."""
    attiva = _leggi_manifest_o_none(base) or versione
    for cartella in (base / VERSIONI).iterdir():
        if cartella.name < attiva:
            shutil.rmtree(cartella, ignore_errors=True)


def _versione_completa_piu_recente(base: Path) -> str | None:
    """Nome della versione più recente che ha tutti i file."""
    complete = [
        cartella.name
        for cartella in (base / VERSIONI).iterdir()
        if all((cartella / nome).exists() for nome in (META, CHUNKS, TOKENS, EMBEDDINGS))
    ]
    return max(complete) if complete else None


def _elimina_se_ancora_attiva(base: Path, versione: str) -> bool:
    """Cancella la versione scaduta solo se il manifest punta ancora a lei."""
    if _leggi_manifest_o_none(base) != versione:
        return False  # nel frattempo la pratica è stata reindicizzata
    (base / MANIFEST).unlink(missing_ok=True)
    (base / ACCESSO).unlink(missing_ok=True)
    shutil.rmtree(base / VERSIONI / versione, ignore_errors=True)
    return True


def _leggi_manifest(base: Path) -> str:
    """Versione attiva indicata dal manifest."""
    versione = _leggi_manifest_o_none(base)
    if versione is None:
        raise IndiceNonDisponibile("indice non trovato")
    return versione


def _leggi_manifest_o_none(base: Path) -> str | None:
    """Versione attiva, o None se il manifest manca o non è valido."""
    try:
        manifest = json.loads((base / MANIFEST).read_text(encoding="utf-8"))
        versione = manifest["versione"]
    except ERRORI_DI_LETTURA:
        return None
    return versione if isinstance(versione, str) and versione.isalnum() else None


def _leggi_meta(base: Path, versione: str, formato_atteso: int | None = None) -> _Meta:
    """Metadati validati della versione.

    Con `formato_atteso` il formato è controllato prima dello schema: un indice di formato precedente
    (che può non avere più i campi attuali) risulta "non compatibile", non "danneggiato".
    """
    try:
        testo = (base / VERSIONI / versione / META).read_text(encoding="utf-8")
        if formato_atteso is not None and json.loads(testo).get("versione_formato") != formato_atteso:
            raise IndiceNonDisponibile("indice non compatibile: reindicizzare la pratica")
        return _Meta.model_validate_json(testo)
    except IndiceNonDisponibile:
        raise
    except ERRORI_DI_LETTURA as errore:
        raise IndiceNonDisponibile("indice danneggiato") from errore


def _ultima_ricerca(base: Path, versione: str) -> datetime | None:
    """Ora dell'ultima ricerca su questa versione, se registrata, leggibile e con fuso orario."""
    try:
        dati = json.loads((base / ACCESSO).read_text(encoding="utf-8"))
        if dati["versione"] != versione:
            return None
        quando = datetime.fromisoformat(dati["ultima_ricerca"])
    except ERRORI_DI_LETTURA:
        return None
    return quando if quando.tzinfo is not None else None


def _piu_vecchia_di(base: Path, grazia: timedelta) -> bool:
    """Vero se nessun file della cartella è stato modificato entro la grazia (ora reale)."""
    limite = time.time() - grazia.total_seconds()
    try:
        modifiche = [percorso.stat().st_mtime for percorso in [base, *base.rglob("*")]]
    except OSError:
        return False
    return max(modifiche) <= limite


def _verifica_coerenza(
    meta: _Meta, chunk: tuple[Chunk, ...], token: tuple[tuple[str, ...], ...], vettori: Any
) -> None:
    """Stesso numero di righe, dimensione salvata e valori finiti."""
    if vettori.ndim != 2 or not (len(chunk) == len(token) == vettori.shape[0]):
        raise IndiceNonDisponibile("indice danneggiato")
    if vettori.shape[1] != meta.dimensione or not np.all(np.isfinite(vettori)):
        raise IndiceNonDisponibile("indice danneggiato")


def _token_da_riga(riga: Any) -> tuple[str, ...]:
    """Riga di token: deve essere una lista di stringhe."""
    if not isinstance(riga, list) or not all(isinstance(voce, str) for voce in riga):
        raise ValueError("riga di token non valida")
    return tuple(riga)


def _chunk_in_dizionario(chunk: Chunk) -> dict[str, Any]:
    """Chunk in forma JSON."""
    dati = asdict(chunk)
    dati["layout"] = chunk.layout.value
    return dati


def _chunk_da_dizionario(dati: dict[str, Any]) -> Chunk:
    """Chunk ricostruito dalla forma JSON."""
    return Chunk(
        **{
            **dati,
            "pageIds": tuple(dati["pageIds"]),
            "pagine": tuple(dati["pagine"]),
            "layout": Layout(dati["layout"]),
        }
    )


def _scrivi_json(percorso: Path, dati: Any) -> None:
    """Scrive un file JSON."""
    percorso.write_text(json.dumps(dati, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _scrivi_righe(percorso: Path, righe: Iterator[Any]) -> None:
    """Scrive un oggetto JSON per riga."""
    with percorso.open("w", encoding="utf-8") as file:
        for riga in righe:
            file.write(json.dumps(riga, ensure_ascii=False, sort_keys=True) + "\n")


def _leggi_righe(percorso: Path) -> list[Any]:
    """Legge un oggetto JSON per riga."""
    with percorso.open(encoding="utf-8") as file:
        return [json.loads(riga) for riga in file if riga.strip()]
