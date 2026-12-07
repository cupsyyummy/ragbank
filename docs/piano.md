# Piano di progetto (Fase 0)

Questo documento propone struttura, moduli, interfacce e schemi. Non contiene implementazione:
i blocchi di codice descrivono solo forme e firme. Riferimenti: `docs/specifica.md` e `CLAUDE.md`.

## 1. Verifiche fatte sull'ambiente

| Elemento | Risultato |
| --- | --- |
| Python locale | 3.13.3 (requisito: 3.11+) |
| Installati (aggiornato al 25/11/2026) | numpy 2.5.5, rank-bm25 0.2.2, sentence-transformers 6.3.0, pydantic 2.14.4, snowballstemmer 3.1.1, pytest 9.2.0, torch 2.15.0 |
| Approvati ma non installati | azure-functions (serve dalla Fase 6) |
| Modello Granite | scaricato alla revisione fissata (A23) e usato in Fase 5; i test non ne hanno bisogno |
| BM25Plus | un chunk **senza** il termine riceve punteggio positivo se il termine esiste altrove nel documento (vedi A2) |

Nessuna dipendenza nuova è necessaria oltre a quelle approvate. Per questo la configurazione usa
Python e JSON, non YAML. Il vecchio prototipo `rag_form/` non viene riusato: usa BM25Okapi, RRF e
chunking sul solo testo, in contrasto con le decisioni di `CLAUDE.md`.

## 2. Struttura delle cartelle

```text
Nuova cartella/
├── CLAUDE.md
├── pyproject.toml            # metadati e configurazione pytest
├── requirements.txt          # dipendenze di esecuzione
├── requirements-dev.txt      # pytest
├── function_app.py           # (Fase 6) punto d'ingresso richiesto da Azure Functions v2
├── host.json                 # (Fase 6)
├── cli.py                    # (Fase 8)
├── README.md                 # (Fase 8)
├── config/
│   └── famiglie.json         # famiglie, query ufficiali, tipi attesi (forniti dall'utente)
├── core/
│   ├── config.py             # CONFIG per modalità + parametri di chunking e tokenizzazione
│   ├── schemi.py             # modelli pydantic di input, chunk, ricerca, avvisi
│   ├── input.py              # validazione e normalizzazione della pratica
│   ├── chunking/
│   │   ├── tipi.py           # tipi interni dei passi di chunking
│   │   ├── geometria.py      # coordinate e confronti tra righe
│   │   ├── contatore.py      # ContatoreToken e stima parole × fattore
│   │   ├── pulizia.py        # intestazioni, piè di pagina, numeri isolati
│   │   ├── indice_doc.py     # blocchi di INDICE
│   │   ├── righe.py          # classificazione: titolo, etichetta, valore, elenco, casella, tabella
│   │   ├── paragrafi.py      # ricostruzione dei paragrafi tra righe e pagine
│   │   ├── titoli.py         # percorso gerarchico
│   │   ├── layout.py         # clausole oppure etichetta-valore
│   │   ├── dimensioni.py     # divisione, overlap, unione
│   │   └── pipeline.py       # compone i passi e produce i Chunk
│   ├── tokenizzazione.py     # token BM25 e token di tipo
│   ├── telefono.py           # riconoscimento dei telefoni per __telefono__ (A31)
│   ├── bm25.py               # BM25Plus per documento, top-k con filtro sui termini
│   ├── risorse/stopword_it.txt
│   ├── embedding.py          # interfaccia Embedder e adattatore sentence-transformers
│   ├── indice.py             # costruzione dell'indice di pratica
│   ├── storage.py            # interfaccia di storage e versione locale
│   ├── famiglie.py           # query ufficiali, hash, tipi attesi
│   └── ricerca.py            # cerca()
├── api/
│   └── handlers.py           # (Fase 6) HTTP <-> core, nessuna logica
├── eval/
│   ├── gold.py
│   ├── metriche.py
│   ├── esegui.py
│   ├── taratura.py           # griglia di k, tau e preferenza per tipo (Fase 5)
│   └── sintetico/            # generatore delle pratiche sintetiche e del gold set
├── data/
│   ├── real/                 # MAI letta da Claude, già in .gitignore
│   └── indici/               # indici salvati, con testo delle pratiche: nel .gitignore
├── docs/
└── tests/
    ├── fixtures/             # solo dati sintetici
    ├── embedder_finto.py     # deterministico, non scarica modelli
    └── test_*.py
```

