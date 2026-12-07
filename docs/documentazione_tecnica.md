# Documentazione tecnica: servizio RAG per la compilazione del form dalle pratiche

Stato del documento: scritto il 25/11/2026 leggendo il codice di `core/`, `eval/`, `tests/`, la
configurazione e i documenti in `docs/`. Fasi 0-5 completate; Fase 6 (API Azure Functions) non
iniziata. Tutti gli esempi sono **inventati** (nomi come "Banca Esempio S.p.A.", domini `.example`,
numeri fittizi). I punti dubbi sono stati chiariti con l'utente il 25/11/2026 (sez. 12).

## Indice

1. [Panoramica e architettura](#1-panoramica-e-architettura)
2. [Moduli di `core/`](#2-moduli-di-core)
3. [Configurazione](#3-configurazione)
4. [Librerie e dipendenze](#4-librerie-e-dipendenze)
5. [Algoritmi passo per passo](#5-algoritmi-passo-per-passo)
6. [Schemi di input e output, avvisi ed errori](#6-schemi-di-input-e-output-avvisi-ed-errori)
7. [Valutazione: gold set, metriche, generatore sintetico, taratura](#7-valutazione)
8. [Test](#8-test)
9. [Limiti noti, Fase 7 e Fase 6](#9-limiti-noti-cose-rimandate-e-cosa-manca)
10. [Incongruenze tra codice e documenti](#10-incongruenze-tra-codice-e-documenti)
11. [Glossario](#11-glossario)
12. [Punti chiariti con l'utente](#12-punti-chiariti-con-lutente-25112026)

---

## 1. Panoramica e architettura

### 1.1 Scopo

Un agente Copilot Studio deve compilare un form a partire da una **pratica** di outsourcing
bancario: 13-18 PDF in italiano (circa 10 pagine ciascuno) già passati dall'OCR di AI Builder.
Oggi un classificatore LLM legge tutte le pagine (circa 570 crediti per pratica, specifica sez. 1).
Questo servizio lo sostituisce **senza usare LLM**: indicizza i documenti della pratica e, per ogni
**famiglia** di campi del form, restituisce solo i passaggi (chunk) pertinenti. L'estrazione dei
valori resta all'agente.

Fuori ambito (specifica sez. 11): estrazione dei valori, OCR, reranker, segmentazione semantica.

### 1.2 Flusso end-to-end

```text
Flusso OCR (AI Builder)                         Agente Copilot Studio
        │ JSON della pratica                           │ index_id = caseID
        ▼                                              ▼
  POST /index  ─────────────────────────►  POST /search (una chiamata, tutte le famiglie,
        │                                   modalità "form"; oppure query di una domanda,
        ▼                                   modalità "domanda")
 core.indice.indicizza_pratica                         │
   1. analizza_pratica        (schema pydantic)        ▼
   2. valida_pratica          (normalizzazione,  core.ricerca.analizza_richiesta
                               avvisi)            core.ricerca.cerca
   3. crea_chunk per documento                     1. archivio.carica(index_id)
        pulizia → indice → righe → sezioni         2. verifica_compatibilita (modello)
        → dimensioni → Chunk                       3. archivio.registra_ricerca
   4. tokenizza(testo_indicizzato)  → token BM25   4. trova_candidati (per gruppo, query,
   5. embedder.codifica_passaggi    → vettori         documento: top-k denso + top-k BM25,
   6. archivio.salva (versione + manifest)            unione, tau, preferenza per tipo)
   7. RispostaIndice (conteggi, avvisi)            5. verifica_query_ufficiali ("form")
                                                   6. componi_risultato (deduplica, ordine)
                                                   7. RispostaRicerca
```

Il testo completo dei documenti non passa mai dall'agente: lo riceve solo `POST /index` dal flusso
OCR; l'agente riceve solo i chunk selezionati.

### 1.3 Struttura delle cartelle (stato attuale)

```text
Nuova cartella/
├── CLAUDE.md, CLAUDE.txt         regole del progetto (CLAUDE.txt è una copia identica)
├── pyproject.toml                metadati, configurazione pytest (pythonpath ".", testpaths "tests")
├── requirements.txt              pydantic, numpy, rank-bm25, snowballstemmer, sentence-transformers
├── requirements-dev.txt          -r requirements.txt + pytest
├── .gitignore                    data/real/, data/indici/, .venv/, .pytest_cache/
├── config/famiglie.json          5 famiglie, 39 query ufficiali, tipi attesi
├── core/                         logica pura, nessuna dipendenza da Azure
│   ├── config.py                 tutti i parametri (dataclass frozen) e CONFIG per modalità
│   ├── schemi.py                 modelli pydantic di input/output, dataclass interne, avvisi
│   ├── input.py                  lettura, validazione e normalizzazione della pratica
│   ├── chunking/                 da documento normalizzato a chunk
│   │   ├── __init__.py           esporta crea_chunk, ContatoreToken, ContatoreStimato
│   │   ├── tipi.py               TipoRiga, TipoBlocco, RigaClassificata, Frammento, Blocco, Sezione, ParteChunk
│   │   ├── contatore.py          interfaccia ContatoreToken e stima parole × fattore
│   │   ├── geometria.py          spazio verticale e "stessa altezza" tra righe
│   │   ├── pulizia.py            intestazioni, piè di pagina, numeri di pagina
│   │   ├── indice_doc.py         blocchi di indice (sommario) del documento
│   │   ├── righe.py              classificazione delle righe (titoli, etichette, elenchi, caselle, tabelle)
│   │   ├── paragrafi.py          paragrafi e blocchi indivisibili
│   │   ├── titoli.py             sezioni e percorso gerarchico
│   │   ├── layout.py             clausole oppure modulo etichetta-valore
│   │   ├── dimensioni.py         chunk unico, unione delle corte, divisione con overlap, rendering
│   │   └── pipeline.py           composizione dei passi e metadati dei Chunk
│   ├── tokenizzazione.py         token BM25 e token di tipo
│   ├── telefono.py               riconoscimento dei telefoni (A31)
│   ├── bm25.py                   IndiceBM25 (BM25Plus per documento, filtro A2)
│   ├── embedding.py              interfaccia Embedder, normalizza, adattatore sentence-transformers
│   ├── indice.py                 IndicePratica, costruisci_indice, indicizza_pratica
│   ├── storage.py                ArchivioIndici, ArchivioLocale (versioni, manifest, TTL)
│   ├── famiglie.py               catalogo famiglie, hash delle query ufficiali, tipi attesi (A32)
│   ├── ricerca.py                analizza_richiesta, trova_candidati, componi_risultato, cerca
│   └── risorse/stopword_it.txt   184 righe (commenti compresi), scritte per il progetto
├── eval/                         valutazione (dipende da core, mai il contrario)
│   ├── gold.py                   RigaGold, CasoDomanda, lettura/scrittura CSV
│   ├── metriche.py               confronto estratti, esiti per campo, riepilogo aggregato
│   ├── esegui.py                 valutazione di "form" e "domanda", cache vettori query
│   ├── taratura.py               griglia di parametri con il modello vero
│   └── sintetico/                generatore deterministico del gold set sintetico (A33)
│       ├── blocchi.py, documenti.py, impagina.py, riempitivo.py, scenari.py, genera.py
├── docs/                         specifica, piano, stato, taratura, tipi_documento, famiglie/
├── tests/                        12 file di test, embedder finto, fixture sintetiche
└── data/                         real/ (MAI letta) e indici/ (indici salvati): fuori dal repository
```

Previsti dal piano ma **non ancora presenti**: `function_app.py`, `host.json`, `api/handlers.py`
(Fase 6), `cli.py`, `README.md` (Fase 8).

### 1.4 Regole architetturali

- `core/` non importa mai `api`, `eval` o Azure: lo verifica `tests/test_input.py::test_core_non_dipende_da_azure`.
- `sentence_transformers` e `torch` sono importati **solo** dentro `EmbedderSentenceTransformers`
  e `_opzioni_modello`, al momento della costruzione: i test non li caricano.
- Il modello di embedding è dietro il protocollo `Embedder`, sostituibile e falsificabile
  (`tests/embedder_finto.py`).
- Tutti i parametri numerici stanno in `core/config.py` (dataclass `frozen=True`, quindi hashable e
  usabili come chiave di `lru_cache`).
- Determinismo (B28): ordinamenti stabili, parità risolte per posizione, nessuna casualità nel
  servizio (la casualità esiste solo nel generatore sintetico, con seme fisso).
- Riservatezza nei log (B29): avvisi ed errori contengono identificativi e conteggi, mai testo dei
  documenti né valori dell'input; i campi testuali delle dataclass hanno `repr=False`.

### 1.5 Responsabilità dei moduli (sintesi)

| Modulo | Responsabilità | Decisioni principali |
| --- | --- | --- |
| `core/config.py` | parametri e `CONFIG` per modalità | A1, A7, A11, A23-A26, A32 |
| `core/schemi.py` | contratti dati | B3, B21, B29 |
| `core/input.py` | validazione e normalizzazione | B1-B5, B21, B23 |
| `core/chunking/*` | chunking strutturale | A3, A4, A5, A8, A16-A19, B6-B13, B26 |
| `core/tokenizzazione.py`, `core/telefono.py` | token BM25 e token di tipo | A5, A15, A20-A22, A27-A31, B15, B16 |
| `core/bm25.py` | BM25Plus per documento | A2, B19 |
| `core/embedding.py` | embedding normalizzati | A23, A25 |
| `core/indice.py` | costruzione e indicizzazione completa | A10 |
| `core/storage.py` | persistenza, versioni, scadenza | A10, A11, B25 |
| `core/famiglie.py` | query ufficiali, tipi attesi | A9, A32, B20, B22 |
| `core/ricerca.py` | ricerca ibrida | A1, A2, A9, A14, B17-B19, B24 |
| `eval/*` | gold, metriche, taratura | A13 (parziale), A24, A26, A33, B27, B30 |

---

## 2. Moduli di `core/`

Le firme sono riportate come nel codice. "Pubblica" = senza underscore iniziale.

### 2.1 `core/config.py`

Contiene solo dataclass di configurazione, due enumerazioni e le istanze predefinite. È descritto in
dettaglio nella [sezione 3](#3-configurazione).

- Costanti: `PERCORSO_STOPWORD` (`core/risorse/stopword_it.txt`), `PERCORSO_FAMIGLIE`
  (`config/famiglie.json`, risolto rispetto alla cartella del pacchetto).
- Enumerazioni (`StrEnum`, Python 3.11+):
  - `Modalita`: `FORM = "form"`, `DOMANDA = "domanda"`.
  - `Canali`: `UNIONE = "unione"`, `DENSO = "denso"`, `BM25 = "bm25"` (varianti della valutazione).
- Dataclass: `ConfigInput`, `ConfigChunking`, `ConfigTokenizzazione`, `ConfigBM25`,
  `ConfigEmbedding`, `ConfigArchivio`, `ConfigIndice` (le raccoglie), `ConfigModalita`,
  `ConfigTipiDocumento`, `ConfigRicerca`.
- Istanze: `CONFIG_INPUT`, `CONFIG_CHUNKING`, `CONFIG_TOKENIZZAZIONE`, `CONFIG_BM25`,
  `CONFIG_INDICE`, `CONFIG` (dizionario per modalità), `CONFIG_RICERCA`.
- `ConfigModalita.__post_init__` solleva `ValueError("k e preferenza per tipo devono essere non
  negativi")` se `k_denso`, `k_bm25`, `delta_k_tipo_atteso` o `delta_tau_tipo_atteso` sono negativi:
  una preferenza negativa penalizzerebbe i documenti del tipo atteso (contro "mai esclusione").

### 2.2 `core/schemi.py`

Definisce i contratti dati. Due famiglie di oggetti: **modelli pydantic** per ciò che entra o esce
dal servizio, **dataclass frozen** per gli oggetti interni.

#### Funzioni e tipi di supporto

- `RE_SURROGATI = re.compile("[\ud800-\udfff]")`: surrogati Unicode isolati, accettati da
  `json.loads` ma non codificabili in UTF-8.
- `_verifica_identificativo(valore: str) -> str`: rifiuta un identificativo vuoto o di soli spazi
  (`PydanticCustomError("identificativo_vuoto")`) o con surrogati (`identificativo_non_valido`).
- `Identificativo = Annotated[StrictStr, AfterValidator(_verifica_identificativo)]`: usato per
  `caseID`, `documentID`, `index_id`, `GruppoQuery.nome`.
- `_verifica_testo_query(valore: str) -> str` e `TestoQuery`: come sopra per le query
  (`query_vuota`, `query_non_valida`).
- `_ModelloInput(BaseModel)`: base degli schemi di input con
  `ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)`: immutabili, campi
  sconosciuti ignorati, nessun valore dell'input nei messaggi di errore.

#### Modelli di input (POST /index)

| Modello | Campo | Tipo e vincoli |
| --- | --- | --- |
| `LineaOCR` | `text` | `StrictStr` (`repr=False`) |
| | `top`, `left`, `width`, `height` | `StrictFloat`; il validatore `_intero_enorme_come_infinito` (mode `before`) trasforma un intero non convertibile in float (overflow) in ±infinito, così diventa un avviso `coordinate_anomale` invece di un errore |
| `PaginaInput` | `pageNumber` | `StrictInt`, 1 ≤ n ≤ `numero_pagina_max` (100.000) |
| | `pageText` | `StrictStr` |
| | `lines` | `list[LineaOCR]` |
| `DocumentoInput` | `documentID` | `Identificativo` |
| | `documentName` | `StrictStr` |
| | `documentType` | `StrictStr = ""`; `null` diventa `""` (validatore `_tipo_nullo_come_vuoto`) |
| | `pageCount` | `StrictInt ≥ 0` |
| | `pages` | `list[PaginaInput]` (anche vuota: produce un avviso) |
| `PraticaInput` | `caseID` | `Identificativo` |
| | `documents` | `list[DocumentoInput]`, almeno 1; `documentID` duplicati rifiutati (`documento_duplicato`, B3) |

"Strict" significa che pydantic non converte i tipi: `"3"` non vale come intero, `1` non vale come
stringa. Gli interi però valgono come `StrictFloat` (pydantic accetta int per float strict:
verificato da `test_coordinate_ai_limiti_e_intere`).

#### Avvisi

`CodiceAvviso(StrEnum)`, codici stabili:

| Codice | Origine | Quando |
| --- | --- | --- |
| `documento_senza_pagine` | input | `pages` vuota |
| `pagina_duplicata` | input | stesso `pageNumber` ripetuto: si tiene la prima (B2) |
| `page_count_incoerente` | input | `pageCount` ≠ pagine uniche presenti |
| `pagine_mancanti` | input | meno pagine ≤ `pageCount` di quante dichiarate |
| `pagina_oltre_page_count` | input | `pageNumber` > `pageCount` |
| `page_text_incoerente` | input | `pageText` diverso da `lines` dopo la compattazione degli spazi (B4) |
| `righe_assenti` | input | `lines` senza testo: righe da `pageText`, senza coordinate (B1) |
| `pagina_vuota` | input | né `lines` né `pageText` hanno testo (B23) |
| `coordinate_anomale` | input | righe con coordinate fuori 0-1 o riquadro fuori pagina (B21) |
| `testo_non_valido` | input | surrogati sostituiti con `�` nel testo o nei metadati |
| `documento_senza_chunk` | chunking | nessun testo indicizzabile (B23) |
| `paragrafo_diviso_per_frasi` | chunking | paragrafo oltre il massimo diviso per frasi (A3) |
| `blocco_oltre_massimo` | chunking | blocco indivisibile (o frase) oltre il massimo (A4) |
| `query_non_ufficiali` | ricerca | in "form" l'hash delle query non coincide (B20) |
| `gruppo_sconosciuto` | ricerca | nome di gruppo che non è una famiglia |
| `gruppo_duplicato` | ricerca | stesso nome di gruppo ripetuto |
| `famiglie_mancanti` | ricerca | famiglie del catalogo assenti dalla richiesta |
| `query_diverse` | ricerca | gruppo noto con query diverse da quelle ufficiali |

`Avviso(BaseModel, frozen)`: `codice: CodiceAvviso`, `messaggio: str`, `documentID: str | None`,
`pageNumber: int | None`.

#### Dataclass interne della pratica normalizzata

| Classe | Campi |
| --- | --- |
| `RigaNormalizzata` | `testo` (spazi compattati), `pagina`, `top`, `left`, `width`, `height` (tutti `None` se le coordinate non sono affidabili); proprietà `ha_coordinate` (`top is not None`) |
| `PaginaNormalizzata` | `pageNumber`, `pageId` (`"{documentID}_P{pageNumber}"`), `righe: tuple`, `ha_coordinate` (vero solo se tutte le righe le hanno) |
| `DocumentoNormalizzato` | `documentID`, `documentName`, `documentType`, `pagine` (uniche, ordinate) |
| `PraticaNormalizzata` | `caseID`, `documenti` (ordine di input) |

#### Chunk

`Layout(StrEnum)`: `CLAUSOLE = "clausole"`, `MODULO = "modulo"`.

`Chunk` (dataclass frozen): `caseID`, `documentID`, `documentName`, `documentType`, `chunk_id`
(`"{documentID}#{posizione:04d}"`), `posizione` (indice nel documento, da 0), `pageIds: tuple[str]`,
`pagine: tuple[int, int]` (prima e ultima), `sezione`, `percorso`, `parte: str | None` (`"1/2"`),
`testo` (restituito, con `[pag. N]`), `testo_indicizzato` (percorso + testo senza marcatori),
`layout`.

#### Ricerca

| Modello | Campi |
| --- | --- |
| `GruppoQuery` (input) | `nome: Identificativo`, `query: list[TestoQuery]` (almeno 1) |
| `RichiestaRicerca` (input) | `index_id: Identificativo`, `modalita: Modalita` (valore non valido = errore `enum`), `gruppi: list[GruppoQuery]` (almeno 1) |
| `Canale(StrEnum)` | `DENSO = "denso"`, `BM25 = "bm25"` |
| `ChunkTrovato` (output) | `chunk_id`, `documentName`, `pageIds: list[str]`, `pagine: list[int]`, `sezione`, `percorso`, `gruppi: list[str]`, `trovato_da: list[Canale]`, `coseno: float`, `testo` |
| `RispostaRicerca` (output) | `index_id`, `modalita`, `query_ufficiali: bool`, `avvisi: list[Avviso]`, `chunk: list[ChunkTrovato]` |
| `RispostaIndice` (output) | `index_id`, `documenti: int`, `chunk: int`, `modello_embedding: str`, `avvisi: list[Avviso]` |

### 2.3 `core/input.py`

Lettura, validazione e normalizzazione della pratica (Fase 1).

**Classi**

- `DettaglioErrore(campo: str, codice: str)`: campo non valido (percorso pydantic unito con `.`,
  per esempio `documents.0.pages.1.pageNumber`) e tipo di errore (`int_type`, `missing`,
  `identificativo_vuoto`...), **senza il valore ricevuto**. Riusata anche dalla ricerca.
- `ErroreInputPratica(ValueError)`: messaggio `"input non valido: N errori"`, attributo
  `dettagli: tuple[DettaglioErrore, ...]`.

**Funzioni pubbliche**

`analizza_pratica(dati: object) -> PraticaInput`
: Esegue `PraticaInput.model_validate(dati)`. In caso di `ValidationError` costruisce i dettagli con
  `errore.errors(include_url=False, include_input=False, include_context=False)` e solleva
  `ErroreInputPratica` **fuori** dal blocco `except`, così l'eccezione originale (che contiene i
  valori) non resta collegata come `__context__`.

`valida_pratica(pratica: PraticaInput, cfg: ConfigInput = CONFIG_INPUT) -> tuple[PraticaNormalizzata, list[Avviso]]`
: Normalizza ogni documento con `_normalizza_documento` e raccoglie gli avvisi nell'ordine dei
  documenti. Non solleva mai: le incoerenze di contenuto diventano avvisi (specifica sez. 3).

**Funzioni private principali**

| Funzione | Cosa fa |
| --- | --- |
| `_normalizza_documento(documento, cfg)` | `_seleziona_pagine`, `_controlla_page_count`, riparazione dei surrogati in nome e tipo (avviso `testo_non_valido`), normalizzazione di ogni pagina |
| `_seleziona_pagine(documento)` | nessuna pagina → avviso `documento_senza_pagine`; ordina con `sorted` per `pageNumber` (stabile) e, tra i duplicati, tiene la prima ricevuta (B2) |
| `_controlla_page_count(documento, pagine, cfg)` | `page_count_incoerente` se il numero differisce; `pagine_mancanti` calcolato senza scorrere `1..pageCount` (che può essere enorme); un avviso `pagina_oltre_page_count` per ogni pagina oltre |
| `_normalizza_pagina(document_id, pagina, cfg)` | sceglie la fonte: `lines` con testo (B1), altrimenti `pageText` (avviso `righe_assenti`), altrimenti `pagina_vuota` |
| `_righe_da_linee(...)` | righe nell'ordine dell'OCR (B5, mai riordinate per coordinate); confronta `"\n".join(lines)` e `pageText` dopo `_compatta` (B4) |
| `_righe_da_page_text(...)` | una riga per ogni riga non vuota di `pageText`, senza coordinate |
| `_riga_da_linea(linea, numero_pagina, cfg)` | compatta il testo; se `_coordinate_valide` è falso tiene la riga ma toglie tutte le coordinate (B21) |
| `_coordinate_valide(linea, cfg)` | ogni valore finito e in `[coordinata_min, coordinata_max]`; inoltre `top + height` e `left + width` ≤ `coordinata_max + tolleranza_riquadro` (0,01) |
| `_compatta(testo)` | `" ".join(testo.split())` |
| `_ripara_testo`, `_ripara_pagina` | sostituiscono i surrogati con `U+FFFD` |
| `_numero_leggibile(valore, cfg)` | nei messaggi un numero oltre 100.000 diventa `"oltre 100000"` |

Esempio (inventato): una pagina con `lines` = `["CONTRAENTE", ": Banca Esempio S.p.A."]` e
`pageText` = `"CONTRAENTE\n:  Banca Esempio S.p.A."` è coerente (gli spazi doppi si compattano);
con `pageText` = `"CONTRAENTE"` produce `page_text_incoerente` e si usano comunque le `lines`.

### 2.4 `core/chunking/`

Il pacchetto esporta `crea_chunk`, `ContatoreToken`, `ContatoreStimato`. L'algoritmo completo è
spiegato nella [sezione 5.1](#51-chunking); qui l'elenco delle API.

#### `tipi.py`

- `TipoRiga(StrEnum)`: `testo`, `titolo`, `etichetta`, `valore`, `elenco`, `casella`, `tabella`.
- `TipoBlocco(StrEnum)`: `paragrafo`, `elenco`, `coppia`, `caselle`, `tabella` (unità mai spezzate,
  salvo i paragrafi oltre il massimo).
- `RigaClassificata(riga, tipo, livello=0, gruppo_tabella=None, seconda=None)`: `livello` vale per
  i titoli; `gruppo_tabella` identifica la tabella; `seconda` è la riga di testo di una voce con il
  numero su riga propria (resta separata per conservare pagina e posizione).
- `Frammento(testo, pagina, separatore=" ", pagina_fine=None)`: porzione di testo su una pagina;
  `pagina_fine` è valorizzata quando una parola sillabata attraversa il cambio pagina.
- `Blocco(tipo, frammenti, continua=False)`: `continua` indica una frase dello stesso paragrafo
  (prodotta da `dividi_per_frasi`); proprietà `pagine: set[int]`.
- `Sezione(titolo, percorso, livello, blocchi, blocco_titolo=None, solo_titolo=False, titoli_padre=())`.
- `ParteChunk(blocchi, sezione, parte, layout)`: contenuto di un chunk prima dei metadati.

#### `contatore.py`

- `ContatoreToken(Protocol)`: `conta(testo: str) -> int`. Sostituibile con il tokenizer del modello (B14).
- `ContatoreStimato(fattore: float)`: `conta` = `math.ceil(len(testo.split()) * fattore)`; con
  `fattore_token = 1.3`, 100 parole = 130 token stimati.

#### `geometria.py`

- `spazio_verticale(prima, seconda) -> float | None`: `seconda.top - (prima.top + prima.height)`;
  `None` se le righe sono su pagine diverse o senza coordinate.
- `stessa_altezza(prima, riga, tolleranza) -> bool`: stessa pagina e `|top1 - top2| ≤ tolleranza`.

#### `pulizia.py`

- `rimuovi_intestazioni(pagine: Sequence[PaginaNormalizzata], cfg) -> list[RigaNormalizzata]`:
  restituisce le righe del documento in ordine, senza intestazioni, piè di pagina, "Pagina N di M"
  e numeri di pagina isolati.
- Espressioni: `RE_PAGINA_DI` (`^pag(ina|.)? N (di|/) M$`, senza distinzione di maiuscole),
  `RE_NUMERO_ISOLATO` (`^\d{1,4}$`), `RE_NUMERAZIONE` (righe che iniziano con un numero o "Art.").
- Private: `_chiavi_ripetute`, `_ripetizione_valida`, `_cifra_segue_pagina`, `_senza_ripetute`,
  `_indici_protetti`/`_protetta`/`_precede_valore`, `_scarto_numerazione`,
  `_puo_essere_numero_pagina`, `_e_numero_finale`, `_e_valore_della_riga_sopra`, `_fascia`,
  `_chiave` (minuscole, spazi compatti, ogni sequenza di cifre → `#`).

#### `indice_doc.py`

- `rimuovi_blocchi_indice(righe, cfg, numero_pagine) -> list[RigaNormalizzata]`.
- `RE_VOCE_INDICE`: puntini (`...`, `…`, `. . .`) seguiti da un numero di 1-4 cifre a fine riga,
  cercato solo negli ultimi `coda_voce_indice` (40) caratteri per restare lineare.
- `RE_TITOLO_INDICE`: `^(indice|sommario)( parola)?$`.
- Private: `_gruppi_di_voci`, `_inizio_con_numeri`, `_pagine_plausibili`, `_numero_voce`.

#### `righe.py`

- `classifica_righe(righe, cfg) -> list[RigaClassificata]`: scansione con un contesto
  (`_Contesto`: righe, tabelle, norma, ultimo titolo numerato, ultimo numero di elenco, presenza di
  titoli numerati, tipo dell'ultima riga). Ogni passo può consumare più righe (titoli e etichette su
  più righe).
- `trova_tabelle(righe, cfg) -> dict[int, int]`: indice di riga → numero di tabella (A8).
- `e_maiuscola(testo, min_lettere) -> bool`: tutte le lettere maiuscole e almeno `min_lettere`.
- `sembra_titolo(testo, cfg) -> bool`: 1-`max_lunghezza_titolo` caratteri, almeno una lettera, non
  inizia con `:`, non finisce con `. ; , : ? !`, non finisce con una parola sillabata in minuscolo.
- Espressioni pubbliche: `RE_CASELLA` (`^\[( |x|X)\]`), `RE_NUMERO_SOLO` (`12.` o `4.2`/`4.2.` su
  riga propria), `RE_NUMERO_TITOLO` (`12. Testo`), `RE_SOTTOSEZIONE` (`4.2 Testo`),
  `RE_ARTICOLO` (`Art. 4 - Titolo`, `Articolo 4`), `RE_ELENCO` (`- `, `– `, `• `, `* `, `▪ `,
  `a) `, `(a) `, `1) `).
- Gestori privati in ordine: `_numero_solo`, `_numero_titolo`, `_sottosezione`, `_articolo`; poi
  `_e_titolo_maiuscolo` e `_testo`. Altre private: `_coppia`, `_coppie_affiancate`,
  `_fine_etichetta`, `_continua_etichetta`, `_parte_di_etichetta`, `_titolo_da_numero_solo`,
  `_unibile_al_numero`, `_e_numerazione`, `_numero_e_corpo`, `_articolo_con_resto`,
  `_e_citazione`, `_riga_aperta`, `_resta_titolo`, `_e_titolo_breve` (A18), `_continua`,
  `_ha_stacco`, `_estendi_titolo`, `_titolo_esteso`, `_continua_titolo`,
  `_apre_paragrafo_maiuscolo`, `_numero_coerente`, `_in_elenco`, `_dopo_introduzione`,
  `_e_voce_di_lista`, `_precede_etichetta`, `_maiuscole_vicine`, `_e_sillabato`, e le funzioni
  delle tabelle (`_righe_visive`, `_fine_tabella`, `_ha_celle`, `_allineata`, `_aggiungi_colonne`,
  `_in_colonna`, `_cella_singola_interna`).

#### `paragrafi.py`

- `calcola_norma(righe) -> float`: `statistics.median_low` degli spazi verticali positivi tra righe
  consecutive della stessa pagina; 0 se non misurabile. La mediana inferiore evita che un solo
  stacco alzi la norma quando le righe sono poche.
- `nuovo_paragrafo(precedente, riga, norma, cfg) -> bool`: vero se lo spazio verticale supera
  `max(norma × fattore_spazio_verticale, spazio_verticale_min)`, oppure se la precedente chiude una
  frase e la riga inizia con maiuscola o cifra.
- `chiude_frase(testo, cfg) -> bool`: finisce con `. ; : ?` e l'ultima parola (senza `(`/`[`
  iniziali, in minuscolo) non è un'abbreviazione di `cfg.abbreviazioni` (B8).
- `costruisci_blocchi(righe: Sequence[RigaClassificata], norma, cfg) -> list[Blocco]`: due passate,
  `_costruisci_unita` e `_raggruppa`.
- Costanti: `FINE_FRASE = (".", ";", ":", "?")`, `SEPARATORE_CELLE = " | "`.
- Private: `_Unita`, `_apre_domanda`, `_unita_voce`, `_aggiungi_testo`, `_puo_continuare`,
  `_e_rientrata`, `_nuova_unita`, `_accoda`, `_ricomponi_tra_pagine`, `_e_sillabata`,
  `_riga_valore`, `_unita_coppia`, `_fine_gruppo_tabella`, `_unita_tabella`, `_si_aggancia`,
  `_e_domanda_breve` (A19), `_con_a_capo`.

#### `titoli.py`

- `costruisci_sezioni(righe, norma, cfg) -> list[Sezione]`: divide le righe per titolo con una pila
  di titoli aperti, costruisce i blocchi di ogni sezione, sposta i titoli senza testo sulla sezione
  figlia (`titoli_padre`) o li tiene come sezione `solo_titolo`.
- Private: `_SezioneGrezza`, `_dividi_per_titolo`, `_sezione_da_grezza`, `_tieni_con_contenuto`,
  `_ha_figli`.

#### `layout.py`

- `layout_di(blocchi, cfg) -> Layout`: `MODULO` se la quota di blocchi `COPPIA` è ≥
  `min_quota_etichette` (0,5), altrimenti `CLAUSOLE`; lista vuota → `CLAUSOLE`.

#### `dimensioni.py`

- `SEPARATORE_PERCORSO = " › "`, `RE_MARCATORE = r"\[pag\. \d+\] "`.
- `renderizza(blocchi) -> str`: compone il testo; blocchi separati da `\n` (o da spazio se
  `continua`), frammenti separati dal loro `separatore`; inserisce `"[pag. N] "` quando cambia pagina.
- `testo_indicizzato(percorso, testo, cfg) -> str`: `f"{percorso}\n{corpo}"`, con i marcatori tolti
  se `marcatori_in_indice` è falso (A5).
- `percorso_di(radice, sezione) -> str`: radice e titoli della sezione uniti da `" › "`, saltando i vuoti.
- `blocchi_di(sezioni) -> list[Blocco]`: blocchi di più sezioni; dalla seconda in poi i titoli
  (padre e propri) entrano nel testo.
- `unisci_corte(sezioni, radice, contatore, cfg) -> list[list[Sezione]]` (B12).
- `componi_parti(sezioni, radice, contatore, cfg) -> tuple[list[ParteChunk], list[CodiceAvviso]]` (B11).
- `dividi_blocchi(blocchi, percorso, contatore, cfg) -> tuple[list[list[Blocco]], list[CodiceAvviso]]`.
- `dividi_per_frasi(blocco, cfg) -> list[Blocco]` (A3).
- Private: `_parole_con_pagina`, `_espandi_blocchi_lunghi`, `_fine_di_frase`,
  `_frammenti_da_parole`, `_sotto_minimo`, `_entra`, `_conta` (conta i token del **testo
  indicizzato**, percorso compreso).

#### `pipeline.py`

`crea_chunk(documento: DocumentoNormalizzato, case_id: str, cfg: ConfigChunking = CONFIG_CHUNKING, contatore: ContatoreToken | None = None) -> tuple[list[Chunk], list[Avviso]]`
: Passi: contatore predefinito `ContatoreStimato(cfg.fattore_token)`; `numero_pagine` = massimo
  `pageNumber`; `rimuovi_intestazioni`; `rimuovi_blocchi_indice`; `classifica_righe`;
  `costruisci_sezioni` con la norma calcolata sulle righe pulite; radice = `documentType` se non
  vuoto, altrimenti `documentName` (B26); `componi_parti`; se non ci sono parti, avviso
  `documento_senza_chunk`; un `Chunk` per parte con `_crea_chunk_singolo`.

- `MESSAGGI`: testo fisso per i tre codici di avviso del chunking.
- `_crea_chunk_singolo(...)`: `chunk_id`, `pageIds`, `pagine = (prima, ultima)`,
  `sezione = parte.sezione.titolo`, `percorso`, `testo`, `testo_indicizzato`, `layout`.
- `_pagine_della_parte(parte)`: pagine dei blocchi; la prima parte (o l'unica) comprende anche la
  pagina del titolo della sezione.
- `_avvisi(document_id, codici)`: un `Avviso` per codice, con `documentID`.

### 2.5 `core/tokenizzazione.py`

Tokenizzazione per BM25 (Fase 3, ampliata con A27-A31). Algoritmo in [sezione 5.2](#52-tokenizzazione).

**Costanti**: `DATA`, `IMPORTO`, `CF`, `PIVA`, `IBAN`, `PERCENTUALE`, `TELEFONO`, `EMAIL`
(`"__data__"` ... `"__email__"`), `TOKEN_DI_TIPO` (tupla degli otto), `APOSTROFI` (’ ‘ ´ \` ʼ),
`POSIZIONI_NUMERICHE_IBAN_IT = (2, 3, 5..14)`.

**Espressioni regolari fisse**: `RE_PAROLA` (`[^\W_]+`: sequenze di lettere e cifre),
`RE_TOKEN_DI_TIPO` (`__[a-z]+__`, senza distinzione di maiuscole), `RE_DATA_COMPATTA`,
`RE_DATA_ANNO_LUNGO`, `RE_DATA_TESTUALE`, `RE_PERCENTUALE`, `RE_CF`, `RE_EMAIL`, `RE_PIVA`.
Le espressioni che dipendono dalla configurazione (importi, inizio e struttura IBAN) sono compilate
da `_schemi(cfg)` con `lru_cache(maxsize=8)`.

**Funzioni pubbliche**

| Firma | Restituisce |
| --- | --- |
| `tokenizza(testo, cfg=CONFIG_TOKENIZZAZIONE) -> list[str]` | parole normalizzate e, **in coda**, i token di tipo trovati (testo dei chunk) |
| `tokenizza_query(testo, cfg=...) -> list[str]` | come sopra, ma i token di tipo scritti nella query (`__data__`) restano intatti: parole del testo senza token espliciti + token espliciti + token di tipo riconosciuti nel testo |
| `testo_query_denso(testo, cfg=...) -> str` | testo della query per l'embedding: senza token di tipo; se non resta nessuna parola non-stopword e c'erano token espliciti, la loro traduzione (`__data__` → `"data"`) (A5) |
| `token_di_tipo(testo, cfg=...) -> list[str]` | token di tipo in ordine di posizione; tra corrispondenze sovrapposte vince la prima in ordine di priorità |
| `carica_stopword(percorso: Path) -> frozenset[str]` | stopword del file (cache per percorso) |

**Private**: `_token_parole`, `_ha_parole_utili`, `_candidati` (ordine di priorità), `_coperto`
(copre date e importi con spazi prima di cercare i telefoni), `_iban`, `_leggi_iban`,
`_separatori_prima_del_codice`, `_iban_valido`, `_corretto_ocr` (A20), `_controllo_iban`
(modulo 97), `_schemi`, `_token_espliciti`, `_senza_token_di_tipo`, `_apostrofi_dritti`,
`_stopword` (cache), `_stemmer` (cache, `lru_cache(maxsize=4)`). Classi interne `_Stemmer`
(Protocol), `_Occorrenza(inizio, fine, token)`, `_Schemi`.

### 2.6 `core/telefono.py`

Riconoscimento dei telefoni italiani per `__telefono__` secondo A31 (versione semplificata, che
sostituisce A30 e parte di A27-A28). Algoritmo in [sezione 5.3](#53-telefoni-regole-a27-a31).

- `Tratto(inizio, fine, con_indizio)`: posizione di un telefono; `con_indizio` è vero solo per il
  primo numero dopo il prefisso o l'etichetta (A28: solo quello vince sulla P.IVA).
- `trova_telefoni(testo: str, cfg: ConfigTokenizzazione) -> list[Tratto]`: telefoni in ordine.
- Private: `_Gruppo(inizio, fine, cifre, con_piu)`, `_blocchi` (divide la sequenza a ogni prefisso
  internazionale), `_apre_prefisso`, `_telefoni_del_blocco`, `_copertura_completa` (divisione in
  numeri validi che copre tutti i gruppi, programmazione dinamica memorizzata), `_tratto_iniziale`,
  `_cifre`, `_cifre_valide`, `_prefisso_estero`, `_togli_prefisso`, `_etichetta_prima`,
  `_e_etichetta`, `_gruppi`, `_schema_sequenza` (cache), `_schema_divisori` (cache), `_etichette` (cache).

### 2.7 `core/bm25.py`

`IndiceBM25(token_per_chunk: Sequence[Sequence[str]], cfg: ConfigBM25 = CONFIG_BM25)`
: Un indice BM25Plus per **documento** (le posizioni sono quelle della lista passata). Conserva per
  ogni chunk l'insieme dei token (`frozenset`). Se il corpus è vuoto o nessun chunk ha token,
  `BM25Plus` non viene creato (la libreria non accetta corpus vuoti).

`top_k(token_query: Sequence[str], k: int) -> list[tuple[int, float]]`
: 1. candidati = chunk che hanno **almeno un token** della query (filtro prima del top-k, A2);
  2. se non c'è indice, nessun candidato o `k ≤ 0` → `[]`;
  3. punteggi con `BM25Plus.get_batch_scores(query, candidati)`;
  4. ordinamento per punteggio decrescente, a parità per posizione crescente (B19);
  5. primi `k`. Restituisce coppie `(posizione locale, punteggio)`.

### 2.8 `core/embedding.py`

- `Matrice = NDArray[np.float32]`; `RE_COMMIT = [0-9a-f]{40}`.
- `ErroreEmbedding(ValueError)`: vettori non utilizzabili, revisione non valida, tipo di dati non
  valido, dimensione non disponibile.
- `Embedder(Protocol)`: proprietà `nome_modello: str` e `dimensione: int`; metodi
  `codifica_passaggi(testi) -> Matrice` e `codifica_query(testi) -> Matrice`, una riga per testo,
  righe normalizzate.

`normalizza(vettori: Any, dimensione: int, righe: int) -> Matrice`
: 1. conversione in `float64` (nessun overflow nel calcolo della norma);
  2. forma diversa da `(righe, dimensione)` → `ErroreEmbedding("forma ..., attesa ...")`;
  3. valori non finiti → `ErroreEmbedding("vettori con valori non finiti")`;
  4. divisione di ogni riga per il suo massimo assoluto (evita overflow e underflow);
  5. divisione per la norma euclidea; le righe nulle restano nulle (coseno 0 con tutto);
  6. conversione in `float32`.
  È applicata due volte per prudenza: dall'adattatore e da `costruisci_indice`/`trova_candidati`,
  così anche un `Embedder` sostitutivo che non normalizza produce vettori unitari.

`EmbedderSentenceTransformers(cfg: ConfigEmbedding)`
: - importa `SentenceTransformer` nel costruttore;
  - se `cfg.revisione` non è `None` e non è un hash di commit di 40 caratteri esadecimali →
    `ErroreEmbedding` (un branch come `"main"` non fissa i pesi, A23);
  - `SentenceTransformer(cfg.modello, device=cfg.dispositivo, revision=cfg.revisione, model_kwargs=_opzioni_modello(cfg))`;
  - dimensione letta con `_dimensione_del_modello` (prova `get_embedding_dimension`, poi il nome
    deprecato `get_sentence_embedding_dimension`);
  - `nome_modello` = `nome_con_revisione(cfg)`;
  - `_codifica(testi, prompt)`: lista vuota → matrice `(0, dimensione)` senza chiamare il modello;
    altrimenti `encode(list(testi), prompt=prompt, batch_size=cfg.batch_size, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)` e `normalizza`.

`_opzioni_modello(cfg) -> dict`
: `tipo_dati is None` → `{}` (formato salvato nel modello); altrimenti importa `torch`, risolve
  `getattr(torch, cfg.tipo_dati)` e richiede un `torch.dtype` decimale (`is_floating_point`),
  altrimenti `ErroreEmbedding("tipo di dati non valido: ...")`; restituisce `{"dtype": tipo}`.

`nome_con_revisione(cfg) -> str`
: `"modello@revisione"` se la revisione è impostata, altrimenti il solo nome. Il tipo di dati
  **non** entra nell'identità (A25): un indice float32 resta compatibile con un embedder bfloat16.

### 2.9 `core/indice.py`

- `IndiceNonDisponibile(LookupError)`: pratica non indicizzata, scaduta o illeggibile.
- `ModelloIncompatibile(ValueError)`: indice costruito con un altro modello o dimensione.
- `IndicePratica` (dataclass frozen): `caseID`, `modello`, `dimensione`, `chunk: tuple[Chunk]`,
  `embeddings: Matrice` (`compare=False`), `token_per_chunk: tuple[tuple[str]]`, `creato_il`,
  `ultima_ricerca` (valorizzati dall'archivio al caricamento). Le posizioni coincidono tra
  `chunk`, `embeddings` e `token_per_chunk`.
- `RisultatoIndicizzazione(indice, avvisi)`.
- `Archivio(Protocol)`: sola `salva`, la parte dell'archivio usata dall'indicizzazione.

`costruisci_indice(pratica: PraticaNormalizzata, embedder: Embedder, cfg: ConfigIndice = CONFIG_INDICE, contatore: ContatoreToken | None = None) -> RisultatoIndicizzazione`
: 1. `crea_chunk` per ogni documento, nell'ordine della pratica;
  2. `tokenizza(testo_indicizzato)` per ogni chunk;
  3. **una sola** chiamata `embedder.codifica_passaggi` su tutti i testi indicizzati (percorso
     compreso), poi `normalizza`;
  4. `IndicePratica` con `modello = embedder.nome_modello`.
  Una pratica senza chunk produce un indice vuoto (matrice `(0, d)`).

`indicizza_pratica(dati: object, embedder: Embedder, archivio: Archivio, cfg: ConfigIndice = CONFIG_INDICE, contatore: ContatoreToken | None = None) -> RispostaIndice`
: Operazione completa di POST /index: `analizza_pratica` (se `dati` non è già `PraticaInput`;
  solleva `ErroreInputPratica`), `valida_pratica`, `costruisci_indice`, `archivio.salva` (sostituisce
  l'indice precedente, A10), risposta con conteggi, nome del modello e avvisi di input + chunking. Se `salva` restituisce `False` (versione superata da un salvataggio iniziato dopo), l'avviso `indice_sostituito` si aggiunge in coda; i conteggi descrivono l'indice scartato, non quello attivo.

`verifica_compatibilita(indice, embedder) -> None`
: Solleva `ModelloIncompatibile("indice costruito con un altro modello di embedding: reindicizzare la pratica")`
  se `modello` o `dimensione` non coincidono.

`posizioni_per_documento(indice) -> dict[str, list[int]]`, `bm25_per_documento(indice, cfg) -> dict[str, IndiceBM25]`
(BM25 ricostruito dai token salvati, nessun pickle), `vettori_di(indice, posizioni) -> Matrice`.

### 2.10 `core/storage.py`

Persistenza degli indici. Formato e concorrenza in [sezione 5.6](#56-formato-di-salvataggio-su-disco).

- Costanti dei nomi dei file: `MANIFEST`, `ACCESSO`, `VERSIONI`, `META`, `CHUNKS`, `TOKENS`,
  `EMBEDDINGS`; `ERRORI_DI_LETTURA = (OSError, ValueError, KeyError, TypeError, ValidationError)`.
- `Orologio = Callable[[], datetime]`; `adesso_utc()` restituisce l'ora UTC con fuso.
- `_Meta(BaseModel)`: `caseID: StrictStr`, `modello: StrictStr`, `dimensione: StrictInt`,
  `versione_formato: StrictInt`, `creato_il: AwareDatetime` (con fuso orario obbligatorio).
- `ArchivioIndici(Protocol)`: `salva`, `carica`, `esiste`, `elimina`, `registra_ricerca`,
  `elimina_scaduti` (ttl, grazia e orologio arrivano dal costruttore).

`ArchivioLocale(cfg: ConfigArchivio, orologio: Orologio = adesso_utc)`

| Metodo | Comportamento | Errori |
| --- | --- | --- |
| `salva(indice) -> bool` | scrive una versione nuova, la attiva con il manifest se è la più recente, toglie le versioni più vecchie dell'attiva; restituisce `False` se la versione non è diventata attiva | eccezioni di I/O propagate |
| `carica(case_id) -> IndicePratica` | legge una sola versione; se sparisce durante la lettura riprova (fino a `tentativi_lettura` = 3) | `IndiceNonDisponibile` |
| `esiste(case_id) -> bool` | vero se esiste e non è scaduto (uno scaduto viene cancellato) | nessuno |
| `elimina(case_id)` | `shutil.rmtree(..., ignore_errors=True)` | nessuno |
| `registra_ricerca(case_id)` | scrive `accesso.json` = `{versione, ultima_ricerca}` sulla versione attiva valida | `IndiceNonDisponibile` |
| `elimina_scaduti() -> int` | pulisce ogni cartella della radice; restituisce quante ne ha cancellate | nessuno |

Private principali: `_cartella` (SHA-256 del caseID, B25), `_meta`, `_attiva`, `_versione_valida`,
`_leggi_indice`, `_scaduto`, `_pulisci`, `_scrivi_atomico`; funzioni di modulo `_scrivi_versione`,
`_togli_versioni_precedenti`, `_versione_completa_piu_recente`, `_elimina_se_ancora_attiva`,
`_leggi_manifest`, `_leggi_manifest_o_none` (accetta solo nomi alfanumerici: nessun percorso
arbitrario dal manifest), `_leggi_meta`, `_ultima_ricerca` (ignora date senza fuso), `_piu_vecchia_di`
(usa l'ora reale dei file, non l'orologio iniettato), `_verifica_coerenza`, `_token_da_riga`,
`_chunk_in_dizionario`, `_chunk_da_dizionario`, `_scrivi_json`, `_scrivi_righe`, `_leggi_righe`.

Messaggi di `IndiceNonDisponibile` (senza dati della pratica): `"indice non trovato"`,
`"indice danneggiato"`, `"indice non compatibile: reindicizzare la pratica"` (caseID o
versione di formato diversi), `"indice scaduto: reindicizzare la pratica"`,
`"indice non disponibile: riprovare"`, `"indice non disponibile"`.

### 2.11 `core/famiglie.py`

- `ErroreFamiglie(ValueError)`: file delle famiglie mancante o non valido (messaggio con il solo
  nome del file).
- `_FamigliaFile(BaseModel, extra="forbid")`: `nome` (≥1 carattere), `query` (≥1, ognuna non
  vuota), `tipi_attesi` (default vuoto).
- `_FileFamiglie(BaseModel, extra="ignore")`: `famiglie` (≥1), nomi unici (validatore `_nomi_unici`).
  `extra="ignore"` permette la chiave `_nota` del file.
- `Famiglia(nome, query: tuple, tipi_attesi: tuple)`.
- `CatalogoFamiglie(famiglie, hash_query)`: con un dizionario interno per nome; metodo
  `famiglia(nome) -> Famiglia | None`.

| Funzione | Descrizione |
| --- | --- |
| `crea_catalogo(famiglie, cfg=CONFIG_RICERCA.tipi_documento) -> CatalogoFamiglie` | pulisce i nomi di tipo con `pulisci_tipo` e calcola l'hash delle query ufficiali |
| `carica_famiglie(percorso=PERCORSO_FAMIGLIE, cfg=...) -> CatalogoFamiglie` | `model_validate_json` del file; `OSError`/`ValidationError` → `ErroreFamiglie` |
| `hash_gruppi(gruppi: Sequence[tuple[str, Sequence[str]]]) -> str` | SHA-256 del JSON canonico (B20) |
| `verifica_query_ufficiali(gruppi, catalogo) -> tuple[bool, list[Avviso]]` | confronto con l'hash ufficiale e avvisi esplicativi |
| `pulisci_tipo(testo, cfg=...) -> str` | nome di tipo confrontabile (A32) |
| `e_tipo_atteso(document_type, tipi_attesi, cfg=...) -> bool` | contenimento per parole intere (A32); tipo vuoto → falso (B22) |

### 2.12 `core/ricerca.py`

- `ErroreRichiestaRicerca(ValueError)`: messaggio `"richiesta non valida: N errori"`, attributo
  `dettagli: tuple[DettaglioErrore, ...]`.
- `Candidato` (dataclass frozen): `gruppo`, `indice_query` (posizione della query nel gruppo),
  `documentID`, `posizione` (nell'indice della **pratica**), `chunk_id`, `coseno`,
  `canali: tuple[Canale]`, `tipo_atteso: bool`, `tau_applicata: float`, `passa: bool`.
  La valutazione lo usa direttamente per vedere anche i chunk scartati da tau.
- `DocumentoPreparato` (dataclass frozen): `posizioni` (nell'indice della pratica), `vettori`,
  `bm25: IndiceBM25`, `document_type`.

`analizza_richiesta(dati: object, cfg: ConfigIndice = CONFIG_INDICE) -> RichiestaRicerca`
: Valida con pydantic (dettagli senza valori, `raise ... from None`), poi rifiuta con codice
  `query_vuota` (campo `gruppi.G.query.Q`) le query che non hanno né token BM25 né almeno una lettera
  o cifra (per esempio `"..."`). Una query fatta solo di token di tipo (`"__data__"`) è accettata.

`cerca(richiesta, archivio, embedder, catalogo, config=CONFIG, cfg_indice=CONFIG_INDICE, cfg_ricerca=CONFIG_RICERCA) -> RispostaRicerca`
: 1. `cfg_modalita = config[richiesta.modalita]` (nessun if/else per modalità);
  2. `archivio.carica(index_id)` (`IndiceNonDisponibile` se manca o è scaduto, B24);
  3. `verifica_compatibilita` (`ModelloIncompatibile`): una ricerca rifiutata non sposta la scadenza;
  4. `archivio.registra_ricerca(index_id)` subito dopo, prima del lavoro lungo: una ricerca
     iniziata prima della scadenza non fallisce dopo;
  5. `trova_candidati`;
  6. se `cfg_modalita.verifica_query_ufficiali`: `verifica_query_ufficiali`; altrimenti
     `(False, [])` (A14);
  7. `componi_risultato`.

`trova_candidati(indice, gruppi, embedder, catalogo, cfg: ConfigModalita, cfg_indice=..., cfg_ricerca=..., documenti=None) -> list[Candidato]`
: Codifica **in una sola chiamata** tutte le query di tutti i gruppi (testo da
  `testo_query_denso`), poi per ogni gruppo → per ogni query → per ogni documento chiama
  `_candidati_documento`. `documenti` permette alla valutazione di riusare BM25 e vettori preparati.
  Il tipo atteso si calcola solo se il gruppo è una famiglia nota con tipi attesi (A9).

`_candidati_documento(...)`, `_top_k_densi(coseni, k)` (ordinamento stabile con `np.lexsort`, a
parità vince la posizione più bassa), `prepara_documenti(indice, cfg) -> dict[str, DocumentoPreparato]`
(un elemento per documento **che ha chunk**, nell'ordine dell'indice).

`componi_risultato(indice, candidati, cfg=CONFIG_RICERCA) -> list[ChunkTrovato]`
: Tiene solo i candidati con `passa`; per posizione accumula i gruppi (in ordine di prima
  comparsa, cioè quello della richiesta), l'unione dei canali (in output nell'ordine dell'enum:
  `denso` prima di `bm25`) e il coseno massimo (B17, B18); ordina per `(documentName, documentID,
  posizione)` (B19); arrotonda il coseno a `decimali_coseno` (4).

---

## 3. Configurazione

Tutte le classi sono `@dataclass(frozen=True)` in `core/config.py`. I valori sotto sono i
predefiniti. "Provvisorio" = da tarare sul gold set reale in Fase 7.

### 3.1 `ConfigInput` (usata da `core/input.py` e `core/schemi.py`)

| Parametro | Valore | Significato |
| --- | --- | --- |
| `coordinata_min` | 0.0 | minimo ammesso per `top`, `left`, `width`, `height` |
| `coordinata_max` | 1.0 | massimo ammesso (coordinate normalizzate alla pagina) |
| `tolleranza_riquadro` | 0.01 | margine per `top+height` e `left+width` appena oltre il bordo |
| `numero_pagina_max` | 100_000 | massimo `pageNumber` (vincolo dello schema `PaginaInput`) e soglia oltre cui i messaggi scrivono "oltre 100000" |

Nota: il vincolo di `PaginaInput.pageNumber` legge `CONFIG_INPUT.numero_pagina_max` al momento
dell'import, quindi una `ConfigInput` diversa passata a `valida_pratica` non cambia lo schema.

### 3.2 `ConfigChunking` (usata da `core/chunking/*`)

| Parametro | Valore | Significato | Dove |
| --- | --- | --- | --- |
| `max_token` | 500 | massimo di token stimati di un chunk (testo indicizzato, percorso compreso) | `dimensioni.py` |
| `min_token` | 80 | sotto questa soglia una sezione si unisce alla successiva/precedente | `dimensioni.py` |
| `fattore_token` | 1.3 | token stimati per parola (`ContatoreStimato`) | `pipeline.py` |
| `fascia_alta` | 0.10 | `top ≤` valore: riga in fascia alta (intestazioni) | `pulizia.py` |
| `fascia_bassa` | 0.90 | `top ≥` valore: riga in fascia bassa (piè di pagina, numeri di pagina) | `pulizia.py` |
| `min_ripetizioni_intestazione` | 2 | pagine minime in cui un testo si ripete; anche occorrenze minime dello scarto dei numeri di pagina | `pulizia.py` |
| `quota_ripetizione_intestazione` | 0.5 | quota delle pagine in cui la riga deve ripetersi (soglia = max(2, ⌈0,5·pagine⌉)) | `pulizia.py` |
| `min_ripetizioni_cifre_variabili` | 3 | occorrenze minime per accettare una ripetizione con un numero che segue la pagina | `pulizia.py` |
| `max_cifre_confrontabili` | 9 | numeri più lunghi non vengono confrontati con la pagina | `pulizia.py` |
| `fattore_spazio_verticale` | 1.8 | stacco = spazio > norma × 1,8 | `paragrafi.py`, `pulizia.py` |
| `spazio_verticale_min` | 0.005 | soglia minima dello stacco (se la norma è 0 o piccolissima) | `paragrafi.py`, `pulizia.py` |
| `abbreviazioni` | `art.`, `artt.`, `sig.`, `sig.ra`, `sigg.`, `dott.`, `dott.ssa`, `avv.`, `ing.`, `prof.`, `n.`, `nr.`, `pag.`, `pagg.`, `c.c.`, `s.p.a.`, `s.r.l.`, `s.n.c.`, `s.a.s.`, `ecc.`, `es.`, `cfr.`, `co.`, `lett.`, `d.lgs.`, `d.l.`, `l.` | non chiudono la frase (B8) | `paragrafi.py` |
| `parole_sospese` | 48 articoli, preposizioni e congiunzioni (`a`, `ad`, `al`, ..., `una`, `uno`) | a fine riga lasciano la frase in sospeso (etichette su più righe, continuazione di voci) | `paragrafi.py`, `righe.py` |
| `min_righe_indice` | 3 | voci minime perché un gruppo sia un indice | `indice_doc.py` |
| `max_righe_interruzione_indice` | 1 | righe non-voce ammesse tra due voci dello stesso gruppo | `indice_doc.py` |
| `coda_voce_indice` | 40 | caratteri finali in cui cercare puntini e pagina | `indice_doc.py` |
| `max_lunghezza_titolo` | 100 | caratteri massimi di un titolo | `righe.py` |
| `min_parole_titolo_maiuscolo` | 2 | sotto questo numero di parole un titolo maiuscolo è "parola singola" | `righe.py` |
| `max_righe_titolo` | 3 | righe massime di un titolo maiuscolo esteso | `righe.py` |
| `max_parole_titolo_breve` | 3 | A18: titolo breve anche se sotto il testo prosegue in minuscolo | `righe.py` |
| `parole_inizio_frase` | articoli, pronomi, preposizioni, congiunzioni e verbi di inizio clausola (`il`, `lo`, ..., `qualora`, `se`, `salvo`, `entro`, `deve`, `sarà`...) | una riga che inizia così non è un titolo breve | `righe.py` |
| `min_lettere_maiuscole` | 3 | lettere minime perché un testo conti come "maiuscolo" | `righe.py` |
| `parole_unita` | `euro`, `eur`, `€`, `%`, `lire`, `giorni`, `mesi`, `anni` | "12.50 euro" è una quantità, non la sottosezione 12.50 | `righe.py` |
| `min_lettere_etichetta` | 2 | lettere minime di un'etichetta maiuscola | `pulizia.py`, `righe.py` |
| `max_righe_etichetta` | 3 | righe massime di un'etichetta prima del valore `:` | `pulizia.py`, `righe.py` |
| `max_parole_continuazione_valore` | 4 | una riga maiuscola breve dopo il valore lo continua | `paragrafi.py` |
| `max_parole_domanda_breve` | 6 | A19: testo breve sopra le caselle che ne diventa la domanda | `paragrafi.py` |
| `parole_etichetta_composta` | `codice`, `partita`, `data`, `luogo`, `numero`, `ragione`, `sede` | a fine riga, l'etichetta prosegue sotto ("CODICE" / "FISCALE") | `righe.py` |
| `tolleranza_top_tabella` | 0.005 | differenza di `top` per "stessa altezza" | `paragrafi.py`, `pulizia.py`, `righe.py` |
| `tolleranza_colonna_tabella` | 0.02 | differenza di `left` per "stessa colonna"; anche soglia del rientro | `paragrafi.py`, `righe.py` |
| `min_righe_tabella` | 2 | righe visive minime di una tabella | `righe.py` |
| `max_parole_cella` | 6 | parole massime di una cella | `righe.py` |
| `min_quota_etichette` | 0.5 | quota di coppie etichetta-valore per il layout `modulo` | `layout.py` |
| `marcatori_in_indice` | False | A5: `[pag. N]` fuori dal testo indicizzato | `dimensioni.py` |

### 3.3 `ConfigTokenizzazione` (usata da `core/tokenizzazione.py` e `core/telefono.py`)

| Parametro | Valore | Significato |
| --- | --- | --- |
| `percorso_stopword` | `core/risorse/stopword_it.txt` | file delle stopword |
| `lingua_stemmer` | `"italian"` | lingua dello stemmer Snowball |
| `testo_sostitutivo_tipi` | `__data__`→"data", `__importo__`→"importo", `__cf__`→"codice fiscale", `__piva__`→"partita iva", `__iban__`→"iban", `__percentuale__`→"percentuale", `__telefono__`→"telefono", `__email__`→"email" | testo per l'embedding di una query fatta solo di token di tipo (A5, A27) |
| `cifre_telefono_fisso` | (6, 11) | cifre di un fisso (inizia con 0) |
| `cifre_telefono_mobile` | (9, 10) | cifre di un mobile (inizia con 3) |
| `cifre_iniziali_fisso` | `"0"` | prima cifra di un fisso |
| `cifre_iniziali_mobile` | `"3"` | prima cifra di un mobile |
| `prefisso_telefono` | `"39"` | prefisso italiano (`+39`, `0039`) |
| `prefisso_internazionale` | `"00"` | `0041...` = numero estero, escluso (A29) |
| `separatori_telefono` | spazio, `.`, `-`, `/`, spazio non separabile, spazio sottile, spazio stretto | un solo separatore tra gruppi di cifre |
| `punteggiatura_etichette` | `.:,;()[]°-–` | tolta dai bordi dell'etichetta ("tel.:") |
| `divisori_etichette` | `/-.` | "tel./fax": parti provate una per una |
| `parole_etichetta_telefono` | `tel`, `telef`, `telefono`, `telefonico`, `telefonica`, `cell`, `cellulare`, `mob`, `mobile`, `fax`, `tel/fax`, `telefax`, `phone`, `telephone`, `recapito`, `recapiti` | etichette di telefono |
| `finestra_etichetta_telefono` | 25 | caratteri prima del numero in cui cercare l'etichetta |
| `max_gruppi_telefono` | 6 | gruppi di cifre in una sequenza, prefisso compreso |
| `max_cifre_parentesi_telefono` | 3 | "(0)2", "(02) 1234567" |
| `lunghezze_iban` | IT 27, SM 27, VA 22, DE 22, FR 27, ES 24, AT 20, BE 16, CH 21, GB 22, NL 18, PT 25, LU 20, IE 22, MC 27 | paesi riconosciuti e lunghezza esatta |
| `paesi_iban_struttura` | IT, SM | basta la struttura, anche con codice di controllo errato |
| `correzioni_ocr_iban` | O→0, I→1, l→1 | A20, solo nelle posizioni numeriche dell'IBAN italiano |
| `max_spazi_iban` | 2 | separatori consecutivi ammessi tra i blocchi (A20) |
| `separatori_iban` | spazio, tabulazione, spazio non separabile | |
| `max_gruppi_migliaia` | 4 | gruppi `.000` ammessi in un importo (limite per i tempi) |
| `max_cifre_importo` | 15 | cifre di un importo senza separatori |

### 3.4 `ConfigBM25`

| Parametro | Valore | Significato |
| --- | --- | --- |
| `k1` | 1.5 | saturazione della frequenza del termine (predefinito di rank_bm25) |
| `b` | 0.75 | normalizzazione per lunghezza del chunk |
| `delta` | 1.0 | termine additivo di BM25Plus |

### 3.5 `ConfigEmbedding`

| Parametro | Valore | Significato |
| --- | --- | --- |
| `modello` | `ibm-granite/granite-embedding-311m-multilingual-r2` | modello Hugging Face |
| `revisione` | `44399559930365213510b1ee2eb15ded83374f0e` | commit fissato (A23); `None` = ultima versione |
| `batch_size` | 32 | testi per lotto in `encode` |
| `tipo_dati` | `"float32"` | 2,6 volte più veloce del bfloat16 su CPU nella prova del 24/11/2026; `None` = formato salvato |
| `prompt_query` | None | nessun prefisso: "query: " ha peggiorato i coseni (da 0,92 a 0,48) |
| `prompt_passaggi` | None | nessun prefisso |
| `dispositivo` | None | lo sceglie sentence-transformers |

### 3.6 `ConfigArchivio` (usata da `ArchivioLocale`)

| Parametro | Valore | Significato |
| --- | --- | --- |
| `cartella` | `Path("data/indici")` | radice degli indici (relativa alla cartella di lavoro; nel `.gitignore`); il percorso definitivo è ancora da definire |
| `versione_formato` | 3 | versione del formato su disco; diversa = indice non compatibile |
| `ttl_minuti` | 30 | A11: scadenza dall'ultima ricerca, o dalla creazione |
| `grazia_secondi` | 300 | cartelle senza indice attivo cancellate solo dopo questo tempo |
| `tentativi_lettura` | 3 | riletture se la versione sparisce durante il caricamento |
| `tentativi_sostituzione` | 5 | tentativi di `os.replace` (su Windows un lettore blocca il file) |
| `attesa_tentativo_secondi` | 0.05 | pausa tra i tentativi |

### 3.7 `ConfigIndice`

Raccoglie `input`, `chunking`, `tokenizzazione`, `bm25`, `embedding`, `archivio`. È passata a
`indicizza_pratica`, `costruisci_indice`, `analizza_richiesta`, `trova_candidati`, `cerca`,
`prepara_documenti`. `ArchivioLocale` riceve invece direttamente una `ConfigArchivio`; la sezione
`embedding` è usata da chi crea l'embedder (oggi solo `eval/taratura.py`).

### 3.8 Ricerca: `ConfigModalita`, `CONFIG`, `ConfigTipiDocumento`, `ConfigRicerca`

`ConfigModalita`:

| Campo | Default | Significato |
| --- | --- | --- |
| `k_denso` | (obbligatorio) | chunk densi per query e per documento |
| `k_bm25` | (obbligatorio) | chunk BM25 per query e per documento |
| `tau` | (obbligatorio) | soglia sul coseno |
| `delta_k_tipo_atteso` | 1 | k aggiuntivo (su entrambi i canali) nei documenti del tipo atteso |
| `delta_tau_tipo_atteso` | 0.02 | riduzione di tau nei documenti del tipo atteso |
| `canali` | `Canali.UNIONE` | `unione`, solo `denso` o solo `bm25` (varianti della valutazione) |
| `tau_su_bm25` | True | A1: tau vale anche per i candidati BM25; falso = variante "BM25 esente da tau" |
| `verifica_query_ufficiali` | True | B20 in "form"; falso in "domanda" (A14) |

`CONFIG: dict[Modalita, ConfigModalita]` (tarato il 25/11/2026 sul gold sintetico, A24 e A26):

```python
CONFIG = {
    Modalita.FORM: ConfigModalita(
        k_denso=3, k_bm25=3, tau=0.87, delta_k_tipo_atteso=1, delta_tau_tipo_atteso=0.02
    ),
    Modalita.DOMANDA: ConfigModalita(
        k_denso=2, k_bm25=2, tau=0.80, delta_k_tipo_atteso=1, delta_tau_tipo_atteso=0.02,
        verifica_query_ufficiali=False,
    ),
}
```

I valori della specifica (tau 0,45 e 0,35) erano provvisori: i coseni di Granite sono compressi
(chunk giusti ~0,89, sbagliati ~0,85 in "form"), quindi tau è alta. Per i documenti del tipo
atteso, in "form", valgono k 4+4 e tau 0,85.

In "domanda" `delta_k_tipo_atteso=1` e `delta_tau_tipo_atteso=0.02` sono gli stessi di "form" e
non sono tarati: i casi "domanda" della taratura usano un gruppo di nome neutro, senza preferenza
per tipo. Nessuno dei valori è tarato su documenti reali (Fase 7).

`ConfigTipiDocumento` (A32):

| Campo | Valore | Significato |
| --- | --- | --- |
| `parole_allegato` | `("all", "allegato")` | prima parola del prefisso dell'allegato |
| `max_caratteri_lettera_allegato` | 3 | la parola dopo ("F", "3", "12") è tolta se ha al più 3 caratteri |
| `estensioni` | `("pdf",)` | estensione finale tolta |

`ConfigRicerca`: `percorso_famiglie` (`config/famiglie.json`), `tipi_documento`
(`ConfigTipiDocumento`), `decimali_coseno` (4). Istanza `CONFIG_RICERCA`.

### 3.9 `config/famiglie.json`

Generato dalle schede di `docs/famiglie/` (A7) e da `docs/tipi_documento.md` (A32). Struttura:

```json
{
  "_nota": "testo libero, ignorato",
  "famiglie": [
    { "nome": "contacts",
      "query": ["oversight governance referente responsabile nome cognome ruolo", "..."],
      "tipi_attesi": ["governance"] }
  ]
}
```

| Famiglia | Query ufficiali | Tipi attesi | Campi (da `eval/sintetico/scenari.py::CAMPI`) |
| --- | --- | --- | --- |
| `corporate_parties` | 8 | `contratto di appalto di servizi`, `notifica bce` | istituzione_notificante, entita_firmataria, entita_coperte, fornitore_denominazione, fornitore_sede, fornitore_identificativi, capogruppo_fornitore, autorita_competente_fornitore, relazione_intragruppo, organo_approvativo, subfornitori |
| `regulatory_criticality` | 9 | `inherent risk questionnaire`, `control assessment questionnaire`, `outsourcing determination`, `compliance determination`, `notifica bce` | tipo_notifica_bce, funzione_critica_importante, data_valutazione_criticita, motivi_criticita, servizio_non_core, time_critical, risk_rating, sostituibilita_exit, obblighi_regolamentari |
| `cloud_data_location` | 8 | `nomina a responsabile del trattamento`, `contratto di appalto di servizi` | modello_servizio, modello_deployment, localita_erogazione, localizzazione_dati, categorie_dati, trasferimento_internazionale, accesso_remoto |
| `contacts` | 6 | `governance` | nome_cognome, ruolo, telefono, email, indirizzo |
| `contract_date_notice` | 8 | `contratto di appalto di servizi` | riferimento_contrattuale, engagement_id, descrizione_servizio, funzione_esternalizzata, data_prevista_firma, data_stipula, data_decorrenza, durata, data_scadenza, rinnovo, durata_rinnovo, data_prossimo_rinnovo, proroga, preavviso_disdetta_banca, preavviso_disdetta_fornitore, preavviso_recesso_banca, preavviso_recesso_fornitore, assistenza_uscita |

Totale: 39 query ufficiali. Le query possono contenere token di tipo (`__data__`, `__cf__`,
`__piva__`, `__telefono__`, `__email__`). Validazione al caricamento: almeno una famiglia, nomi
unici, ogni famiglia con almeno una query non vuota, nessun campo sconosciuto dentro una famiglia
(`extra="forbid"`). L'hash attuale delle query ufficiali (calcolato da `hash_gruppi`) è
`9b26f29172e5faa7c3f43d4ad3ece639572f7a3253ea23fa3b18dd728190b22b`; cambia a ogni modifica del file.

I documenti sul rischio (Regulatory) hanno nomi di tipo inventati (`docs/tipi_documento.md`), da
sostituire quando l'utente fornirà quelli veri.

---

## 4. Librerie e dipendenze

Dipendenze approvate in `CLAUDE.md`: numpy, rank_bm25, sentence-transformers, snowballstemmer,
pydantic, pytest, azure-functions. Versioni dichiarate e installate nel `.venv` al 25/11/2026:

| Pacchetto | `requirements*.txt` | Installato | Uso |
| --- | --- | --- | --- |
| pydantic | `>=2.13,<3` | 2.14.4 (pydantic_core 2.50.5) | schemi di input e output, metadati dell'indice, file famiglie |
| numpy | `>=2,<3` | 2.5.5 | vettori, coseni, top-k, salvataggio degli embedding |
| rank-bm25 | `==0.2.2` | 0.2.2 | BM25Plus |
| snowballstemmer | `>=2.2,<4` | 3.1.1 | stemmer italiano |
| sentence-transformers | `>=6,<7` | 6.3.0 (con torch 2.15.0, transformers 5.24.0) | modello di embedding reale; i test non lo usano |
| pytest | `>=8,<10` (dev) | 9.2.0 | test |
| azure-functions | non dichiarato | non installato | Fase 6 |

### 4.1 numpy

Calcolo vettoriale. Scelto perché è la base di sentence-transformers e basta per una pratica
(centinaia di chunk): nessun indice vettoriale approssimato serve, il coseno si calcola esatto.
Uso nel codice:

- `np.asarray(..., dtype=np.float64)`, `np.isfinite`, `np.max(np.abs(m), axis=1, keepdims=True)`,
  `np.divide(a, b, out=np.zeros_like(a), where=b > 0)`, `np.linalg.norm(axis=1, keepdims=True)`,
  `.astype(np.float32)` in `normalizza`;
- `np.zeros((0, d), dtype=np.float32)` per liste vuote;
- prodotto matrice-vettore `documento.vettori @ vettore`: con vettori unitari è il coseno;
- `np.lexsort((np.arange(n), -coseni))`: ordinamento per coseno decrescente e posizione crescente
  (stabile e deterministico) in `_top_k_densi`;
- `np.save(..., allow_pickle=False)` e `np.load(..., allow_pickle=False)` per `embeddings.npy`
  (nessun pickle: file sicuri anche su storage remoto);
- `np.stack` nell'`EmbedderConMemoria` della valutazione.

### 4.2 rank_bm25 (`BM25Plus`)

Implementazione pura Python di BM25 e varianti. Scelta in `CLAUDE.md`: **BM25Plus**, un indice
**per documento**. Uso: `BM25Plus(corpus, k1=1.5, b=0.75, delta=1.0)` e
`get_batch_scores(query_tokens, doc_ids)` (punteggi solo per i chunk candidati).

Formula di BM25Plus per un chunk *D* e una query *Q*:

```text
score(D, Q) = Σ_{q ∈ Q}  IDF(q) · ( delta + tf(q,D)·(k1+1) / ( tf(q,D) + k1·(1 − b + b·|D|/avgdl) ) )
```

Il termine `delta` dà un contributo positivo anche quando `tf = 0`: un chunk **senza** il termine
riceve punteggio se il termine esiste altrove nel documento (piano sez. 1). Per questo il codice
filtra prima del top-k i chunk che non hanno nessun token della query (A2). L'IDF di BM25Plus in
rank_bm25 è sempre positivo, a differenza di BM25Okapi (che il vecchio prototipo usava).
Per la formula esatta dell'IDF si rimanda al codice di rank_bm25 0.2.2 (classe `BM25Plus`).

Perché un indice per documento: le statistiche (IDF, lunghezza media) restano locali al documento,
e il top-k per documento garantisce che ogni documento della pratica proponga i suoi candidati.

### 4.3 sentence-transformers e il modello Granite

Libreria per caricare modelli di embedding Hugging Face e codificare testi. Uso esatto:

```python
SentenceTransformer(
    "ibm-granite/granite-embedding-311m-multilingual-r2",
    device=None,
    revision="44399559930365213510b1ee2eb15ded83374f0e",
    model_kwargs={"dtype": torch.float32},
)
modello.encode(testi, prompt=None, batch_size=32, normalize_embeddings=True,
               convert_to_numpy=True, show_progress_bar=False)
modello.get_embedding_dimension()  # o get_sentence_embedding_dimension() (nome deprecato)
```

Caratteristiche del modello (dalla scheda e dalla prova del 24/11/2026, `docs/stato.md`):
multilingue (italiano compreso), 768 dimensioni, fino a 32.768 token in ingresso (quindi i chunk
da ~500 token stimati non vengono troncati), nessun prefisso richiesto, licenza Apache 2.0, circa
630 MB nella cache di Hugging Face. Prova su pratica sintetica (15 documenti, 120 chunk, 9.240
parole): 37 s su CPU a 4 thread in float32, 142 s in bfloat16; su 5 domande la sezione giusta era
prima in 5 casi.

Revisione fissata (A23): i risultati si confrontano a parità di pesi; indici salvati prima del
24/11/2026 (senza revisione nel nome) risultano incompatibili, ed è voluto. Il tipo di dati non
entra nell'identità (A25). `torch` viene importato solo se `tipo_dati` non è `None`.

Perché Granite R2: vettori da 768 dimensioni, un buon compromesso tra qualità, spazio su disco e
velocità; finestra di ingresso ampia (32.768 token), che contiene i chunk senza troncarli; modello
di dimensioni contenute (~311 milioni di parametri), che gira su CPU; sviluppato da IBM, con
licenza Apache 2.0 che ne consente l'uso aziendale. Alternative possibili per un confronto in
Fase 7: BGE-M3, Multilingual E5 Large, GTE Multilingual Base.

### 4.4 snowballstemmer

Implementazione Python degli stemmer Snowball, senza dipendenze. Uso:
`snowballstemmer.stemmer("italian")` (creato una volta, `lru_cache`) e `stemWords(parole)`.
Esempi reali dell'output: "contratto" → `contratt`, "decorre" → `decorr`, "gennaio" → `gennai`,
"corrispettivo" → `corrispett`, "fornitore" → `fornitor`. Serve a far coincidere in BM25 forme
diverse della stessa parola ("contratto", "contratti" → `contratt`). Lo stemmer tronca i suffissi
ma non fa lemmatizzazione: forme con radici diverse restano token diversi.

### 4.5 pydantic (v2)

Validazione dei dati e serializzazione JSON. Scelto per gli schemi (approvato in `CLAUDE.md`).
Funzioni e classi usate:

- `BaseModel`, `ConfigDict(frozen=True, extra="ignore" | "forbid", hide_input_in_errors=True)`;
- tipi stretti `StrictStr`, `StrictInt`, `StrictFloat`; `AwareDatetime` (data con fuso obbligatorio);
- `Field(ge=..., le=..., min_length=..., repr=False)`, `Annotated[...]`;
- `field_validator(..., mode="before")`, `model_validator(mode="after")`, `AfterValidator`;
- `PydanticCustomError(codice, messaggio)` per codici di errore stabili;
- `model_validate`, `model_validate_json`, `model_copy(update=...)`, `model_dump_json`;
- `ValidationError.errors(include_url=False, include_input=False, include_context=False)` per
  errori senza valori (B29).

### 4.6 pytest

Configurazione in `pyproject.toml`: `pythonpath = ["."]`, `testpaths = ["tests"]`,
`python_functions = ["test_*"]`. Uso di `pytest.mark.parametrize`, `pytest.raises`, fixture
`tmp_path` e `monkeypatch` (per simulare moduli assenti o file bloccati). Nessun plugin aggiuntivo.

### 4.7 azure-functions

Approvato ma non ancora installato né dichiarato: servirà in Fase 6 per `function_app.py`
(modello di programmazione v2) e `api/handlers.py`. `core/` non deve mai importarlo.

### 4.8 Libreria standard rilevante

| Modulo | Uso |
| --- | --- |
| `re` | tutte le regole di chunking, token di tipo, telefoni, pulizia dei tipi |
| `dataclasses` | dataclass frozen, `replace`, `asdict`, `astuple`, `fields` |
| `enum.StrEnum` | `Modalita`, `Canali`, `Canale`, `CodiceAvviso`, `Layout`, `TipoRiga`, `TipoBlocco` (richiede Python 3.11) |
| `typing.Protocol` | `Embedder`, `ContatoreToken`, `ArchivioIndici`, `Archivio`, `_Stemmer` |
| `functools.lru_cache` | espressioni compilate per configurazione, stopword, stemmer |
| `hashlib.sha256` | hash delle query ufficiali (B20), nome della cartella della pratica (B25), embedder finto |
| `json` | file famiglie, manifest, metadati, `chunks.jsonl`, `tokens.jsonl` (`ensure_ascii=False`, `sort_keys=True`) |
| `statistics` | `median_low` (norma degli spazi), `quantiles` (taratura) |
| `unicodedata` | `normalize("NFKD")` e `combining` per togliere gli accenti nei tipi di documento |
| `pathlib`, `os.replace`, `shutil.rmtree`, `uuid`, `time.time_ns` | archivio su disco, sostituzione atomica, nomi delle versioni |
| `datetime`, `timezone` | creazione, ultima ricerca e scadenza in UTC |
| `math` | `ceil` (stima dei token), `isfinite`, `inf` |
| `collections` | `Counter`, `defaultdict` |
| `csv` | gold set |
| `random.Random(seme)`, `textwrap.wrap`, `itertools.product` | generatore sintetico e griglia di taratura |
| `string` | alfabeto dei caratteri IBAN |

---

## 5. Algoritmi passo per passo

### 5.1 Chunking

Ingresso: un `DocumentoNormalizzato`. Uscita: `list[Chunk]` e avvisi. Riferimenti: specifica sez. 5,
decisioni A3-A5, A8, A16-A19, B6-B13, B26.

#### Passo 1: intestazioni e piè di pagina (`pulizia.py`)

1. **Fascia** di ogni riga: alta se `top ≤ 0,10`, bassa se `top ≥ 0,90`; senza coordinate valgono
   la prima riga (alta) e l'ultima (bassa) della pagina.
2. **Righe protette** (mai intestazioni): iniziano con `:` (valore), con una numerazione
   (`12.`, `4.2`, `Art. 5`), con una casella o una voce di elenco, oppure aprono un'etichetta
   (righe maiuscole senza stacco seguite entro 3 righe da una riga che inizia con `:`).
3. **Testi ripetuti** (solo con almeno 2 pagine): per ogni fascia, la chiave è il testo in
   minuscolo con spazi compattati e cifre sostituite da `#`. Una chiave è intestazione se compare in
   almeno `max(2, ⌈0,5 × pagine⌉)` pagine e: il testo è identico ovunque, oppure (con almeno 3
   occorrenze) varia un solo numero e la differenza dal numero di pagina è costante
   ("Allegato 1 - pag. 3" su pagina 3, "... pag. 4" su pagina 4).
4. **"Pagina N di M"** e varianti ("Pag. 3/10") si tolgono sempre, in qualunque posizione.
5. **Numero di pagina isolato** in ultima riga: 1-4 cifre, in fascia bassa (o senza coordinate),
   senza un'altra cella alla stessa altezza. Si toglie se la differenza "numero − pagina" coincide
   con quella più frequente nel documento (almeno 2 volte), oppure se è uguale alla pagina e la riga
   sopra non è un'etichetta vicina senza punteggiatura finale (per non togliere "Numero rate" / "3").

Con una sola pagina restano solo le regole certe (punti 4 e 5 con numero uguale alla pagina, B6).

Esempio inventato, 3 pagine:

```text
pag. 1: "Banca Esempio S.p.A."   (top 0,04)   ← ripetuta in fascia alta: tolta
        "12."                     (top 0,15)
        "DURATA E RECESSO"
        ...
        "Pagina 1 di 3"           (top 0,95)   ← sempre tolta
pag. 2: "Banca Esempio S.p.A."                 ← tolta
        ...
        "2"                       (top 0,96)   ← numero isolato uguale alla pagina: tolto
```

#### Passo 2: blocchi di indice (`indice_doc.py`)

1. Una **voce** è una riga che, negli ultimi 40 caratteri, termina con puntini (`...`, `…`,
   `. . .`) e un numero di 1-4 cifre: `"19. DURATA E RECESSO..........23"`.
2. Le voci vicine si raggruppano (al più 1 riga non-voce tra due voci).
3. Un gruppo di almeno 3 voci si toglie se è preceduto da un titolo "INDICE"/"SOMMARIO" (tolto
   anche quello), oppure se i numeri sono non decrescenti e l'ultimo non supera il numero di pagine
   del documento (A16: senza titolo, i numeri devono essere pagine plausibili). Così una lista di
   importi con puntini ("Canone......1.200") non viene tolta.
4. Si risale oltre i numeri scritti su riga propria prima della prima voce ("19." / "DURATA...23").

Il contenuto dell'indice non entra mai nei chunk (specifica sez. 5.2).

#### Passo 3: classificazione delle righe (`righe.py`)

Per ogni riga, nell'ordine (il primo che si applica vince):

1. **Tabella** (A8): `trova_tabelle` raggruppa le righe consecutive con `top` uguale entro 0,005
   ("righe visive"). Una riga visiva "ha celle" se ha almeno 2 celle di al più 6 parole, nessuna che
   inizia con `:`. La tabella prosegue finché le righe visive hanno celle allineate alle colonne note
   (`left` entro 0,02: tutte, oppure almeno due se la riga aggiunge colonne); una riga con una sola
   cella allineata tra due righe di tabella è ammessa. Servono almeno 2 righe visive. Un testo a due
   colonne con righe lunghe non è tabella (celle oltre 6 parole).
2. **Casella**: inizia con `[X]`, `[x]` o `[ ]` (le caselle ☒/☐ arrivano già normalizzate dall'OCR).
3. **Coppie affiancate**: più etichette maiuscole alla stessa altezza e, sotto, lo stesso numero di
   valori che iniziano con `:`: accoppiate per colonna (da sinistra).
4. **Etichetta**: riga che inizia con una lettera e ha tutte le lettere maiuscole (almeno 2),
   seguita entro 3 righe da una riga che inizia con `:`. Righe intermedie fanno parte
   dell'etichetta solo se maiuscole, senza stacco, non alla stessa altezza e se la riga sopra
   finisce con una parola sospesa o di etichetta composta ("CODICE" / "FISCALE"). Le righe
   maiuscole dei moduli **non** sono titoli (specifica sez. 4).
5. **Numero su riga propria** (`"12."`, `"4.2"`): con la riga successiva diventa un titolo su due
   righe se il numero è coerente (il principale cresce; una sottosezione segue il principale
   corrente o il successivo) e il testo sotto sembra un titolo; altrimenti una voce di elenco
   numerata (se apre o prosegue un elenco, per esempio dopo una frase che finisce con `:`).
6. **"N. Titolo"**: titolo di livello 2 se il testo sembra un titolo, il numero è maggiore
   dell'ultimo e la riga non fa parte di una sequenza numerata senza testo in mezzo; se il testo è
   una frase con iniziale maiuscola, il numero diventa il titolo e la frase resta testo ("clausola
   numerata"); altrimenti voce di elenco.
7. **"4.2 Titolo"** (sottosezione, livello = numero di punti + 2): come sopra; "12.50 euro" non è una
   sottosezione (`parole_unita`); senza un titolo padre, "7.50" è accettata solo con iniziale
   maiuscola e ultima parte di una cifra.
8. **"Articolo 4 – Titolo"** / **"Art. 4"** (B10, livello 2): non se è una citazione che prosegue una
   frase aperta ("ai sensi dell'" / "Art. 5 comma 2"); il titolo sulla riga dopo viene unito con " – ".
9. **Voce di elenco**: `- `, `– `, `• `, `* `, `▪ `, `a) `, `(a) `, `1) `.
10. **Titolo maiuscolo** (livello 1): tutte maiuscole (almeno 3 lettere), sembra un titolo, non
    prosegue una frase aperta e non è seguito da testo in minuscolo; una sola parola non è titolo se
    il documento ha titoli numerati o se precede un'etichetta (campo rimasto vuoto); più righe
    maiuscole consecutive senza stacco sono un paragrafo, non un titolo.
11. **Testo**.

Regole comuni ai titoli:

- `sembra_titolo`: al più 100 caratteri, con lettere, senza `:` iniziale e senza `. ; , : ? !`
  finale.
- `_resta_titolo`: il testo è maiuscolo, oppure è un **titolo breve** (A18: al più 3 parole, iniziale
  maiuscola, prima parola non in `parole_inizio_frase`: "Definizioni" sì, "Il contraente" no),
  oppure la riga dopo non prosegue in minuscolo.
- I titoli maiuscoli si estendono alle righe maiuscole successive della stessa pagina (fino a 3
  righe in tutto), ricomponendo "CONTRAT-" / "TO"; un titolo che resterebbe con una parola spezzata
  in fondo torna testo.

#### Passo 4: paragrafi e blocchi (`paragrafi.py`)

**Norma** = mediana inferiore degli spazi verticali positivi tra righe consecutive della stessa
pagina. **Stacco** = spazio > `max(norma × 1,8; 0,005)`.

Prima passata (unità):

- tabella: un frammento per riga visiva, celle ordinate da sinistra e unite da `" | "`, righe
  separate da `\n`;
- etichetta + valore: una coppia, separata da `\n` (tenute sempre insieme);
- casella o voce: un'unità propria (con la seconda riga, se il numero era su riga propria);
- testo: nuovo paragrafo se c'è stacco, oppure se la riga precedente chiude una frase (`. ; : ?`,
  non un'abbreviazione) e la nuova inizia con maiuscola o cifra; altrimenti la riga continua il
  paragrafo. **Il flusso è continuo tra pagine**: tra pagine diverse lo spazio non è misurabile e
  vale solo la regola della punteggiatura.
- dopo una coppia, una voce o una casella, una riga di testo le continua se inizia in minuscolo, se
  la riga sopra finisce con una parola sospesa, se è rientrata (`left` oltre l'inizio + 0,02) o, per
  le coppie, se ha al più 4 parole.
- parole sillabate (B7): "contrat-" seguito da una riga che inizia in minuscolo diventa
  "contratto"; se il cambio pagina cade in mezzo, la parola resta sulla pagina iniziale
  (`pagina_fine` registra la seconda).

Seconda passata (blocchi indivisibili):

- voci ed elenchi consecutivi dello stesso tipo si uniscono;
- una frase che finisce con `:` o `?` si unisce all'elenco o alle caselle che la seguono
  (frase introduttiva + elenco, domanda + caselle);
- A19: un testo breve (al più 6 parole in tutto, anche su più righe), senza `.` o `;` finale e senza
  stacco, subito sopra le caselle, ne diventa la domanda ("Stato civile" / "[ ] Celibe [X] Nubile").

#### Passo 5: sezioni e percorso (`titoli.py`)

1. Le righe si dividono per titolo. Una pila tiene i titoli aperti: a ogni titolo si tolgono dalla
   pila quelli di livello ≥ al suo. Il **percorso** della sezione è la sequenza dei testi della
   pila (livelli: 1 maiuscolo, 2 "N."/articolo, 3 "N.M", 4 "N.M.K").
2. Le righe prima del primo titolo formano una sezione senza titolo (`sezione` vuota, B26).
3. Un titolo senza testo proprio seguito da una sottosezione più profonda diventa "titolo padre"
   della sezione successiva con contenuto (il suo testo resta nel chunk); un titolo senza testo e
   senza figli diventa una sezione "solo titolo".

#### Passo 6: dimensioni (`dimensioni.py`, B11-B13, A3, A4)

I token si contano sul **testo indicizzato** (percorso + testo, senza marcatori) con il contatore
(stima ⌈parole × 1,3⌉).

1. **Documento breve**: se tutti i blocchi del documento stanno in `max_token` (500), il documento è
   un **chunk unico** (specifica sez. 5.7), con la sezione e il percorso della prima sezione.
2. Altrimenti, **unione delle sezioni corte** (B12): in avanti, una sezione si aggiunge al gruppo
   precedente se questo è sotto `min_token` (80) e l'unione non supera il massimo; poi all'indietro,
   un gruppo ancora sotto il minimo si unisce al precedente se ci sta. Se non ci sta, resta corto.
   Il chunk unito prende `sezione` e `percorso` della prima sezione (B13); i titoli delle sezioni
   successive entrano nel testo.
3. **Divisione** di ogni gruppo (spec. 5.7):
   - un paragrafo oltre il massimo si divide in frasi (fine frase = parola che chiude la frase e
     parola successiva con maiuscola o cifra), con avviso `paragrafo_diviso_per_frasi` (A3);
   - un blocco indivisibile (tabella, elenco, coppia, caselle) o una frase oltre il massimo resta
     intero, con avviso `blocco_oltre_massimo` (A4);
   - i blocchi si accumulano finché il successivo farebbe superare il massimo; allora la parte si
     chiude e la nuova parte inizia con **l'ultimo blocco della precedente** (overlap di un blocco),
     se quel blocco e il nuovo insieme stanno nel massimo;
   - le parti di un gruppo diviso ricevono `parte = "1/3"`, `"2/3"`, `"3/3"`; se il gruppo non è
     diviso, `parte = None`.
4. **Layout** di ogni gruppo: `modulo` se almeno metà dei blocchi sono coppie etichetta-valore,
   altrimenti `clausole`. Un modulo lungo si divide quindi in gruppi di coppie, perché le coppie sono
   blocchi indivisibili (specifica sez. 5.6).

#### Passo 7: testo, marcatori e metadati (`dimensioni.py`, `pipeline.py`)

- `renderizza`: blocchi separati da `\n`; nel punto in cui cambia pagina si inserisce
  `"[pag. N] "` (specifica sez. 5.8).
- `testo_indicizzato = percorso + "\n" + testo senza "[pag. N] "` (A5; specifica sez. 5.9).
- Radice del percorso = `documentType`, oppure `documentName` se il tipo è vuoto (B26); separatore
  `" › "`.
- `chunk_id = "{documentID}#{posizione:04d}"`; `pageIds = "{documentID}_P{n}"` per ogni pagina
  toccata; la prima parte comprende anche la pagina del titolo.

Esempio eseguito sul codice (dati inventati, documento di 2 pagine con intestazione e piè di pagina):

```text
Righe OCR pag. 1:  "Banca Esempio S.p.A. - Uso interno" | "12." | "DURATA E RECESSO" |
                   "12.1 Il presente Contratto decorre dal 01/02/2027 e ha durata di 36 mesi," |
                   "fino al 31/01/2030." | "12.2 Il Contratto si rinnova tacitamente per ulteriori 12 mesi, salvo disdetta" |
                   "con preavviso di 90 giorni." | "Pagina 1 di 2"
Righe OCR pag. 2:  intestazione | "13." | "COMUNICAZIONI" | "Le comunicazioni sono inviate a mezzo PEC." | "Pagina 2 di 2"
documentType:      "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf"
```

Risultato: un solo chunk (il documento sta sotto i 500 token):

```text
chunk_id   DOC01#0000          pagine (1, 2)      pageIds ("DOC01_P1", "DOC01_P2")
sezione    "12.1"              parte None          layout clausole
percorso   "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf › 12. DURATA E RECESSO › 12.1"
testo      "Il presente Contratto decorre dal 01/02/2027 e ha durata di 36 mesi, fino al 31/01/2030.
            12.2
            Il Contratto si rinnova tacitamente per ulteriori 12 mesi, salvo disdetta con preavviso di 90 giorni.
            [pag. 2] 13. COMUNICAZIONI
            Le comunicazioni sono inviate a mezzo PEC."
```

Si vedono: intestazione e piè di pagina tolti; il titolo su due righe "12." + "DURATA E RECESSO"
unito; la clausola numerata "12.1 Il presente..." trattata come titolo "12.1" più frase; le righe
spezzate ricomposte in paragrafi; il titolo della prima sezione nel percorso (non nel testo); i
titoli delle sezioni successive nel testo; il marcatore `[pag. 2]`.

La radice del percorso è `documentType` così com'è, cioè il nome del file con l'estensione (A32,
B26): il percorso restituito all'agente e il testo indicizzato contengono anche la lettera
dell'allegato e ".pdf". È voluto (confermato dall'utente il 25/11/2026).

### 5.2 Tokenizzazione

Ingresso: testo indicizzato di un chunk (o testo di una query). Uscita: lista di token per BM25.
Specifica sez. 6; decisioni A5, A15, A20-A22, A27-A31, B15, B16.

1. **Parole**: apostrofi tipografici uniformati a `'`; `casefold()` (minuscole); estrazione con
   `[^\W_]+` (sequenze di lettere e cifre: "dell'importo" → `dell`, `importo`; "S.p.A." → `s`, `p`,
   `a`); rimozione delle stopword del file (le voci con apostrofo finale sono salvate senza); stemmer
   Snowball italiano.
2. **Stopword**: articoli, preposizioni, congiunzioni, pronomi, forme di essere/avere, avverbi
   frequenti. "non", "né" e "più" **restano** token di proposito: nei contratti cambiano il senso
   ("non più di 30 giorni").
3. **Token di tipo**, aggiunti **in coda** alle parole (non le sostituiscono), uno per occorrenza
   (B15), in ordine di posizione nel testo. Le corrispondenze si cercano tutte e, tra quelle
   sovrapposte, vince la prima in quest'ordine di priorità (A27, A28): IBAN, codice fiscale, email,
   data, percentuale, importo, primo telefono dopo l'indizio, partita IVA, altri telefoni.

| Token | Forme riconosciute (esempi inventati) | Note |
| --- | --- | --- |
| `__iban__` | `IT00 X000 0000 0000 0000 0000 000`, compatto o a blocchi | paesi di `lunghezze_iban`, lunghezza esatta; IT/SM: basta la struttura `IT\d\d[A-Z]\d{10}[A-Z0-9]{12}` anche con controllo errato; altri paesi: controllo modulo 97; A20: O→0, I/l→1 nelle posizioni numeriche italiane, fino a 2 separatori tra blocchi; anche attaccato a "IBAN" |
| `__cf__` | `ESMPRV80A01Z999X` (struttura del CF persona fisica, valore inventato) | 16 caratteri, lettere di omocodia ammesse |
| `__email__` | `m.esempio@fornitore.example`, anche con spazio attorno a `@` | |
| `__data__` | `31/12/2029`, `31-12-29`, `31.12.2029`, `31 / 12 / 2029`, `1 gennaio 2027`, `1° gennaio 2027` | con il punto o con spazi serve l'anno a 4 cifre ("versione 1.2.10" non è data); ISO `2025-03-01` non riconosciuta |
| `__percentuale__` | `22%`, `3,5 %`, `10 per cento` | "3,5%" dà solo la percentuale (B16) |
| `__importo__` | `€ 1.500,00`, `1.500 euro`, `500euro`, `€: 1.500`, `EUR 12,50`, `1.500,00` | A21: senza valuta solo la forma completa `1.500,00`; al più 4 gruppi di migliaia, 15 cifre |
| `__telefono__` | `+39 02 1234567`, `Tel. 02 1234567`, `cell. 333 1234567` | solo con indizio (A31, sezione 5.3) |
| `__piva__` | `12345678901`, `IT12345678901`, `P.IVA01234567890` | 11 cifre isolate, senza controllo della cifra finale (A22); solo `__piva__`, non anche `__cf__` (A15) |

Esempi reali dell'output di `tokenizza` (testi inventati):

```text
"Il contratto decorre dal 1° gennaio 2027 e scade il 31/12/2029."
 → ['contratt', 'decorr', '1', 'gennai', '2027', 'scad', '31', '12', '2029', '__data__', '__data__']

"Corrispettivo di € 1.500,00 oltre IVA al 22%."
 → ['corrispett', '1', '500', '00', 'oltre', 'iva', '22', '__importo__', '__percentuale__']

"P.IVA 12345678901 - Tel. 02 1234567 - email m.esempio@fornitore.example"
 → ['p', 'iva', '12345678901', 'tel', '02', '1234567', 'email', 'm', 'esemp', 'fornitor', 'exampl',
    '__piva__', '__telefono__', '__email__']

"importo 1.500 senza valuta, 1.500,00 senza valuta"
 → [..., '__importo__']           (solo la seconda forma è un importo, A21)
```

**Query** (`tokenizza_query`): i token di tipo scritti nella query (anche in maiuscolo) vengono tolti
dal testo e aggiunti così come sono; le parole restanti si tokenizzano come sopra:

```text
"durata del contratto __data__"  → ['dur', 'contratt', '__data__']
"__data__"                       → ['__data__']
"..."                            → []   (query rifiutata da analizza_richiesta)
```

**Testo della query per l'embedding** (`testo_query_denso`, A5): senza token di tipo; se non resta
nessuna parola non-stopword, i token si sostituiscono con `testo_sostitutivo_tipi`:

```text
"durata del contratto __data__" → "durata del contratto"
"__data__"                      → "data"
"__telefono__ __email__"        → "telefono email"
```

Prestazioni: le espressioni sono costruite per restare lineari (ricerca dell'a capo solo nella
finestra, numero di gruppi limitato, ricerca della voce di indice solo in coda); i test di
crescita lineare sono in `test_telefono.py` e `test_chunking_regressioni_2.py`.

### 5.3 Telefoni (regole A27-A31)

A31 (25/11/2026) ha semplificato le regole: nelle pratiche i telefoni hanno sempre il +39 e l'OCR
conserva il "+". Regole del codice:

1. **Sequenza**: gruppi di cifre separati da **un solo** separatore (spazio, `.`, `-`, `/` o spazi
   speciali), fino a 6 gruppi; ammessi `+39`, `+ 39`, `(+39)`, `(0)2`, `(02)`. La sequenza non inizia
   dentro un decimale ("1,5" o "2.3"), salvo con "+".
2. **Blocchi**: la sequenza si divide a ogni prefisso internazionale (`+...` o `00` seguito da una
   cifra diversa da 0): "+39 02 1234567 0039 333 1234567" sono due blocchi.
3. **Indizio obbligatorio**: un blocco è telefono solo se ha il prefisso `+39`/`0039` (anche
   attaccato: "+390212345678") oppure se l'**ultima parola prima del numero, sulla stessa riga**
   (entro 25 caratteri), è un'etichetta di telefono. Le parole senza lettere né cifre (`:`, `|`, `—`)
   si saltano; la punteggiatura ai bordi si toglie ("Tel.:"); le etichette composte si provano per
   parti ("tel./fax"). Senza indizio non c'è mai telefono.
4. **Esteri esclusi** (A29): prefisso diverso da 39 ("+33...", "0041...") → nessun telefono. I numeri
   verdi e speciali (800, 848...) non sono esclusi da una regola apposita: cadono perché iniziano con
   8, che non è né 0 (fisso) né 3 (mobile).
5. **Validità**: tolto il prefisso, fisso = inizia con 0 e ha 6-11 cifre; mobile = inizia con 3 e ha
   9-10 cifre.
6. **Più numeri dopo un indizio**: si cerca una divisione di **tutti** i gruppi in numeri validi
   (vincono le parti più lunghe da sinistra); se non esiste, vale il tratto valido più lungo
   dall'inizio. Solo il primo numero ha `con_indizio = True` e vince sulla P.IVA (A28); gli altri
   hanno priorità più bassa della P.IVA.
7. Date e importi già trovati vengono coperti con spazi prima della ricerca, così non si fondono
   con un telefono vicino ("€ 1.500 +39 333 1234567").

Esempi verificati sul codice (numeri inventati):

| Testo | Token |
| --- | --- |
| `Tel. 06123456789` | `__telefono__` (con indizio vince sulla P.IVA, A28) |
| `12345678901` | `__piva__` |
| `Numero 02 1234567 senza etichetta` | nessuno (manca l'indizio) |
| `Tel. 02 1234567 02 7654321` | `__telefono__`, `__telefono__` (divisione che copre tutto) |
| `tel. 02 1234567 2025` | un `__telefono__` ("02 1234567": tratto valido più lungo) |
| `tel. 02 1234567 01234567890` | `__telefono__`, `__piva__` |
| `Tel. 02 1234567 / 333 1234567` | un solo `__telefono__`: " / " sono tre separatori, quindi il secondo numero è una sequenza nuova senza indizio |
| `+39 000 0000001 / cell. +39 000 0000002` | due `__telefono__` |
| `Tel.: +33 1 23456789` | nessuno (estero) |
| `Tel. 800 123456` | nessuno (né fisso né mobile) |

Limiti noti (da `docs/stato.md`): "Tel. ufficio 02 ...", "Tel. n. 02 ...", etichetta e numero su
righe diverse (coppie del modulo), colonna di tabella con l'intestazione "Telefono" non danno
telefono; "+39 02-12-1234" dà una data; "+39 - 333 1234567" non dà telefono; un mese/anno dopo il
telefono ("Tel. 02 1234567 01/2025") diventerebbe un secondo telefono (secondo l'utente non capita).

### 5.4 Ricerca ibrida

Ingresso: `RichiestaRicerca` validata, indice caricato. Specifica sez. 8; decisioni A1, A2, A9, A14,
A32, B17-B20, B22.

1. **Codifica delle query**: tutte le query di tutti i gruppi, in un'unica chiamata
   `codifica_query`, sul testo di `testo_query_denso`; vettori normalizzati.
2. **Preparazione per documento** (`prepara_documenti`): per ogni documento con chunk, posizioni,
   matrice dei vettori, `IndiceBM25` ricostruito dai token, `documentType`.
3. Per **ogni gruppo** → per **ogni query** → per **ogni documento**:
   1. **tipo atteso**: solo se il gruppo è una famiglia nota con tipi attesi (A9); vero se il
      `documentType` pulito contiene un nome di tipo atteso come sequenza di parole intere (A32);
      `documentType` vuoto → falso (B22);
   2. `k_extra = delta_k_tipo_atteso` e `tau_doc = tau − delta_tau_tipo_atteso` se il tipo è atteso,
      altrimenti 0 e `tau`;
   3. **coseni** = vettori del documento · vettore della query;
   4. **top-k denso**: i `k_denso + k_extra` coseni più alti (a parità, posizione più bassa);
   5. **top-k BM25**: `IndiceBM25.top_k(token_query, k_bm25 + k_extra)`, solo tra i chunk con almeno
      un token della query (A2); saltato se la query non ha token;
   6. **unione** dei candidati dei due canali (con `canali = "denso"` o `"bm25"` si usa uno solo);
   7. **filtro tau**: un candidato passa se `coseno ≥ tau_doc` (anche se trovato solo da BM25, A1);
      con `tau_su_bm25 = False` (variante di valutazione) un candidato trovato da BM25 passa sempre.
   I documenti diversi da quello atteso **non sono mai esclusi**: hanno solo k e tau normali.
4. **Composizione** (`componi_risultato`): solo i candidati che passano; un chunk compare **una
   volta** con l'elenco dei gruppi che l'hanno selezionato (in ordine di richiesta), l'unione dei
   canali (`trovato_da`, B18, sempre "denso" prima di "bm25") e il **coseno massimo** tra le query
   che l'hanno selezionato (B17), arrotondato a 4 decimali.
5. **Ordinamento** (B19): per `documentName`, poi `documentID`, poi `posizione`.
6. **Query ufficiali** (solo se `verifica_query_ufficiali`, cioè in "form"): sezione 5.5.

Nessun tetto di token nell'output (specifica sez. 9). Il risultato è deterministico a parità di
modello e ambiente (B28).

Esempio numerico inventato ("form", gruppo `contacts`, query "recapito telefonico ... __telefono__",
pratica con due documenti):

```text
Documento "All. N - Oversight Governance.pdf"  (pulito: "oversight governance" ⊇ "governance": atteso)
   k = 3+1 = 4 per canale, tau = 0,87 − 0,02 = 0,85
   denso top-4: pos 2 (0,91), pos 1 (0,88), pos 0 (0,86), pos 3 (0,84)
   bm25  top-4: pos 2, pos 3            (solo i chunk con "telefon", "recap", "__telefono__"...)
   unione: 0, 1, 2, 3 → passano 0 (0,86), 1 (0,88), 2 (0,91; denso+bm25); 3 (0,84) scartato
Documento "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf"  (non atteso per contacts)
   k = 3, tau = 0,87
   denso top-3: pos 14 (0,86), pos 2 (0,85), pos 9 (0,84) → nessuno passa
```

### 5.5 Verifica delle query ufficiali (B20)

`hash_gruppi` calcola un'impronta indipendente dall'ordine:

1. per ogni gruppo, le query con spazi normalizzati (`" ".join(q.split())`), ordinate;
2. la lista `[nome, query_ordinate]` di tutti i gruppi, ordinata;
3. `json.dumps(..., ensure_ascii=False, separators=(",", ":"))`;
4. SHA-256 esadecimale.

`verifica_query_ufficiali(gruppi, catalogo)`:

- hash uguale a quello del catalogo → `(True, [])`;
- altrimenti `(False, avvisi)` con, in quest'ordine: `query_non_ufficiali` (sempre, per primo);
  `gruppo_duplicato` per ogni nome ripetuto; `gruppo_sconosciuto` per ogni nome non tra le
  famiglie; `famiglie_mancanti` (un avviso con l'elenco); `query_diverse` per ogni gruppo noto, non
  duplicato, con query diverse. Gli avvisi contengono nomi di gruppo e mai il testo delle query.
- La ricerca **non viene bloccata**: si esegue comunque con le query ricevute.

In "domanda" il confronto non si fa mai: `query_ufficiali = false` e nessun avviso (A14).

### 5.6 Formato di salvataggio su disco

Cartella di una pratica: `<cartella>/<sha256(caseID)>/` (il caseID non entra mai nel percorso, B25).

```text
<sha256(caseID)>/
├── manifest.json              {"versione": "<id>"}: versione attiva, scritto per ultimo
├── accesso.json               {"ultima_ricerca": "2026-11-25T10:00:00+00:00", "versione": "<id>"}
└── versioni/
    └── <id>/                  id = time_ns a 20 cifre + 12 caratteri esadecimali casuali
        ├── meta.json          {"caseID", "creato_il", "dimensione", "modello", "versione_formato"}
        ├── chunks.jsonl       un Chunk per riga (asdict, layout come stringa)
        ├── tokens.jsonl       una lista di token per riga
        └── embeddings.npy     matrice float32 (n_chunk × dimensione), senza pickle
```

I JSON sono scritti con `ensure_ascii=False` e `sort_keys=True`, in UTF-8. BM25 non si salva: si
ricostruisce dai token al caricamento.

**Salvataggio** (`salva`):

1. scrive tutti i file in una cartella di versione nuova (nome ordinato nel tempo);
2. attiva la versione scrivendo il manifest con sostituzione atomica (file temporaneo + `os.replace`,
   con fino a 5 tentativi se un lettore tiene aperto il file su Windows), **solo se** non c'è già una
   versione attiva più recente ("vince l'ultimo iniziato");
3. se nel frattempo la propria versione è stata tolta da un salvataggio più recente, il manifest
   viene puntato alla versione completa più recente;
4. toglie le versioni più vecchie di quella attiva (le più recenti sono salvataggi in corso); la cartella della versione superata viene tolta così.

`salva` restituisce `True` se la versione è diventata attiva, `False` altrimenti.

**Caricamento** (`carica`): legge il manifest una volta, valida `meta.json` (pydantic, data con
fuso), controlla caseID e versione di formato, controlla la scadenza, poi legge chunk, token e
vettori dalla stessa cartella. Se un file manca perché il manifest è cambiato, riprova (fino a 3
volte) sulla nuova versione. Verifica la coerenza: stesso numero di righe nei tre file, dimensione
uguale a quella dei metadati, valori finiti; altrimenti `IndiceNonDisponibile("indice danneggiato")`.

**Scadenza (TTL, A11)**: un indice scade `ttl_minuti` (30) dopo l'ultima ricerca registrata **per
quella versione**, oppure dopo `creato_il` se non è mai stato cercato. Ogni ricerca riuscita
(`registra_ricerca`) sposta la scadenza; una reindicizzazione crea una versione nuova e azzera
l'accesso (l'`accesso.json` della versione vecchia viene ignorato). Uno scaduto si cancella al primo
accesso (`carica`, `esiste`, `registra_ricerca`), ma **solo se il manifest punta ancora** a quella
versione: un indice appena riscritto non viene cancellato.

**Pulizia** (`elimina_scaduti`): per ogni cartella della radice, cancella gli indici scaduti; una
cartella senza indice leggibile (salvataggio in corso o interrotto, metadati danneggiati) si cancella
solo se nessun suo file è stato modificato da più di `grazia_secondi` (300), misurati con l'ora reale
dei file. In Fase 6 va collegata a un'esecuzione periodica.

Esempio di cronologia inventata (orologio iniettato):

```text
10:00  POST /index    → versione V1, creato_il 10:00, scade alle 10:30
10:20  POST /search   → accesso.json {V1, 10:20}, scade alle 10:50
10:40  POST /index    → versione V2 attiva, V1 tolta; accesso.json di V1 ignorato, scade alle 11:10
11:15  POST /search   → scaduto: V2 cancellata, IndiceNonDisponibile("indice scaduto: reindicizzare la pratica")
```

---

## 6. Schemi di input e output, avvisi ed errori

Gli endpoint HTTP non esistono ancora (Fase 6): qui si descrivono gli schemi che `core/` accetta e
produce, cioè quello che gli handler dovranno solo convertire. Tutti i dati sono inventati.

### 6.1 POST /index: richiesta

```json
{
  "caseID": "PRATICA-ESEMPIO-0001",
  "documents": [
    {
      "documentID": "DOC01",
      "documentName": "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf",
      "documentType": "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf",
      "pageCount": 2,
      "pages": [
        {
          "pageNumber": 1,
          "pageText": "Banca Esempio S.p.A.\n12.\nDURATA E RECESSO\n12.1 Il presente Contratto decorre dal 01/02/2027.",
          "lines": [
            { "text": "Banca Esempio S.p.A.", "top": 0.04, "left": 0.10, "width": 0.25, "height": 0.015 },
            { "text": "12.", "top": 0.15, "left": 0.10, "width": 0.02, "height": 0.015 },
            { "text": "DURATA E RECESSO", "top": 0.17, "left": 0.10, "width": 0.20, "height": 0.015 },
            { "text": "12.1 Il presente Contratto decorre dal 01/02/2027.", "top": 0.19, "left": 0.10, "width": 0.60, "height": 0.015 }
          ]
        }
      ]
    },
    {
      "documentID": "DOC02",
      "documentName": "All. N - Oversight Governance.pdf",
      "documentType": null,
      "pageCount": 1,
      "pages": [
        {
          "pageNumber": 1,
          "pageText": "NOMINATIVO\n: Mario Esempio\nRECAPITO TELEFONICO\n: +39 000 0000001",
          "lines": [
            { "text": "NOMINATIVO", "top": 0.12, "left": 0.10, "width": 0.12, "height": 0.015 },
            { "text": ": Mario Esempio", "top": 0.14, "left": 0.10, "width": 0.18, "height": 0.015 },
            { "text": "RECAPITO TELEFONICO", "top": 0.17, "left": 0.10, "width": 0.22, "height": 0.015 },
            { "text": ": +39 000 0000001", "top": 0.19, "left": 0.10, "width": 0.18, "height": 0.015 }
          ]
        }
      ]
    }
  ]
}
```

Regole: campi sconosciuti ignorati; `documentType` può essere `null` o mancare (diventa `""`, e
allora la radice del percorso è `documentName` e non c'è preferenza per tipo); tutti gli altri campi
sono obbligatori e mai `null` (decisione "Null OCR"). Ogni `POST /index` contiene l'intera pratica e
sostituisce l'indice precedente (A10).

### 6.2 POST /index: risposta

`RispostaIndice` (mai testo dei documenti). Per l'esempio sopra (con `pageCount` di DOC01 = 2 ma una
sola pagina presente):

```json
{
  "index_id": "PRATICA-ESEMPIO-0001",
  "documenti": 2,
  "chunk": 2,
  "modello_embedding": "ibm-granite/granite-embedding-311m-multilingual-r2@44399559930365213510b1ee2eb15ded83374f0e",
  "avvisi": [
    { "codice": "page_count_incoerente", "messaggio": "pageCount 2, pagine presenti 1", "documentID": "DOC01", "pageNumber": null },
    { "codice": "pagine_mancanti", "messaggio": "Pagine mancanti rispetto a pageCount: 1", "documentID": "DOC01", "pageNumber": null }
  ]
}
```

Messaggi fissi degli avvisi di input, chunking e indicizzazione:

| Codice | Messaggio |
| --- | --- |
| `documento_senza_pagine` | "Il documento non contiene pagine" |
| `pagina_duplicata` | "Pagina duplicata: viene tenuta la prima ricevuta" |
| `page_count_incoerente` | "pageCount {n}, pagine presenti {m}" |
| `pagine_mancanti` | "Pagine mancanti rispetto a pageCount: {n}" |
| `pagina_oltre_page_count` | "Numero di pagina maggiore di pageCount" |
| `page_text_incoerente` | "pageText non coincide con lines: viene usato lines" |
| `righe_assenti` | "lines non contiene testo: righe ricavate da pageText, senza coordinate" |
| `pagina_vuota` | "La pagina non contiene testo" |
| `coordinate_anomale` | "Righe con coordinate fuori intervallo: {n}" |
| `testo_non_valido` | "Caratteri non validi sostituiti nei metadati del documento" / "... nel testo della pagina" |
| `documento_senza_chunk` | "Il documento non ha testo indicizzabile" |
| `paragrafo_diviso_per_frasi` | "Paragrafo oltre il massimo diviso per frasi" |
| `blocco_oltre_massimo` | "Blocco indivisibile oltre il massimo di token" |
| `indice_sostituito` | "Indice non attivato: un'altra indicizzazione della pratica lo ha superato; la ricerca usa quella attiva" (POST /index, quando il salvataggio viene superato) |

### 6.3 POST /search: richiesta

Modalità "form" (una chiamata con tutte le famiglie e le query ufficiali di `config/famiglie.json`):

```json
{
  "index_id": "PRATICA-ESEMPIO-0001",
  "modalita": "form",
  "gruppi": [
    { "nome": "contacts", "query": ["oversight governance referente responsabile nome cognome ruolo", "..."] },
    { "nome": "contract_date_notice", "query": ["il contratto decorre e ha efficacia dal __data__ fino alla scadenza del __data__", "..."] }
  ]
}
```

Modalità "domanda" (query generate dall'agente da una domanda dell'utente):

```json
{
  "index_id": "PRATICA-ESEMPIO-0001",
  "modalita": "domanda",
  "gruppi": [ { "nome": "contacts", "query": ["recapito telefonico telefono cellulare del referente __telefono__"] } ]
}
```

In "domanda", se `nome` è una famiglia nota vale la preferenza per tipo (A9); un nome qualsiasi
("domanda_1") è ammesso, senza preferenza e senza avvisi.

### 6.4 POST /search: risposta

```json
{
  "index_id": "PRATICA-ESEMPIO-0001",
  "modalita": "form",
  "query_ufficiali": false,
  "avvisi": [
    { "codice": "query_non_ufficiali", "messaggio": "le query non sono quelle ufficiali", "documentID": null, "pageNumber": null },
    { "codice": "famiglie_mancanti", "messaggio": "famiglie assenti: corporate_parties, regulatory_criticality, cloud_data_location", "documentID": null, "pageNumber": null },
    { "codice": "query_diverse", "messaggio": "query diverse da quelle ufficiali: contacts", "documentID": null, "pageNumber": null }
  ],
  "chunk": [
    {
      "chunk_id": "DOC02#0000",
      "documentName": "All. N - Oversight Governance.pdf",
      "pageIds": ["DOC02_P1"],
      "pagine": [1, 1],
      "sezione": "",
      "percorso": "All. N - Oversight Governance.pdf",
      "gruppi": ["contacts"],
      "trovato_da": ["denso", "bm25"],
      "coseno": 0.9012,
      "testo": "NOMINATIVO\n: Mario Esempio\nRECAPITO TELEFONICO\n: +39 000 0000001"
    },
    {
      "chunk_id": "DOC01#0000",
      "documentName": "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf",
      "pageIds": ["DOC01_P1"],
      "pagine": [1, 1],
      "sezione": "12.1",
      "percorso": "Contratto di Appalto di Servizi Fornitore Esempio S.r.l.pdf › 12. DURATA E RECESSO › 12.1",
      "gruppi": ["contract_date_notice"],
      "trovato_da": ["denso"],
      "coseno": 0.8833,
      "testo": "Il presente Contratto decorre dal 01/02/2027."
    }
  ]
}
```

Nota sull'ordine: "All. N ..." precede "Contratto ..." perché l'ordinamento è per `documentName`
(confronto di stringhe Python, quindi sensibile a maiuscole e accenti). Con le query ufficiali
complete, `query_ufficiali` è `true` e `avvisi` è vuoto. In "domanda" `query_ufficiali` è sempre
`false` e `avvisi` vuoto.

Campi non restituiti all'agente: `caseID`, `documentID`, `documentType`, `posizione`, `parte`,
`layout`, `testo_indicizzato` (restano nell'indice). `parte` ("1/2", "2/2") indica che una
sezione lunga è stata divisa in più chunk: è un metadato della specifica sez. 5, non previsto
nell'output della sez. 9, e resta interno.

### 6.5 Errori

`core/` solleva eccezioni tipizzate senza valori dell'input. La traduzione in risposte HTTP è
compito della Fase 6, non ancora iniziata; l'unica regola già decisa è B24 (pratica inesistente →
404).

| Eccezione | Quando | Contenuto |
| --- | --- | --- |
| `ErroreInputPratica` (`ValueError`) | JSON di `/index` strutturalmente non valido, `documentID` duplicato, identificativi vuoti | `dettagli`: lista di `(campo, codice)` |
| `ErroreRichiestaRicerca` (`ValueError`) | richiesta di `/search` non valida, modalità non valida (codice `enum` sul campo `modalita`), query vuote o di sola punteggiatura (`query_vuota`) | `dettagli` |
| `IndiceNonDisponibile` (`LookupError`) | pratica mai indicizzata, scaduta, danneggiata, formato non compatibile, versione sparita più volte | messaggio fisso |
| `ModelloIncompatibile` (`ValueError`) | indice costruito con un altro modello o dimensione | messaggio fisso |
| `ErroreFamiglie` (`ValueError`) | `config/famiglie.json` mancante o non valido | nome del file |
| `ErroreEmbedding` (`ValueError`) | vettori di forma sbagliata o non finiti; revisione o tipo di dati non validi | messaggio |

---

## 7. Valutazione

Tutto il codice di valutazione produce solo **numeri aggregati** (specifica sez. 10): il testo dei
documenti non esce mai. La valutazione sul gold set reale la lancia l'utente (piano sez. 6).

### 7.1 Gold set (`eval/gold.py`)

- `ASSENTE = "ASSENTE"`.
- `RigaGold(set_id, famiglia, campo, valore, file, pagina, estratto)`; proprietà `assente`
  (`estratto == "ASSENTE"`). Corrispondenze (B30): `set_id` = `caseID`, `file` = `documentName`,
  `famiglia` = nome del gruppo.
- `CasoDomanda(set_id, famiglia, campo, domanda, query)`: domanda di esempio, query che l'agente
  dovrebbe generare e campo cercato.
- `scrivi_csv(percorso, righe)`: intestazione dai campi della dataclass; lista vuota → `ValueError`.
- `leggi_gold(percorso) -> list[RigaGold]`, `leggi_domande(percorso) -> list[CasoDomanda]`:
  l'intestazione deve coincidere esattamente con i campi (`ValueError` altrimenti).

Formato CSV (UTF-8):

```csv
set_id,famiglia,campo,valore,file,pagina,estratto
SINT-001,contacts,telefono,+39 000 0000001,All. N - Oversight Governance.pdf,1,+39 000 0000001
SINT-003,contacts,nome_cognome,ASSENTE,,,ASSENTE
```

Un valore presente in più documenti ha una riga per ogni punto; il campo è trovato se esce almeno
uno di quei chunk (A33).

### 7.2 Metriche (`eval/metriche.py`)

`normalizza_testo(testo)` (B27): toglie `[pag. N]`, ricompone la sillabazione (`lettera-` + spazi +
lettera), compatta gli spazi, `casefold`.

`chunk_con_estratto(indice, riga) -> set[int]`: posizioni dei chunk con `documentName == riga.file`
il cui testo normalizzato **contiene** l'estratto normalizzato. Un estratto a cavallo di due chunk
non conta (B27). La pagina del gold non è usata nel confronto.

`valuta_pratica(indice, gold, candidati) -> (esiti, coseni_giusti, coseni_sbagliati, restituiti)`:

1. per ogni riga del gold della pratica non ASSENTE, i chunk giusti; raggruppati per (famiglia, campo);
2. per ogni (gruppo, posizione) dei candidati, il coseno massimo (anche dei candidati scartati da
   tau); le posizioni che passano, per gruppo;
3. un campo è **trovato** se almeno uno dei suoi valori ha un chunk giusto tra quelli passati per la
   **sua** famiglia (un chunk selezionato da un'altra famiglia non conta);
4. `coseno_giusto` = coseno migliore di un chunk giusto tra tutti i candidati;
5. coseni giusti/sbagliati: candidati (gruppo, posizione) giusti o no per quella famiglia, per tarare tau;
6. `restituiti` = unione delle posizioni passate (dopo la deduplica).

`EsitoCampo(set_id, famiglia, campo, trovato, coseno_giusto, estratto_nell_indice=True)`; `estratto_nell_indice` è falso se nessuna riga del campo ha l'estratto in un chunk.
`Riepilogo(campi, trovati, recall_per_famiglia, chunk_restituiti, token_restituiti, coseni_giusti,
coseni_sbagliati, campi_senza_estratto_nell_indice=0)` con proprietà `recall`. `riepiloga(...)` aggrega più pratiche (medie per pratica
o per caso).

Metriche della specifica sez. 10 implementate: recall per famiglia, distribuzione dei coseni dei
chunk giusti e sbagliati, chunk e token restituiti (totali, non per famiglia), confronto delle
varianti di canale. **Non ancora implementate** (Fase 7): recall per documento, token per famiglia,
indicatori dei campi ASSENTE (A13: numero di chunk e coseno massimo).

### 7.3 Esecuzione (`eval/esegui.py`)

- `GRUPPO_DOMANDA = "domanda"`: nome di gruppo neutro per i casi "domanda" (nessuna preferenza per
  tipo, A9: caso peggiore).
- `EmbedderConMemoria(embedder)`: implementa `Embedder`; ricorda i vettori delle query già viste
  (codifica le nuove in ordine alfabetico, per determinismo); i passaggi non sono memorizzati.
- `Valutazione(riepilogo, esiti)`.
- `carica_indici(percorsi, embedder, archivio=None) -> list[IndicePratica]`: legge i JSON nel
  formato di `/index`, li valida e costruisce gli indici; con un archivio riusa quelli già salvati
  per lo stesso modello e salva i nuovi.
- `valuta_form(indici, gold, embedder, catalogo, cfg)`: per ogni pratica, una ricerca con tutte le
  famiglie e le loro query ufficiali, tramite `trova_candidati` (così si vedono anche i chunk
  scartati da tau).
- `valuta_domande(indici, gold, casi, embedder, catalogo, cfg)`: una ricerca per caso con
  `GruppoQuery(nome="domanda", query=[caso.query])`; salta i casi i cui valori sono tutti ASSENTE.
- `_preparati(indice)`: cache per indice di `prepara_documenti` (BM25 e vettori), con controllo
  dell'identità dell'oggetto.
- Token restituiti contati con `ContatoreStimato(1,3)` sul `testo` dei chunk.

### 7.4 Generatore sintetico (`eval/sintetico/`, A33)

Comando: `python -m eval.sintetico.genera` → scrive in `tests/fixtures/sintetico/` le pratiche
`SINT-001.json`, `SINT-002.json`, `SINT-003.json`, `gold.csv` e `domande.csv`. Deterministico:
stessa versione del codice, stessi file (verificato da `test_file_generati_aggiornati`).

| Modulo | Contenuto |
| --- | --- |
| `scenari.py` | `Scenario` (tutti i valori di una pratica, `None` = campo assente), `Subfornitore`, `LayoutContatti` (`modulo`, `tabella`, `assente`), le 3 pratiche `SCENARI`, `CAMPI` per famiglia (come nelle schede) |
| `blocchi.py` | blocchi di contenuto: `Titolo` (anche su due righe), `Paragrafo` (con `rumore`), `Elenco`, `Modulo`, `Caselle`, `Tabella`, `Riga`, `Indice`, `NuovaPagina`; `Valore(famiglia, campo, valore, estratto)`; `Documento(documentID, nome, blocchi, intestazione, tipo)` con `document_type` = nome del file |
| `documenti.py` | i documenti di una pratica (contratto, condizioni generali, descrizione del servizio, elenco del gruppo, 2 polizze, informativa sicurezza, nomina responsabile, elenco policy, diritti di accesso, IRQ, control assessment, outsourcing determination, compliance determination, notifica BCE, exit plan e governance se previsti), con i valori del gold e i casi difficili delle schede; prefisso dell'allegato variabile per pratica ("All. N - ", "Allegato 10 - ", "All. O -") |
| `riempitivo.py` | testo generico deterministico (`random.Random(seme)`): frasi, paragrafi, articoli numerati di riempimento come distrattori |
| `impagina.py` | `impagina(documento, set_id, cfg=ConfigImpaginazione())`: posa le righe nelle pagine con coordinate (margine alto 0,12, fondo 0,86, passo 0,02, spazio tra paragrafi 0,03, 78 caratteri per riga), intestazione ripetuta a `top` 0,04 e "Pagina N di M" a 0,95 (solo se più pagine), indice con le pagine vere dei titoli (due passate), sillabazione OCR ogni 4 righe nei paragrafi con rumore; restituisce il JSON e le righe del gold con la pagina in cui inizia ogni estratto (`ValueError` se l'estratto non è nel blocco) |
| `genera.py` | `DOMANDE` (domande di esempio delle schede con query e campo), `genera_pratica` (aggiunge le righe ASSENTE per i campi senza valore e rifiuta campi non previsti), `casi_domanda`, `genera` |

Le tre pratiche: SINT-001 normale (moduli etichetta-valore, rinnovo tacito, tutti i campi presenti;
77 pagine, 17 documenti); SINT-002 layout diversi (articoli "Art. N -", tabelle, date in lettere,
classificazione in due stati; 73 pagine, 17 documenti); SINT-003 senza governance né exit plan, con
molti campi ASSENTE (68 pagine, 15 documenti). `gold.csv`: 174 righe, 34 ASSENTE. `domande.csv`:
138 righe (46 domande × 3 pratiche), di cui 111 valutabili.

### 7.5 Taratura (`eval/taratura.py`)

Comando: `python -m eval.taratura [cartella_gold] [file_risultati.json] [cartella_cache_indici]`.
Usa il modello vero (`EmbedderSentenceTransformers(CONFIG_INDICE.embedding)`, avvolto in
`EmbedderConMemoria`); con la cartella di cache gli indici sono salvati in un `ArchivioLocale` con
`ttl_minuti = 10**7` e riusati.

1. Distribuzioni dei coseni senza filtro (`tau = -1`): "form" con k 3+3, "domanda" con k 2+2; p10,
   p25, mediana, p75, p90 (`statistics.quantiles`, solo con almeno 10 valori).
2. Griglia: `K = (2, 3, 4, 5)` per k denso e k BM25, `TAU = (-1.0, 0.80, 0.82, 0.84, 0.85, 0.86,
   0.87, 0.88, 0.89)`, `DELTA_K = (0, 1, 2)`, `DELTA_TAU = (0.0, 0.02, 0.04)`: 1.296 combinazioni,
   ognuna valutata in "form" e "domanda".
3. Varianti di canale (solo denso, solo BM25) con k 3+3 e nessun filtro.
4. Stampa e salva (opzionale) solo numeri aggregati.

### 7.6 Risultati (da `docs/taratura.md`, 25/11/2026)

Modello Granite alla revisione fissata, float32, CPU; 3 pratiche (522 chunk), 116 campi presenti in
"form", 105 casi "domanda" (111 nella verifica finale).

Distribuzione dei coseni (candidati senza filtro):

| Modalità | Giusti: p10 / mediana / p90 (n) | Sbagliati: p10 / mediana / p90 (n) |
| --- | --- | --- |
| form (k 3+3) | 0,870 / 0,893 / 0,915 (59) | 0,814 / 0,846 / 0,872 (1.602) |
| domanda (k 2+2) | 0,826 / 0,857 / 0,905 (117) | 0,783 / 0,821 / 0,855 (3.183) |

"form", per pratica:

| Configurazione | Recall | Chunk | Token stimati |
| --- | --- | --- | --- |
| k 2+2, nessun filtro | 100% | 153 | 15.500 |
| k 2+2, tau 0,86, nessuna preferenza | 96% (contacts 50%) | 84 | 9.200 |
| k 2+2, tau 0,87, tipo atteso tau −0,02 | 100% | 57 | 6.900 |
| **k 3+3, tau 0,87, tipo atteso k +1 e tau −0,02 (scelta)** | **100%** | **76** | **8.600** |
| k 2+2, tau 0,89, tipo atteso tau −0,04 | 100% | 35 | 4.800 |

"domanda", per caso:

| Configurazione | Recall | Chunk | Token stimati |
| --- | --- | --- | --- |
| k 2+2, nessun filtro | 100% | 31 | 4.500 |
| **k 2+2, tau 0,80 (scelta)** | **99%** (contacts 92%) | **25** | **3.200** |
| k 2+2, tau 0,82 | 94% | 17 | 2.100 |
| k 2+2, tau 0,84 | 75% | 8 | 1.000 |

Varianti di canale (k 3+3, nessun filtro): solo denso, "form" 100% con 156 chunk e "domanda" 97%;
solo BM25, "form" 100% con 145 chunk e "domanda" 100% con 21 chunk.

Verifica dopo la revisione di fine fase (dati rigenerati, 111 casi "domanda"): "form" 100%
(116/116), 76 chunk e 8.600 token per pratica; "domanda" 97,3% (108/111; contacts 83%, 3 casi persi
su 18), 25 chunk e 3.300 token per caso.

Interpretazione (dal documento di taratura): il coseno separa di poco; la preferenza per tipo è
decisiva per contacts; in "domanda" il volume lo controlla k più che tau. Il gold sintetico è
ottimista (documenti e query scritti dalla stessa mano, pochi distrattori, campi quasi sempre nel
tipo atteso: per questo BM25 da solo va così bene). Con documenti reali i coseni possono spostarsi
in blocco: una tau fissa a 0,87 è fragile; in Fase 7 si valuteranno alternative (A24), per esempio
una soglia relativa al coseno migliore del documento, da proporre prima di cambiare la decisione.

---

## 8. Test

### 8.1 Come lanciarli

```text
.venv\Scripts\python -m pytest -q
```

Al 25/11/2026: **767 test passati**, 0 falliti, in circa 25 secondi. I test non scaricano modelli:
usano `tests/embedder_finto.py` o moduli finti; i test dell'adattatore passano anche senza PyTorch.
Per un solo file: `.venv\Scripts\python -m pytest -q tests/test_ricerca.py`.

### 8.2 Supporti

- `tests/embedder_finto.py`: `EmbedderFinto(dimensione=32, nome="finto-32")`: per ogni parola
  (in minuscolo) aggiunge 1 alla cella `sha256(parola) mod dimensione`, poi normalizza. Deterministico;
  testi con parole in comune hanno coseni alti. Registra le chiamate in `chiamate`.
- `tests/fixtures/documenti.py`: costruttori di documenti OCR sintetici (`linea`, `pagina` con
  `SALTO` per uno stacco e liste per righe di tabella, `documento` che passa dalla vera validazione,
  `frase(n)` di lunghezza nota, `Riga` in posizione esplicita).
- `tests/fixtures/pratica_minima.json`: pratica minima inventata (`CASO_SINTETICO_001`).
- `tests/fixtures/sintetico/`: output del generatore (sezione 7.4).

### 8.3 Contenuto dei file

| File | Test raccolti | Cosa copre |
| --- | --- | --- |
| `test_input.py` | 82 | schema, campi extra, `documentType` nullo, ordinamento e duplicati delle pagine, tutti i casi di `pageCount`, coerenza `pageText`/`lines`, righe da `pageText`, pagine vuote, coordinate anomale e ai limiti, riquadro fuori pagina, surrogati, errori senza valori, `repr` senza testo, determinismo, `core` senza import di Azure |
| `test_chunking.py` | 107 | contatore; intestazioni e piè di pagina; indice; paragrafi (stacco, punteggiatura, abbreviazioni, sillabazione, flusso tra pagine); titoli (due righe, sottosezioni, articoli, maiuscoli, A18); etichetta e valore; blocchi da tenere insieme (elenchi, caselle, A19, tabelle e test negativo sulle due colonne, A8); layout; dimensioni (chunk unico, unione delle corte, divisione con overlap, A3, A4); marcatori e testo indicizzato (A5); metadati; proprietà generali |
| `test_chunking_regressioni.py` | 35 | regressioni della prima revisione del chunking |
| `test_chunking_regressioni_2.py` | 86 | regressioni della seconda revisione, compresi test di crescita lineare dei tempi |
| `test_tokenizzazione.py` | 177 | parole, stopword, stemmer, apostrofi; ogni token di tipo e i falsi positivi; query e token espliciti; testo per l'embedding (A5); correzioni delle revisioni (IBAN A20, importi A21, date, P.IVA attaccata); telefono ed email |
| `test_telefono.py` | 106 | indizio (prefisso o etichetta), numeri non validi, esteri, tratto con prefisso, più numeri dopo un indizio, P.IVA (A28), vicinanza con date e importi, parametri di configurazione, tempi lineari, revisione di A31 |
| `test_bm25.py` | 11 | filtro sui termini prima del top-k (A2), parità per posizione, documenti vuoti, parametri |
| `test_embedding.py` | 26 | `normalizza` (norma 1, valori estremi, righe nulle, forme e valori non validi), embedder finto, adattatore con modulo finto (configurazione, prompt, lista vuota, metodo non deprecato, revisione nel nome, float32, revisione non commit, tipo di dati non valido), configurazione Granite |
| `test_indice.py` | 46 | costruzione (allineamento chunk/token/vettori, una sola chiamata al modello, BM25 per documento, documenti senza testo, pratica senza chunk, compatibilità, determinismo), `indicizza_pratica`, archivio locale (salvataggio e caricamento identici, nessun pickle, caseID fuori dal percorso, sostituzione, danni), scadenza A11 con orologio finto, operazioni sovrapposte simulate, metadati danneggiati |
| `test_famiglie.py` | 31 | file del progetto valido, file non valido o mancante, tipi attesi puliti, hash (ordine e spazi), sottoinsieme, gruppo sconosciuto o duplicato, query diverse, avvisi senza testo delle query, `pulisci_tipo`, `e_tipo_atteso`, parametri A32 |
| `test_ricerca.py` | 37 | tau (anche sul primo del top-k, uguaglianza), top-k per documento e parità, unione e varianti di canale, tau su BM25 e variante esente (A1), filtro BM25 (A2), preferenza per tipo e mai esclusione, A9, deduplica, coseno massimo, ordine, modalità non valida, query vuote o di soli token di tipo, `cerca` in "form" e "domanda" (A14), determinismo, registrazione della ricerca, pratica inesistente, modello diverso, una sola codifica delle query, `ConfigModalita` negativa |
| `test_valutazione.py` | 25 | CSV del gold, `normalizza_testo`, impaginazione (pagine, intestazione, celle vuote, sillabazione), generatore deterministico e file aggiornati, pratiche senza avvisi, copertura dei campi, terza pratica senza governance, tipi attesi trovati, ogni estratto in un solo chunk, valutazione con embedder finto, `EmbedderConMemoria`, cache degli indici, metriche su un indice minimo |

(I numeri sono i test raccolti da pytest, compresi i casi di `parametrize`.)

---

## 9. Limiti noti, cose rimandate e cosa manca

### 9.1 Limiti noti (da `docs/stato.md` e dal codice)

- Chunking euristico, provato solo su dati sintetici: la qualità sui documenti OCR reali va misurata
  con il gold set in Fase 7.
- Il conteggio dei token è una stima (parole × 1,3), non il tokenizer del modello (B14).
- IBAN: solo i paesi di `lunghezze_iban`; non riconosciuti se divisi tra celle di tabella (" | ");
  un IBAN troncato seguito da lettere maiuscole può essere completato da quelle.
- Date ISO (`2025-03-01`) non riconosciute; con il punto o con separatori spaziati serve l'anno a 4 cifre.
- Importi oltre 4 gruppi di migliaia (oltre 999 miliardi) non riconosciuti (limite per i tempi);
  `1500,00` e `250,00` senza valuta non sono importi (A21).
- Telefoni: limiti elencati nella sezione 5.3.
- Partita IVA senza controllo della cifra finale (A22): qualsiasi numero isolato di 11 cifre lo è.
- Modello reale provato solo su dati sintetici e su un PC; i tempi nell'ambiente definitivo vanno misurati.
- Coseni di Granite compressi: tau fissa fragile (sezione 7.6).
- Archivio locale: con salvataggi sovrapposti della stessa pratica vince quello iniziato per
  ultimo; resta una finestra di microsecondi tra controllo e scrittura del manifest, in cui un
  salvataggio più vecchio può sovrascrivere uno più nuovo e l'avviso `indice_sostituito` può essere
  errato (rimedio: scrittura condizionale, Fase 6).
- Il gold sintetico è ottimista; i documenti sul rischio hanno nomi di tipo inventati.

### 9.2 Rimandato alla Fase 7

- Metriche mancanti della specifica sez. 10: recall per documento, token per famiglia, indicatori
  dei campi ASSENTE (A13, da chiudere prima della Fase 7).
- Conteggio degli estratti del gold non localizzati in nessun chunk.
- Confronto per parole intere per gli estratti brevi ("Alto", "Medio"), che oggi possono comparire
  come sottostringa in chunk sbagliati.
- Ritaratura di `CONFIG` sul gold reale (lanciata dall'utente, solo numeri aggregati).
- Misura della variante "BM25 esente da tau" (A1) sui dati reali.
- Se la separazione dei coseni resta stretta: alternative al filtro tau fisso (A24), da proporre.

### 9.3 Cosa manca per la Fase 6 (API)

- `function_app.py` (Azure Functions v2), `host.json` con `routePrefix` vuoto per esporre `/index` e
  `/search` (B31), `api/handlers.py` senza logica di dominio, test degli handler.
- Installare e dichiarare `azure-functions` (approvato).
- Autenticazione: mai endpoint anonimi, chiavi separate per flusso OCR e agente (A12); da verificare
  cosa supporta Copilot Studio (chiave o Entra ID).
- Mappatura delle eccezioni in codici HTTP e schema `ErroreApi` (sezione 6.5).
- Creazione unica di embedder e catalogo delle famiglie per processo (il modello pesa ~630 MB).
- Collegare `ConfigArchivio` e la pulizia periodica (`elimina_scaduti`) a un'esecuzione periodica.
- Hosting e storage degli indici (A6): da definire.
- Valutare un limite di lunghezza dei nomi di gruppo riportati negli avvisi B20.
- In Fase 8: `cli.py` e `README.md` con le domande di esempio per Copilot Studio.

---

## 10. Incongruenze tra codice e documenti

Trovate durante la stesura e corrette il 25/11/2026.

| # | Incongruenza | Correzione |
| --- | --- | --- |
| 1 | La docstring di `core/telefono.py` citava "Tel. 02 1234567 / 333 1234567" come numeri che si dividono; il codice ne riconosce uno (" / " sono tre separatori) | esempio corretto in "Tel. 02 1234567/333 1234567" |
| 2 | Firme di `costruisci_indice` e `indicizza_pratica` nel piano sez. 3 diverse dal codice | piano aggiornato |
| 3 | Chiavi di `ConfigIndice` nel piano sez. 4 diverse dal codice | piano aggiornato, con rimando alla sez. 3 di questo documento |
| 4 | Priorità dei token di tipo in `docs/stato.md` (Fase 3) senza email e telefono | aggiornata con A27-A28 |
| 5 | La docstring di `core/storage.py` chiamava "formato" il campo `versione_formato` di `meta.json` | docstring corretta |
| 6 | La specifica sez. 8 riportava tau 0,45 e 0,35 | valori tarati riportati, con nota sui valori iniziali |
| 7 | Default di `ConfigModalita.delta_tau_tipo_atteso` = 0,05, mentre `CONFIG` usa 0,02 | default portato a 0,02 (nessun effetto su `CONFIG`) |
| 8 | Versioni delle librerie nel piano sez. 1 e sentence-transformers "non installato" in `docs/stato.md` (Fase 4) | aggiornati |
| 9 | `docs/famiglie/MODELLO.md` non elencava `__telefono__` ed `__email__` | aggiunti |
| 10 | Specifica 5.6 ("modulo: gruppi di coppie") senza una regola dedicata nel codice | nota nella specifica: è l'effetto delle regole generali |
| 11 | A29: 800/848 esclusi senza una regola esplicita | nota in A29: esclusi perché non iniziano con 0 o 3 |
| 12 | Metriche della specifica sez. 10 implementate solo in parte | nessuna correzione: il resto è lavoro dichiarato della Fase 7 |
| 13 | In `cerca` la ricerca veniva registrata prima del controllo del modello: una ricerca rifiutata spostava la scadenza | ordine invertito in `core/ricerca.py`, con un test |
| 14 | La struttura nel piano sez. 2 non corrispondeva ai file presenti | piano aggiornato, con i file delle Fasi 6 e 8 indicati come futuri |

---

## 11. Glossario

| Termine | Significato nel progetto |
| --- | --- |
| **Pratica** | insieme dei 13-18 documenti di un accordo di outsourcing, identificato da `caseID` |
| **caseID / index_id** | identificativo della pratica; `index_id` della ricerca è il `caseID` |
| **documentID** | identificativo stabile di un documento nella pratica; base di `chunk_id` e `pageIds` |
| **documentType** | nome del file del documento (A32); può essere vuoto |
| **Nome di tipo** | parte del nome del file, pulita, che identifica il tipo di documento (`governance`) |
| **Tipo atteso** | documento il cui nome pulito contiene un nome di tipo della famiglia: riceve k più alto e tau più bassa, mai esclusione per gli altri |
| **Riga visiva** | una riga di `lines` dell'OCR: riga del PDF, non paragrafo |
| **Norma** | mediana inferiore degli spazi verticali tra righe; misura lo spazio "normale" |
| **Stacco** | spazio verticale oltre 1,8 volte la norma: nuovo paragrafo |
| **Fascia alta/bassa** | parte alta (top ≤ 0,10) o bassa (top ≥ 0,90) della pagina, dove stanno intestazioni e piè di pagina |
| **Blocco** | unità mai spezzata: paragrafo, elenco, coppia etichetta-valore, caselle, tabella |
| **Coppia etichetta-valore** | riga MAIUSCOLA seguita da una riga che inizia con ":" (moduli) |
| **Sezione** | contenuto sotto un titolo; **percorso** = titoli aperti, dal documento alla sottosezione |
| **Layout** | `clausole` (testo a articoli) o `modulo` (prevalenza di coppie etichetta-valore) |
| **Chunk** | unità di ricerca: sottosezione, gruppo di sezioni corte o parte di una sezione lunga, con metadati |
| **Testo indicizzato** | percorso + testo del chunk senza `[pag. N]`; base di embedding e BM25 |
| **Overlap** | ripetizione dell'ultimo blocco di una parte all'inizio della successiva, solo dove si divide |
| **Token** | unità di testo; nel chunking è una stima (parole × 1,3), in BM25 è una parola normalizzata |
| **Stopword** | parole troppo frequenti per essere utili in BM25, tolte dal file `stopword_it.txt` |
| **Stemming** | riduzione delle parole alla radice (Snowball italiano): "contratto" → `contratt` |
| **Token di tipo** | token speciale aggiunto per ogni data, importo, CF, P.IVA, IBAN, percentuale, telefono, email (`__data__`...) |
| **Indizio (telefono)** | prefisso +39/0039 o etichetta di telefono subito prima del numero (A31) |
| **Embedding** | vettore numerico (768 dimensioni con Granite) che rappresenta il significato di un testo |
| **Vettore normalizzato** | vettore di norma 1; il prodotto scalare tra due vettori normalizzati è il coseno |
| **Coseno** | similarità tra query e chunk, da −1 a 1; quello riportato è il massimo tra le query che hanno selezionato il chunk |
| **Ricerca densa** | ricerca per coseno sugli embedding |
| **BM25 / BM25Plus** | punteggio lessicale basato su frequenza dei termini, rarità (IDF) e lunghezza; BM25Plus aggiunge un termine `delta` |
| **Ricerca ibrida** | unione dei candidati densi e BM25, poi filtro sul coseno |
| **top-k** | i k candidati migliori per query e per documento, per canale |
| **Canale** | modo in cui un chunk è stato trovato: `denso` o `bm25` (`trovato_da`) |
| **tau (τ)** | soglia minima di coseno perché un candidato passi |
| **delta_k / delta_tau** | aumento di k e riduzione di tau per i documenti del tipo atteso |
| **Famiglia** | gruppo di campi del form con le sue query ufficiali e i tipi attesi (5 famiglie) |
| **Gruppo** | elemento di `gruppi` nella richiesta di ricerca: una famiglia ("form") o una domanda |
| **Query ufficiali** | le query di `config/famiglie.json`; in "form" se ne verifica l'hash |
| **Modalità** | `form` (tutte le famiglie, query ufficiali) o `domanda` (query di una domanda dell'utente) |
| **Candidato** | chunk proposto da una query su un documento, prima della deduplica, con l'esito di tau |
| **Deduplicazione** | un chunk compare una sola volta nell'output, con tutti i gruppi che l'hanno selezionato |
| **Manifest** | file che indica la versione attiva dell'indice; scritto per ultimo, in modo atomico |
| **Versione** | cartella con un indice completo; nomi ordinati nel tempo |
| **TTL** | durata di conservazione: 30 minuti dall'ultima ricerca o dalla creazione (A11) |
| **Grazia** | 300 secondi prima di cancellare una cartella senza indice attivo |
| **Gold set** | elenco dei valori attesi per campo, con l'estratto esatto; `ASSENTE` se il campo manca |
| **Estratto** | frase esatta del documento che contiene il valore; il campo è trovato se l'estratto è in un chunk restituito per la sua famiglia |
| **Recall** | quota dei campi presenti trovati |
| **Taratura** | ricerca dei valori di k, tau e preferenza su una griglia, misurando recall e volume |
| **Embedder finto** | embedder deterministico dei test, basato su hash delle parole |

---

## 12. Punti chiariti con l'utente (25/11/2026)

1. Storage e percorso degli indici in produzione: da definire; il documento descrive solo l'archivio
   locale attuale.
2. Preferenza per tipo in "domanda": uguale a "form" e non tarata; nessun valore è tarato su
   documenti reali.
3. Formula dell'IDF di BM25Plus: basta il rimando a rank_bm25.
4. Scelta di Granite: dimensione dei vettori, finestra di ingresso, dimensioni del modello,
   fornitore e licenza (sez. 4.3).
5. Radice del percorso = `documentType` così com'è: voluto.
6. `parte` resta un metadato interno, non restituito all'agente.
7. Errori: documentate solo le eccezioni già implementate; le risposte HTTP sono della Fase 6.
