# Specifica: RAG per compilazione form da pratiche

## 1. Obiettivo
Un agente Copilot Studio compila un form a partire da una pratica (13–18 PDF in italiano,
~10 pagine ciascuno). Oggi un classificatore LLM legge tutte le pagine (≈570 crediti per pratica).
Questo servizio lo sostituisce: indicizza i documenti della pratica e, per ogni famiglia di campi
del form, restituisce solo i passaggi pertinenti. L'estrazione dei valori la fa l'agente.
Il servizio non usa LLM.

## 2. Flusso
1. Il flusso OCR (AI Builder) produce il JSON della pratica (sez. 3) e chiama POST /index.
   Il testo completo NON passa mai dall'agente.
2. L'agente riceve l'index_id (= caseId).
3. L'agente chiama POST /search UNA volta con tutte le famiglie (modalità "form"),
   oppure con le query di una domanda dell'utente (modalità "domanda").
4. L'agente legge i chunk restituiti e risponde.

## 3. Input (POST /index)
```json
{
  "caseId": "string",
  "documents": [{
    "documentId": "string, stabile tra un caricamento e l'altro",
    "documentName": "string",
    "documentType": "string, può essere vuota",
    "pageCount": 0,
    "pages": [{
      "pageNumber": 1,
      "pageText": "righe unite con \n",
      "lines": [{ "text": "string", "top": 0.0, "left": 0.0, "width": 0.0, "height": 0.0 }]
    }]
  }]
}
```
- Coordinate normalizzate 0–1 rispetto alla pagina.
- Caselle già normalizzate: ☒ → [X], ☐ → [ ].
- Validare: pageCount coerente con le pagine presenti; pageText coerente con lines;
  in caso di incoerenza segnalare nell'output, non fallire.

## 4. Caratteristiche dei documenti (da OCR reale)
- Ogni riga di `lines` è una riga VISIVA del PDF, non un paragrafo. Non ci sono righe vuote tra paragrafi.
  Esistono righe con una sola parola (colonne strette).
- Intestazioni ripetute in cima alle pagine (es. nome della banca); piè di pagina "Pagina N di M";
  numeri di pagina isolati a fine pagina.
- Pagine di INDICE: righe "19. DURATA E RECESSO..........23" (puntini + numero di pagina).
- Titoli numerati spesso su DUE righe: "1." su una riga, il titolo sulla riga dopo.
  Altre forme: "10. LOCALI", sottosezioni "4.2 ...". Titoli in maiuscolo o in minuscolo.
- Moduli etichetta-valore: riga in MAIUSCOLO (es. "CONTRAENTE") seguita da riga che inizia con ":"
  e contiene il valore. Le righe maiuscole qui NON sono titoli.
- Documenti di una sola pagina (es. dichiarazioni).
- Lingua: italiano.

## 5. Chunking
1. Ordinare le pagine, rimuovere intestazioni/piè di pagina (posizione: fascia alta/bassa della pagina;
   ripetizione tra pagine con cifre normalizzate; "Pagina N di M"; numeri isolati).
2. Escludere i blocchi di indice dall'indicizzazione.
3. Ricostruire i paragrafi unendo le righe: nuovo paragrafo se lo spazio verticale supera
   la norma, oppure se la riga precedente termina con . ; : ? e la successiva inizia con maiuscola/numero,
   oppure se la riga è un titolo, una voce di elenco, una casella, un'etichetta.
   Il flusso è continuo tra pagine (un paragrafo può attraversare il cambio pagina).