Dipendenze consentite tra i moduli: `api`, `cli` ed `eval` chiamano `core`; `core` non importa mai
`api`, `eval` o Azure. `sentence_transformers` viene importato solo dentro l'adattatore, quando serve.

## 3. Interfacce principali

```python
class Embedder(Protocol):
    @property
    def nome_modello(self) -> str: ...
    @property
    def dimensione(self) -> int: ...
    def codifica_passaggi(self, testi: Sequence[str]) -> NDArray[np.float32]: ...  # righe normalizzate
    def codifica_query(self, testi: Sequence[str]) -> NDArray[np.float32]: ...     # righe normalizzate

class ContatoreToken(Protocol):
    def conta(self, testo: str) -> int: ...

class ArchivioIndici(Protocol):             # locale ora, Azure Blob in futuro
    # ttl, grazia e orologio arrivano dal costruttore (ConfigArchivio, orologio iniettato)
    def salva(self, indice: "IndicePratica") -> bool: ...  # sostituzione atomica; False se superato
    def carica(self, case_id: str) -> "IndicePratica": ...
    def esiste(self, case_id: str) -> bool: ...
    def elimina(self, case_id: str) -> None: ...
    def registra_ricerca(self, case_id: str) -> None: ...
    def elimina_scaduti(self) -> int: ...

class IndiceBM25:                           # classe concreta, una per documento
    def __init__(self, token_per_chunk: Sequence[Sequence[str]], cfg: ConfigBM25 = CONFIG_BM25) -> None: ...
    def top_k(self, token_query: Sequence[str], k: int) -> list[tuple[int, float]]: ...
    # considera solo i chunk con almeno un token della query, PRIMA del top-k
    # parità risolte con la posizione crescente

def valida_pratica(pratica: PraticaInput, cfg: ConfigInput = CONFIG_INPUT
                   ) -> tuple[PraticaNormalizzata, list[Avviso]]: ...
def crea_chunk(documento: DocumentoNormalizzato, case_id: str, cfg: ConfigChunking = CONFIG_CHUNKING,
               contatore: ContatoreToken | None = None) -> tuple[list[Chunk], list[Avviso]]: ...
def tokenizza(testo: str, cfg: ConfigTokenizzazione = CONFIG_TOKENIZZAZIONE) -> list[str]: ...  # testo dei chunk
def tokenizza_query(testo: str, cfg: ConfigTokenizzazione = CONFIG_TOKENIZZAZIONE) -> list[str]: ...  # conserva __tipo__
def costruisci_indice(pratica: PraticaNormalizzata, embedder: Embedder, cfg: ConfigIndice = CONFIG_INDICE,
                      contatore: ContatoreToken | None = None) -> RisultatoIndicizzazione: ...
def indicizza_pratica(dati: object, embedder: Embedder, archivio: Archivio,  # Protocol con la sola salva
                      cfg: ConfigIndice = CONFIG_INDICE,
                      contatore: ContatoreToken | None = None) -> RispostaIndice: ...  # dati: JSON grezzo o PraticaInput
# Aggiornate in Fase 5
def analizza_richiesta(dati: object, cfg: ConfigIndice = CONFIG_INDICE) -> RichiestaRicerca: ...
def trova_candidati(indice: IndicePratica, gruppi: Sequence[GruppoQuery], embedder: Embedder,
                    catalogo: CatalogoFamiglie, cfg: ConfigModalita, cfg_indice: ConfigIndice = ...,
                    cfg_ricerca: ConfigRicerca = ...,
                    documenti: Mapping[str, DocumentoPreparato] | None = None) -> list[Candidato]: ...
def cerca(richiesta: RichiestaRicerca, archivio: ArchivioIndici, embedder: Embedder,
          catalogo: CatalogoFamiglie, config: Mapping[Modalita, ConfigModalita] = CONFIG,
          cfg_indice: ConfigIndice = ..., cfg_ricerca: ConfigRicerca = ...) -> RispostaRicerca: ...
```

`cerca` compone `trova_candidati`, filtro tau, deduplica e ordinamento. La valutazione usa
direttamente `trova_candidati`, così vede anche i chunk giusti scartati da tau. Handler e CLI
chiamano solo `indicizza_pratica` e `cerca`.

## 4. Schemi dati

