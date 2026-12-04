# Progetto: RAG per compilazione form da pratiche

## Riservatezza dei dati (regola assoluta)
- NON leggere, aprire, stampare o analizzare file in `data/real/` o qualsiasi documento di pratiche reali.
- Usa SOLO dati sintetici in `tests/fixtures/`. Se servono esempi nuovi, inventali tu
  imitando la struttura descritta in `docs/specifica.md`.
- Non inserire mai nomi reali di aziende, persone, codici fiscali, IBAN nei test o nel codice.
- `data/real/` è in `.gitignore`.

## Decisioni già prese (non cambiarle senza chiedere)
- Ricerca: ciclo su tutti i documenti della pratica, top-k denso + top-k BM25 per documento,
  unione, filtro con soglia tau sul coseno.
- BM25: BM25Plus (rank_bm25), un indice per documento.
- Similarità: coseno su vettori normalizzati.
- Tipo di documento: preferenza (soglia/k), MAI esclusione.
- Configurazioni per modalità ("form", "domanda") in un dizionario CONFIG, non if/else sparsi.
- Una sola chiamata di ricerca per tutte le famiglie; output deduplicato per chunk.
- Lingua dei documenti: italiano.
- Filtro tau anche sui candidati BM25 (decisione A1). Il flag `tau_su_bm25` è True: tau vale anche per BM25; l'esenzione dal filtro per i candidati BM25 è disattivata.
- Modello di embedding: `ibm-granite/granite-embedding-311m-multilingual-r2`, fissato alla revisione
  `44399559930365213510b1ee2eb15ded83374f0e` (A23). Le altre decisioni sono in `docs/piano.md`.
Se pensi che una decisione sia sbagliata, spiegalo e chiedi: non cambiarla di tua iniziativa.

## Architettura
- `core/`: logica pura (input, chunking, tokenizzazione, indice, ricerca). Nessuna dipendenza da Azure.
- `api/`: adattatore HTTP (Azure Functions), sottile, chiama solo `core/`. Non ancora creata: è la Fase 6.
- `eval/`: valutazione su gold set.
- Il modello di embedding è dietro un'interfaccia: deve essere sostituibile e falsificabile nei test.

## Repository e Git
- La cartella di questo progetto è un repository git a sé, separato da `C:/Users/table/Desktop/python`.
- Remote `origin`: `https://github.com/cupsyyummy/ragbank.git`, branch `main`.
- Commit e push solo su richiesta esplicita dell'utente.

## Ambiente e test
- Test: `pytest` dal `.venv`.
- Eval con il modello Granite: impostare `HF_HUB_OFFLINE=1`, altrimenti Hugging Face controlla la
  cache online e stampa l'avviso "unauthenticated requests".

## Stile e qualità
- Python 3.11+, type hints ovunque, dataclass o pydantic per gli schemi.
- Funzioni piccole e testabili; nessuna logica nell'API.
- Tutti i parametri numerici (k, tau, dimensioni chunk, soglie di posizione) in configurazione, non nel codice.
- Determinismo: stesso input → stesso output (ordinamenti stabili, nessuna casualità).
- Ogni nuova funzione di chunking o tokenizzazione ha almeno un test in `tests/`.
- I test non scaricano modelli: usano un embedder finto.
- Commenti e docstring in italiano.

## Modo di lavorare
- Procedi per fasi; alla fine di ogni fase: riepilogo, test eseguiti, domande aperte. Poi fermati.
- Prima di dipendenze nuove, chiedi. Dipendenze già approvate: numpy, rank_bm25,
  sentence-transformers, snowballstemmer, pydantic, pytest, azure-functions.
- A fine fase: lancia un sub-agent revisore (contesto pulito) che confronta il codice
  con docs/specifica.md e CLAUDE.md; correggi i problemi; aggiorna docs/stato.md; fermati.
- Se in chat decidiamo modifiche sostanziali a una fase, in corso o già chiusa (comportamento,
  schemi, interfacce o decisioni; non refusi o formulazioni): dopo averle applicate, lancia un
  sub-agent revisore (contesto pulito) che ricontrolli tutta la fase e ciò che ne dipende rispetto a
  docs/specifica.md e CLAUDE.md; correggi i problemi; riesegui i test; aggiorna docs/stato.md.