4. Riconoscere i titoli e costruire il percorso gerarchico (documento › sezione › sottosezione).
5. Tenere sempre insieme: etichetta e valore; frase introduttiva ed elenco; domanda e caselle; tabelle.
6. Unità di chunk:
   - testo a clausole: la sottosezione;
   - modulo etichetta-valore: il documento intero se breve, altrimenti gruppi di coppie
     (nel codice è l'effetto delle regole generali: coppie indivisibili e divisione sui confini dei blocchi).
7. Dimensioni (configurabili): max ~500 token, divisione solo su confini di paragrafo,
   overlap di un paragrafo solo in caso di divisione; min ~80 token, altrimenti unione con la sezione successiva;
   documento sotto il max = chunk unico.
8. Inserire "[pag. N]" nel testo nel punto in cui cambia pagina.
9. Testo indicizzato = percorso dei titoli + testo del chunk.

Metadati per chunk: caseId, documentId, documentName, documentType, chunk_id, posizione
(indice nel documento), pageIds, pagine [inizio, fine], sezione, percorso, parte ("1/2" se diviso).

## 6. Tokenizzazione (per BM25)
- minuscole; stemmer italiano (snowballstemmer); stopword italiane da file nel repo.
- Token di tipo AGGIUNTI al testo (non lo sostituiscono):
  __data__ (gg/mm/aaaa, gg.mm.aaaa, gg-mm-aaaa, "1 gennaio 2027", "1° gennaio 2027"),
  __importo__ (€, euro, numeri tipo 1.500,00), __cf__ (codice fiscale), __piva__ (11 cifre),
  __iban__, __percentuale__.
  Aggiunti su decisione dell'utente (25/11/2026, scheda Contacts): __telefono__, __email__
  (formati in `docs/piano.md`, decisione A27).
- Le query possono contenere i token di tipo (es. "__data__" nella famiglia "durata").

## 7. Indice
- Embedding: interfaccia sostituibile; default ibm-granite/granite-embedding-311m-multilingual-r2;
  vettori normalizzati; similarità coseno.
- BM25Plus (rank_bm25), un indice per documento.
- Indice per caseId, salvabile e ricaricabile tramite un'interfaccia di storage
  (locale ora, Azure Blob in futuro). Salvare il nome del modello di embedding usato.

## 8. Ricerca (POST /search)
Input:
```json
{
  "index_id": "caseId",
  "modalita": "form | domanda",
  "gruppi": [{ "nome": "durata", "query": ["...", "..."] }]
}
```
Algoritmo, per ogni gruppo, per ogni query, per ogni documento:
1. top-k densi (coseno) e top-k BM25 del documento;
2. unione dei candidati;
3. un candidato passa se coseno ≥ tau;
4. preferenza per tipo documento: soglia/k diversi per i tipi attesi del gruppo (MAI esclusione).
Poi: unione su query e gruppi, deduplicazione per chunk (ogni chunk una volta,
con l'elenco dei gruppi che l'hanno selezionato), ordinamento per documento e posizione.

Parametri in CONFIG per modalità:
```python
CONFIG = {
  "form":    {"k_denso": 3, "k_bm25": 3, "tau": 0.87, "delta_k_tipo_atteso": 1, "delta_tau_tipo_atteso": 0.02},
  "domanda": {"k_denso": 2, "k_bm25": 2, "tau": 0.80, "delta_k_tipo_atteso": 1, "delta_tau_tipo_atteso": 0.02},
}
```
Valori tarati in Fase 5 sul gold set sintetico (`docs/taratura.md`), da ritarare in Fase 7 sui
documenti reali. I valori di partenza erano tau 0,45 e 0,35.
Modalità non valida → errore esplicito.
In modalità "form": confrontare l'hash delle query con quello delle query ufficiali;
se diverso, segnalarlo nell'output (non bloccare).

## 9. Output (POST /search)
```json
{
  "index_id": "string",
  "modalita": "form",
  "query_ufficiali": true,
  "avvisi": [],
  "chunk": [{
    "chunk_id": "string",
    "documentName": "string",
    "pageIds": ["DOC1_P3"],
    "pagine": [3, 4],
    "sezione": "4.2 Termini di preavviso",
    "percorso": "Contratto › Articolo 4 – Durata e recesso › 4.2 Termini di preavviso",
    "gruppi": ["durata"],
    "trovato_da": ["denso", "bm25"],
    "coseno": 0.61,
    "testo": "..."
  }]
}
```
Nessun tetto di token. Output deterministico.

## 10. Valutazione
Gold set CSV: set_id, famiglia, campo, valore, file, pagina, estratto (frase esatta; ASSENTE se il campo manca).
Metriche: recall per famiglia e per documento (estratto contenuto in un chunk restituito),
distribuzione dei coseni dei chunk giusti e sbagliati per tarare tau, token restituiti per famiglia,
confronto varianti (solo denso / solo BM25 / unione), campi ASSENTE (non devono produrre chunk pertinenti).
Output della valutazione solo aggregato, senza testo dei documenti.

## 11. Fuori ambito
- Estrazione dei valori (la fa l'agente).
- OCR (lo fa AI Builder).
- Reranker, segmentazione semantica: possibili estensioni future.

## 12. Punti aperti
- Valori di k, tau e soglie di posizione: da tarare sul gold set.
- Elenco delle famiglie, query ufficiali e tipi di documento attesi per famiglia: forniti dall'utente.
- Durata di conservazione degli indici su Azure.