**Input** (`POST /index`): come specifica sez. 3.

```text
LineaOCR        text, top, left, width, height     (coordinate 0-1)
PaginaInput     pageNumber, pageText, lines[]
DocumentoInput  documentID, documentName, documentType = "", pageCount, pages[]
PraticaInput    caseID, documents[] (almeno 1)
```

Un JSON strutturalmente non valido produce errore. Le incoerenze di contenuto (sez. 3) producono avvisi.

**Avviso**, senza testo dei documenti:

```text
Avviso  codice, messaggio, documentID?, pageNumber?
```

**Chunk** (metadati della specifica sez. 5, più i campi interni):

```text
Chunk  caseID, documentID, documentName, documentType, chunk_id, posizione,
       pageIds[], pagine[inizio, fine], sezione, percorso, parte?, testo,
       testo_indicizzato, layout
```

- `chunk_id` = `{documentID}#{posizione:04d}`
- `pageIds` = `{documentID}_P{pageNumber}`

**Risposta di `POST /index`** (la specifica non la definisce):

```text
RispostaIndice  index_id, documenti, chunk, modello_embedding, avvisi[]
```

**Ricerca**:

```text
GruppoQuery      nome, query[] (almeno 1)
RichiestaRicerca index_id, modalita ("form" | "domanda"), gruppi[] (almeno 1)
ChunkTrovato     chunk_id, documentName, pageIds[], pagine[2], sezione, percorso,
                 gruppi[], trovato_da[], coseno, testo
RispostaRicerca  index_id, modalita, query_ufficiali, avvisi[], chunk[]
```

**Tipi interni**:

```text
RigaNormalizzata       testo, top?, left?, width?, height?, pagina
PaginaNormalizzata     pageNumber, pageId, righe[], ha_coordinate
DocumentoNormalizzato  documentID, documentName, documentType, pagine[] (ordinate)
PraticaNormalizzata    caseID, documenti[]
Candidato              gruppo, indice_query, documentID, posizione, chunk_id, coseno, canali[],
                       tipo_atteso, tau_applicata, passa
IndicePratica          caseID, modello, dimensione, creato_il, ultima_ricerca?, chunk[], embeddings, token_per_chunk[]
RisultatoIndicizzazione indice, avvisi[]
Famiglia               nome, query[], tipi_attesi[]
CatalogoFamiglie       famiglie[], hash_query
ErroreApi              codice, messaggio (mai valori dell'input)
RigaGold               set_id, famiglia, campo, valore, file, pagina, estratto
```

**Chiavi di configurazione** (nessun numero nel codice; qui le principali, l'elenco completo dei
campi è in `core/config.py` e in `docs/documentazione_tecnica.md` sez. 3):

```text
ConfigModalita        k_denso, k_bm25, tau, delta_k_tipo_atteso, delta_tau_tipo_atteso,
                      canali ("unione" | "denso" | "bm25"), tau_su_bm25 (default true),
                      verifica_query_ufficiali (true in "form", false in "domanda")
CONFIG                {Modalita.FORM: ConfigModalita, Modalita.DOMANDA: ConfigModalita}
ConfigRicerca         percorso_famiglie, tipi_documento (A32), decimali_coseno
ConfigInput           coordinata_min, coordinata_max, tolleranza_riquadro, numero_pagina_max
ConfigChunking        max_token, min_token, fattore_token, fasce alta/bassa, intestazioni ripetute,
                      spazio verticale, indice, titoli, etichette, tabelle, min_quota_etichette...
ConfigTokenizzazione  percorso_stopword, lingua_stemmer, testo_sostitutivo_tipi, parametri di
                      telefoni (A31), IBAN e importi
ConfigBM25            k1, b, delta
ConfigEmbedding       modello, revisione, batch_size, tipo_dati, prompt_query, prompt_passaggi, dispositivo
ConfigArchivio        cartella, versione_formato, ttl_minuti (30), grazia_secondi, tentativi_lettura,
                      tentativi_sostituzione, attesa_tentativo_secondi
ConfigIndice          input, chunking, tokenizzazione, bm25, embedding, archivio
```

**Indice salvato** (aggiornato in Fase 4: dettagli in `core/storage.py`): `meta.json` (`caseID`,
versione formato, modello, dimensione, `creato_il`), `accesso.json` (ultima ricerca, legata alla versione),
`chunks.jsonl`,
`embeddings.npy`, `tokens.jsonl`. BM25 viene ricostruito dai token al caricamento, così non serve
`pickle`, che sarebbe rischioso su uno storage remoto. Ogni salvataggio scrive una versione nuova e
per ultimo un manifest che la rende attiva. Questo garantisce l'atomicità anche su Blob. Se modello o
dimensione non corrispondono all'embedder, la ricerca fallisce con richiesta di reindicizzazione.

## 5. Punti ambigui

### Decisioni dell'utente (23/11/2026)

Queste decisioni prevalgono sulle proposte della sezione A.

| Punto | Decisione |
| --- | --- |
| A1 | Tau resta applicata anche ai candidati BM25. In Fase 7 si misura la variante "BM25 esente da tau" |
| A2 | Un chunk è candidato BM25 solo se contiene almeno un token della query, filtro applicato prima del top-k |
| A3 | Un paragrafo singolo oltre il massimo si divide su confini di frase, con avviso |
| A4 | Tabelle, elenchi e coppie oltre il massimo restano interi, con avviso |
| A6 | Hosting e distribuzione su Azure: da discutere in Fase 6 |
| A7 | Famiglie, query ufficiali e tipi attesi: forniti dall'utente in Fase 5 |
| A8 | Tabelle riconosciute da righe alla stessa altezza, con colonne ripetute e celle brevi; test negativo sul testo a due colonne |
| Null OCR | Solo `documentType` può essere `null`; tutti gli altri campi sono sempre valorizzati |
| A5 (24/11/2026) | `[pag. N]` resta nel testo restituito ma non in quello indicizzato. I token di tipo servono solo a BM25; una query fatta solo di token di tipo usa per l'embedding un testo sostitutivo (`__data__` → "data") |
| A15 (24/11/2026) | 11 cifre isolate generano solo `__piva__`, non anche `__cf__` |
| A19 (24/11/2026) | Il testo breve senza punto finale subito sopra le caselle diventa la loro domanda, anche su più righe, entro `max_parole_domanda_breve` parole in tutto |
| A16 (24/11/2026) | Nessuna modifica: le regole attuali sull'indice restano |
| A17 (24/11/2026) | Nessuna modifica: ogni allegato è un PDF a parte |
| A20 (24/11/2026) | IBAN italiani: O, I e l lette dall'OCR nelle posizioni numeriche diventano cifre; fino a due spazi tra i blocchi |
| A21 (24/11/2026) | Senza € o euro è importo solo la forma completa `1.500,00` (punto per le migliaia, virgola per i decimali); `1.500`, `12,50` e `1500,00` solo con la valuta. Confermato dall'utente |
| A22 (24/11/2026) | Partita IVA lasciata com'è: 11 cifre senza controllo della cifra finale |
| A23 (24/11/2026) | Revisione del modello Granite fissata sul commit provato `44399559930365213510b1ee2eb15ded83374f0e`, per confrontare i miglioramenti a parità di modello |
| A9 (24/11/2026) | In "domanda" la preferenza per tipo documento vale solo se il nome del gruppo è una famiglia nota; altrimenti nessuna preferenza |
| A14 (24/11/2026) | In "domanda" le query generate da Copilot dalle domande degli utenti non vengono confrontate con quelle ufficiali e non producono avvisi; `query_ufficiali` resta booleano e vale `false` (query non verificate). Il modo di formare le query si indica all'agente con domande di esempio nelle sue istruzioni, fuori dal servizio |
| A25 (24/11/2026) | Il tipo di dati (float32 o bfloat16) non fa parte dell'identità del modello: gli indici restano compatibili tra i due formati. Meglio qualche caso ambiguo vicino a tau che indici rifiutati per il solo formato |
| A26 (24/11/2026) | Taratura in due tempi: in Fase 5 su un gold set sintetico, in Fase 7 sul gold set reale lanciato dall'utente (solo numeri aggregati) |
| A27 (25/11/2026) | Nuovi token di tipo `__telefono__` ed `__email__` (scheda Contacts), aggiunti al testo come gli altri; sostituti per l'embedding "telefono" ed "email". Priorità tra tipi sovrapposti: IBAN, CF, email, data, percentuale, importo, telefono con prefisso o etichetta, P.IVA, altro telefono (A28). Formati dei telefoni confermati dall'utente: fisso (inizia con 0, 6-11 cifre) o mobile (inizia con 3, 9-10 cifre); con prefisso +39/0039 o etichetta vicina basta il numero; senza, servono gruppi, almeno 8 cifre e almeno 3 cifre per gruppo dopo il primo; dopo etichette di riferimento ("n.", "prot.", "rif.", "p.iva"...) non è un telefono salvo prefisso. Dettagli in `core/telefono.py` Il riconoscimento dei telefoni è semplificato da A31. |
| A28 (25/11/2026) | Un numero con prefisso o etichetta di telefono vince sulla P.IVA ("+39 06123456789", "tel. 03312345678" danno `__telefono__`); senza indizi 11 cifre restano `__piva__`. Precisazione dopo la revisione: l'etichetta deve essere diretta, senza altri numeri in mezzo ("tel. 02 1234567 01234567890": telefono e P.IVA) Il riconoscimento dei telefoni è semplificato da A31. |
| A30 | Sostituita da A31 (25/11/2026). Era: senza prefisso né etichetta, sequenze divise solo se ogni parte è un telefono inequivocabile |
| A29 (25/11/2026) | Numeri verdi e speciali (800, 848...) ed esteri esclusi dal token telefono: sono più spesso il centralino che il recapito del referente. Nel codice non c'è una regola dedicata a 800/848: sono esclusi perché un numero italiano deve iniziare con 0 (fisso) o 3 (mobile) |
| A31 (25/11/2026) | Telefoni semplificati: nelle pratiche i telefoni hanno sempre il +39 e l'OCR conserva il "+". È telefono solo con un indizio: prefisso +39/0039 oppure un'etichetta di telefono come ultima parola prima del numero, sulla stessa riga (misura di sicurezza). Senza indizio mai telefono. Più numeri dopo un indizio si dividono solo se ogni parte è valida e le parti coprono tutta la sequenza. Solo il primo numero dopo l'indizio vince sulla P.IVA (A28). Tolti il riconoscimento senza indizio, le etichette di riferimento e "tel. n." Confermato dall'utente: la divisione dopo un indizio resta (un mese/anno dopo il telefono, come "01/2025", non capita). |
| A32 (25/11/2026) | Preferenza per tipo di documento: `documentType` è il nome del file. Pulizia: minuscole, accenti tolti, punteggiatura in spazi, estensione tolta, prefisso dell'allegato all'inizio tolto ("All. F", "Allegato 3", "All F"), perché la lettera cambia da pratica a pratica. Un documento è del tipo atteso se il nome pulito contiene uno dei nomi di tipo della famiglia come sequenza di parole intere. Nessun nome di azienda in configurazione. `documentType` nullo: nessuna preferenza, il documento resta cercato (B22). Nomi di tipo e tipi attesi per famiglia in `docs/tipi_documento.md`. Da implementare in Fase 5 |
| A33 (25/11/2026) | Gold set sintetico per la Fase 5: 3 pratiche (normale; layout diversi negli stessi documenti; senza allegato di governance e con campi ASSENTE). Documenti di 10-20 pagine, variabili; allegati non usati dalle famiglie con testo verosimile breve (1-3 pagine) come distrattori. Tutto in italiano, documenti sul rischio con parole inglesi sporadiche. Un valore presente in più documenti ha una riga del gold per ogni punto; il campo è trovato se esce almeno uno di quei chunk. Inseriti i casi difficili delle schede e tutte le caratteristiche OCR della specifica sez. 4; pochi errori OCR mirati in alcuni documenti. Le domande di esempio delle schede diventano i casi "domanda". Generato da uno script Python deterministico in `eval/sintetico/` (JSON nel formato della specifica + gold CSV) |
| A7 (25/11/2026) | Chiusa: le 5 famiglie (corporate_parties, regulatory_criticality, cloud_data_location, contacts, contract_date_notice) con campi e query ufficiali delle schede in `docs/famiglie/` e tipi attesi in `docs/tipi_documento.md`; unite in `config/famiglie.json` all'inizio della Fase 5 |
| A24 (24/11/2026) | Taratura di tau, k e degli altri parametri di ricerca in Fase 5, non in Fase 7. Se il coseno non separa bene i chunk, si valutano altri metodi, da proporre all'utente prima di cambiare la decisione sul filtro |
| A18 (24/11/2026) | Una riga di al massimo `max_parole_titolo_breve` parole che non inizia come una frase resta titolo anche se il testo sotto prosegue in minuscolo |
| A10 | Non esistono invii parziali: ogni `POST /index` contiene l'intera pratica e sostituisce l'indice |
| A11 | Conservazione degli indici: 30 minuti dall'ultima ricerca (dalla creazione se non è mai stato cercato), parametro `ttl_minuti` in configurazione |
| A12 | Accesso con chiave API, mai endpoint anonimi; chiavi separate per flusso OCR e agente |

### A. Da decidere con l'utente

**A1. BM25 e soglia tau.** La decisione presa applica tau anche ai candidati BM25. Un chunk con la
parola esatta (per esempio un IBAN) ma coseno basso viene quindi scartato, e BM25 aggiunge risultati
solo se il loro coseno supera comunque tau. *Non la cambio.* Proposta: implementarla così e misurare
in Fase 7 quanti chunk giusti vengono persi, confrontando anche una variante "BM25 esente da tau".

**A2. Chunk BM25 senza termini della query.** BM25Plus assegna punteggio positivo anche a chunk che
non contengono il termine. Proposta: un chunk è candidato BM25 solo se contiene almeno un token della query.

**A3. Paragrafo singolo oltre il massimo.** La specifica divide "solo su confini di paragrafo", ma un
paragrafo può superare 500 token. Proposta: solo in questo caso dividere su confini di frase, con avviso.

**A4. Blocchi indivisibili oltre il massimo.** "Tenere sempre insieme" (tabelle, elenchi, coppie) può
scontrarsi con il massimo. Proposta: l'integrità vince, il chunk resta intero e genera un avviso. Il
modello può però troncare i testi lunghi: il limite reale di Granite va verificato in Fase 4.

**A5. Marcatori `[pag. N]` e token di tipo nella parte densa.** Proposta: `[pag. N]` resta nel testo
restituito ma non entra nel testo indicizzato, perché aggiungerebbe rumore. I token come `__data__`
vengono tolti dalla query prima dell'embedding e usati solo per BM25. Una query fatta **solo** di
token di tipo resterebbe senza vettore, ma tau richiede un coseno. Proposta: per l'embedding sostituirli
con un testo configurato (`__data__` → "data"), senza esentarli da tau. Le query vuote sono rifiutate.

**A6. Hosting e storage su Azure.** PyTorch e il modello sono pesanti, e l'embedding di 13-18
documenti su CPU può essere lento per una richiesta HTTP sincrona. Il filesystem di una Function
inoltre non è uno storage condiviso tra istanze, e Blob richiederebbe una dipendenza non ancora
approvata. Serve sapere se la Fase 6 è solo locale o va distribuita, e su quale piano Azure.
Proposta: Fase 6 eseguibile in locale, misurare il tempo in Fase 4 e poi decidere se `POST /index`
deve diventare asincrono.

**A7. Famiglie.** Servono entro la Fase 5: elenco, query ufficiali e tipi di documento attesi.
Servono anche i valori della preferenza per tipo. Proposta iniziale: per i tipi attesi `k` +1 e
`tau` -0,05, come parametri in CONFIG da tarare (tarati in Fase 5: k +1, tau -0,02).

**A8. Tabelle.** La specifica chiede di tenerle unite, ma non descrive come appaiono nell'OCR.
Proposta: più righe con `top` quasi uguale e `left` diversi formano una riga di tabella, ma solo se
gli allineamenti delle colonne si ripetono per più righe e le celle sono brevi. Così un testo a due
colonne non viene scambiato per tabella (con test negativo). Se l'OCR le restituisce diversamente,
serve una descrizione della struttura, **senza dati reali**.

**A9. Preferenza per tipo in modalità "domanda".** La specifica non distingue le modalità. Proposta:
applicarla se `gruppi[].nome` è una famiglia nota, altrimenti nessuna preferenza.

**A10. Contenuto di ogni `POST /index`.** Proposta: il payload contiene sempre l'intera pratica e
sostituisce l'indice in modo atomico. Se esistono invii parziali, serve l'aggiornamento per `documentID`,
altrimenti i documenti non reinviati sparirebbero dalla ricerca.

**A11. Conservazione degli indici.** Contengono il testo delle pratiche. Decisione: 30 minuti
dall'ultima ricerca riuscita, oppure dalla creazione se l'indice non è mai stato cercato. Ogni ricerca
aggiorna `ultima_ricerca`, quindi una pratica usata di continuo resta disponibile più a lungo.
Un indice scaduto non è più ricercabile e viene eliminato al primo accesso. `elimina_scaduti` copre gli
indici che nessuno riapre, e in Fase 6 va collegata a un'esecuzione periodica. L'orologio è iniettato,
così i test restano deterministici.

**A12. Accesso agli endpoint.** `POST /search` restituisce testo riservato. Proposta: mai endpoint
anonimi, come minimo chiavi separate per flusso OCR e agente. Serve sapere cosa supporta il vostro
ambiente Copilot Studio (chiave oppure Entra ID).

**A13. Campi `ASSENTE`.** Senza un estratto non si può stabilire automaticamente se un chunk è pertinente.
Proposta: riportare numero di chunk e coseno massimo, dichiarandoli come indicatori approssimati.

**A14. `query_ufficiali` in modalità "domanda".** Proposta: restare booleano, sempre `false` in
"domanda", per non cambiare il contratto con Copilot Studio.

**A15. Numeri di 11 cifre.** Il codice fiscale di una società può avere 11 cifre come la partita IVA.
Proposta: generare sia `__piva__` sia `__cf__`.

**A20. IBAN con errori OCR.** `IT6O X054 ...` (lettera O al posto dello zero) o con due spazi tra
i blocchi oggi non viene riconosciuto. Proposta: nella forma italiana leggere O come 0 e I/l come 1
nelle posizioni numeriche, e ammettere fino a due spazi tra i blocchi.

**A21. Importi senza valuta.** Oggi `2.000 mq`, `12.345 abitanti`, `ore 10,30`, `voto 7,50` danno
`__importo__`. Proposta: senza € o euro, riconoscere solo la forma con decimali `1.500,00`; `1.500`
e `12,50` solo con la valuta accanto.

**A22. Partita IVA.** Oggi 11 cifre qualsiasi danno `__piva__`, quindi anche telefoni e numeri di
pratica. Proposta: verificare la cifra di controllo della partita IVA (algoritmo pubblico, nessuna
dipendenza), così restano solo numeri plausibili.

**A16. Liste con puntini senza titolo INDICE.** `Canone....1`, `Spese....2`, `Bollo....3` oggi vengono
tolte come indice. Proposta: toglierle solo se i numeri non precedono la pagina in cui si trova il blocco.
Il caso nella prima pagina resta ambiguo.

**A17. Righe in testata con numero che segue la pagina.** `Allegato 1`, `Allegato 2`, `Allegato 3` in
cima a tre pagine oggi vengono tolte come intestazione. Proposta: proteggere Allegato, Sezione e Parte.

**A18. Titolo in minuscolo seguito da testo in minuscolo** (`1.1 Definizioni` / `le parti...`). Oggi
vince la frase: il titolo è `1.1` e nessuna parola viene persa. Proposta: considerare titolo la riga di
al massimo 3 parole che non inizia con articolo o pronome.

**A19. Domanda senza `?` prima delle caselle** (`Stato civile`, `[ ] Celibe`). Oggi domanda e caselle
possono finire in chunk diversi. Proposta: agganciare alle caselle la riga breve subito sopra, senza stacco.

### B. Scelte predefinite, salvo diversa indicazione

| # | Punto | Scelta proposta |
| --- | --- | --- |
| B1 | Fonte quando `pageText` e `lines` divergono | `lines`; se vuote si usa `pageText` senza coordinate, con avviso |
| B2 | `pageNumber` duplicato | si tiene la prima pagina, con avviso |
| B3 | `documentID` duplicato nella pratica | errore di input: renderebbe ambigui i `chunk_id` |
| B4 | Coerenza `pageText`/`lines` | confronto dopo normalizzazione di spazi e a capo; differenza = avviso |
| B5 | Ordine delle righe nella pagina | quello dell'OCR; riordinare per coordinate romperebbe le colonne |
| B6 | Intestazioni con una sola pagina | rimozione solo per pattern certi; la sola posizione non basta |
| B7 | Parole spezzate a fine riga (`contrat-` / `to`) | ricomposte se la riga dopo inizia in minuscolo |
| B8 | Abbreviazioni (`art.`, `Sig.`, `S.p.A.`) | elenco in configurazione: non chiudono il paragrafo |
| B9 | Titolo o voce di elenco numerata | titolo se breve, senza punteggiatura finale e coerente con la numerazione |
| B10 | Forma `Articolo N – Titolo` | riconosciuta: compare nell'esempio di output, non in sez. 4 |
| B11 | Ordine delle regole di chunk | prima documento ≤ max = chunk unico ("breve" = ≤ max); poi layout per sezione; poi divisione e unione |
| B12 | Sezione corta | unione con la successiva; se manca o si supera il max, con la precedente; se supera ancora, resta corta |
| B13 | `sezione` e `percorso` di un chunk unito | quelli della prima sezione del chunk |
| B14 | Conteggio token | stima deterministica da configurazione, sostituibile dal tokenizer del modello |
| B15 | Token di tipo | uno per occorrenza |
| B16 | Numeri ambigui | precedenza: date, percentuali, importi; "3,5%" dà solo `__percentuale__`; 11 cifre isolate solo `__piva__` (A15) |
| B17 | `coseno` in output | massimo tra le query che hanno selezionato il chunk |
| B18 | `trovato_da` | unione dei canali tra le query in cui il chunk ha superato tau |
| B19 | Ordinamento | chunk per `documentName`, `documentID`, `posizione`; top-k a parità per posizione; `gruppi`, `trovato_da` e `avvisi` in ordine stabile |
| B20 | Hash delle query | SHA-256 globale di JSON canonico; ignora l'ordine di gruppi e query, normalizza gli spazi; sottoinsieme, gruppo sconosciuto o nome duplicato = `false` con avviso specifico |
| B21 | Coordinate fuori da 0-1 | accettate con avviso; la riga resta, ma non viene usata per la posizione |
| B22 | `documentType` vuoto | nessuna preferenza, il documento resta sempre cercato |
| B23 | Pagina vuota o documento senza chunk | avviso; il documento resta nella pratica e la ricerca lo salta senza errori |
| B24 | Pratica inesistente in ricerca | errore esplicito (HTTP 404) |
| B25 | `caseID` usato come chiave di storage | codificato, per impedire percorsi fuori dalla cartella |
| B26 | Radice del `percorso` | `documentType` se presente, altrimenti `documentName`; `sezione` vuota se il chunk non ha titolo |
| B27 | Confronto dell'estratto | normalizza spazi, a capo, sillabazione e `[pag. N]`; vale solo su pratica, documento e famiglia giusti; un estratto a cavallo di due chunk non conta |
| B28 | Determinismo | garantito a parità di modello e ambiente; ordinamenti stabili |
| B29 | Log ed errori | solo identificativi e conteggi; errori pydantic sanificati, mai valori dell'input |
| B30 | Corrispondenze del gold | `set_id` = `caseID`, `file` = `documentName`, `famiglia` = nome del gruppo |
| B31 | Rotte Azure | `routePrefix` vuoto, per esporre `/index` e `/search` come da specifica |

## 6. Piano delle fasi

| Fase | Consegna | Criterio di chiusura |
| --- | --- | --- |
| 1 Input | `schemi.py`, `input.py`, ambiente di test | tutti gli avvisi e gli errori coperti da test |
| 2 Chunking | `core/chunking/`, una fixture per ogni caso | ogni funzione nuova e ogni punto della sez. 5 della specifica hanno un test |
| 3 Tokenizzazione | `tokenizzazione.py`, `bm25.py`, stopword | ogni funzione nuova ha un test; test su ogni token di tipo e sui falsi positivi |
| 4 Indice | embedder, indice, storage, `.gitignore` di `data/indici/` | salvataggio e ricaricamento danno risultati identici; modello diverso = errore |
| 5 Ricerca | `ricerca.py`, `famiglie.py` | test su tau, preferenza, deduplica, ordine, hash, modalità non valida |
| 6 API | `function_app.py`, `api/handlers.py` | test degli handler senza logica di dominio |
| 7 Valutazione | `eval/` | report solo aggregato, verificato su fixture sintetiche |
| 8 CLI e README | `cli.py`, `README.md` | flusso completo eseguibile su dati sintetici |

Ogni fase si chiude con: test eseguiti, revisore a contesto pulito, correzioni, aggiornamento di
`docs/stato.md`, riepilogo con domande aperte, stop.

La valutazione sul gold set reale la lancia l'utente: Claude non legge né il gold reale né i suoi
documenti, e lavora solo sul report aggregato che l'utente decide di condividere.
