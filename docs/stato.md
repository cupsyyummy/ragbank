# Stato del progetto

## Fase corrente
**Fase 5 (Ricerca): completata, in attesa di conferma.** La Fase 6 non è iniziata.

## Agente FEI (thread separato, 14/12/2026)
Prima versione cloud in `fei_agent/` (vedi `docs/fei_agent.md`): lettura PDF/Word, ricerca classica,
un agente per campo, revisore deterministico, valutazione e script locale per contratti reali.
Test: `tests/test_fei_*.py`. 14/12 pomeriggio: aggiunto il recupero agentico opzionale (`fei_agent/agentico.py`). Aggiunta la bozza Word con fonte, sicurezza e revisione per campo (`bozza_word.py`). Aggiunte le famiglie regulatory_criticality (9 campi) e contacts (5 campi S21). Aggiunti la guida alla creazione del caso (`guida.py`, `cli_guida.py`) e lo script di taratura di tau sui sintetici (`eval/taratura_fei.py`, da eseguire in locale con Granite). Il test `tests/test_valutazione.py::test_file_generati_aggiornati` falliva
già prima di questa modifica (fixture generati diversi su Linux).
15/12 (fase 2): 84 campi del modulo BCE ufficiale (prima e seconda metà): parti, date e preavvisi, clausole, valutazioni
interne (sempre "non trovato"), cinque valutazioni separate; campi non nei contratti senza ricerca né modello; formati del modulo
in codice (`formati.py`); campo 21 riscritto; chiamate raggruppate per famiglia (circa 12 per caso); testo ufficiale del modulo
nella bozza Word. Wiki avviato in `docs/` (vedi `docs/index.md`). Revisore a contesto pulito eseguito due volte; problemi corretti.
Da fare: codici ufficiali dei campi, chat per caso e bot Teams (fase 3 dell'agente).

Revisione a contesto pulito fatta: corretti nomi di file/cartelle nell'output dello script reale, paesi
sconosciuti nel confronto, "no" senza affermazione esplicita, errori del modello per campo, token di
ragionamento, alternative duplicate, parametri in config. Correzioni non ri-riviste.

## Fatto
### Fase 0
- Piano in `docs/piano.md`: struttura, moduli, interfacce, schemi e punti ambigui.

### Fase 1
- `core/schemi.py`, `core/input.py`, `core/config.py`: schemi, validazione, normalizzazione.

### Fase 2
- `core/chunking/`: pulizia di intestazioni e piè di pagina, esclusione dell'indice, classificazione
  delle righe, paragrafi, titoli e percorso, layout, dimensioni, composizione dei chunk.
- Decisioni applicate: A18 (titolo breve), A19 esteso (domanda breve sopra le caselle), parole di
  inizio clausola in `parole_inizio_frase`.
- Revisioni: quattro giri, più una verifica mirata delle ultime correzioni. Tutti i problemi trovati
  sono corretti con test. L'ultima correzione (articoli maiuscoli sillabati) non ha avuto un'ulteriore
  revisione.

### Fase 3
- `core/tokenizzazione.py`: minuscole, apostrofi uniformati, stopword da file, stemmer Snowball
  italiano, token di tipo aggiunti in coda (uno per occorrenza, priorità aggiornata con A27-A28:
  IBAN > CF > email > data > percentuale > importo > primo telefono con indizio > P.IVA > altri
  telefoni), token di tipo espliciti nelle query, testo per l'embedding (A5).
- `core/bm25.py`: `IndiceBM25`, un indice BM25Plus per documento; filtro sui termini prima del top-k
  (A2), parità risolte per posizione, documenti vuoti gestiti.
- `core/risorse/stopword_it.txt`: lista scritta per il progetto. "non", "né" e "più" restano token.
- Dipendenze installate nel `.venv` e dichiarate in `requirements.txt`: numpy, rank-bm25,
  snowballstemmer (tutte approvate).
- Revisione di fine fase: 1 difetto grave (falsi IBAN su circa il 18% dei codici seguiti da testo) e
  difetti minori (migliaia separate da spazio, P.IVA con etichetta attaccata, date con spazi OCR,
  token di tipo in maiuscolo, query con sola punteggiatura, tempo quadratico, configurazione non
  hashable, stopword incoerenti). Tutti corretti con test; il riconoscimento IBAN è stato riscritto
  (paesi noti, lunghezza esatta per paese).
- 24/11/2026: applicate A20 (IBAN italiani con errori OCR, fino a due separatori) e A21 (importi
  senza valuta solo nella forma `1.500,00`).
- Revisione dopo A20 e A21: 1 difetto grave (importo perso dopo una data: "31/12/2025 euro 500"),
  tempo esplosivo su lunghe sequenze di gruppi di cifre, IBAN a campi o a caselle non riconosciuti,
  regole IBAN scritte fisse nel codice, varianti di importo ("€: 1.500", "500euro"), date false
  ("versione 1.2.10"), IBAN attaccato all'etichetta. Tutti corretti con test. Queste correzioni non
  hanno avuto un'ulteriore revisione.

- 25/11/2026: aggiunti `__telefono__` ed `__email__` (A27), con `core/telefono.py` e
  `tests/test_telefono.py`. La revisione della modifica ha trovato falsi positivi gravi sui telefoni
  (orari, mese/anno, colonne di tabella, codici lunghi spezzati) e telefoni persi (due di seguito,
  parentesi, spazi speciali): riconoscimento riscritto e tutti i casi segnalati coperti da test.
  L'email era già a posto.
- 25/11/2026: applicate A27-A29 (formati confermati, telefono con indizio vince sulla P.IVA, esteri e
  numeri verdi esclusi). Seconda revisione dei telefoni: risolti i problemi della prima; corretti
  esteri con etichetta, etichetta che valeva oltre un altro numero (P.IVA persa), etichette di
  riferimento oltre il proprio numero o l'a capo, "tel. n.", ABI/CAB, etichette composte
  ("tel./fax"), telefoni fusi con date o importi vicini, spazio stretto non separabile; corretta
  anche l'espressione degli importi, che assorbiva l'inizio di un telefono. Tutti i casi coperti da
  test. Queste correzioni non hanno avuto un'ulteriore revisione.
- 25/11/2026: applicata A30 (sequenze senza etichetta divise solo se ogni parte è un telefono
  inequivocabile e le parti coprono tutta la sequenza). Terza revisione dei telefoni: corretti due
  telefoni con indizio fusi in un fisso di 11 cifre ("Tel 02 1234567 02 7654321"), etichetta non
  diretta che ritagliava telefoni da codici lunghi (ora le parti devono coprire tutta la sequenza),
  numero/anno ("Delibera 0456/2023", anni in `anni_numero_anno`), "0000 0000" senza indizio
  (`inizio_vietato_senza_indizio`), telefono seguito da "euro" letto come importo, numeri d'elenco
  "1)" che bloccavano il telefono dopo; etichette "delibera", "determina", "atto", "pos." aggiunte
  ai riferimenti; espressioni precompilate. I test a tempo fisso, instabili sotto carico, sono
  diventati test di crescita lineare. Queste correzioni non hanno avuto un'ulteriore revisione.
- 25/11/2026: **A31, telefoni semplificati** (sostituisce A30 e la parte di A27-A28 sul
  riconoscimento senza indizio). È telefono solo con il prefisso +39/0039 o con un'etichetta di
  telefono come ultima parola prima del numero, sulla stessa riga. Tolti il riconoscimento senza
  indizio, le etichette di riferimento, "tel. n." e sette campi di configurazione; `core/telefono.py`
  da circa 340 a 230 righe. Revisione: regole rispettate e tempi lineari; corretti prefisso
  internazionale in mezzo alla sequenza ("... 0039 333 1234567", "... 0041 22..."), parole di sola
  punteggiatura dopo l'etichetta ("Tel. | 02 ...", cella di tabella), "+39(0)2...", "+39 ...,+39 ...",
  ricerca dell'a capo quadratica su testi senza a capo, commenti rimasti dalla vecchia logica.
  Tutti i casi coperti da test. Queste correzioni non hanno avuto un'ulteriore revisione.
- Limiti noti dei telefoni:
  - senza prefisso né etichetta adiacente non c'è telefono: "Tel. ufficio 02 ...", "Tel. n. 02 ...",
    etichetta su una riga e numero sulla successiva (coppie del layout modulo), colonna di tabella
    con l'intestazione "Telefono" in alto;
  - "+39 02-12-1234" dà una data (la data ha priorità); "+39 - 333 1234567" non dà telefono;
  - una data ISO subito prima di un numero con etichetta lo blocca; "€ 50 3 rate" non dà importo.
  - dopo un indizio, un mese/anno che segue ("Tel. 02 1234567 01/2025") diventa un secondo
    telefono: secondo l'utente non succede mai, divisione tenuta (25/11/2026).
- 25/11/2026: scheda Contacts allineata ad A31 (telefoni sempre con +39 negli esempi e nel formato,
  nota sul prefisso nella sezione 5, domanda aperta sui token chiusa).

### Fase 4
- `core/embedding.py`: interfaccia `Embedder`, normalizzazione robusta dei vettori, adattatore
  sentence-transformers (importato solo lì; revisione del modello opzionale e salvata nel nome).
- `core/indice.py`: `IndicePratica`, `costruisci_indice`, `indicizza_pratica` (operazione completa
  di POST /index), controllo del modello incompatibile, BM25 per documento.
- `core/storage.py`: `ArchivioIndici` e `ArchivioLocale`: versioni ordinate nel tempo, manifest
  con sostituzione atomica, letture che riprovano se la versione sparisce, scadenza a 30 minuti
  dall'ultima ricerca legata alla versione, cancellazione per scadenza solo se il manifest non è
  cambiato, grazia per i salvataggi in corso, metadati validati, nessun pickle.
- `tests/embedder_finto.py`: embedder deterministico; nessun modello scaricato nei test.
- `data/indici/` aggiunta al `.gitignore`; `sentence-transformers` dichiarato in `requirements.txt`
  (installato poi con la prova reale del 24/11/2026; i test non lo usano).
- Scheda del modello Granite: 32.768 token massimi, 768 dimensioni, nessun prefisso, Apache 2.0.
- Revisione di fine fase: 4 problemi medi (salvataggi sovrapposti, lettore che mescola versioni,
  scadenza che cancella un indice appena riscritto, metadati danneggiati che bloccano la pulizia) e
  7 minori. Tutti corretti con test che simulano le sovrapposizioni. Le correzioni non hanno avuto
  un'ulteriore revisione.

### Prova reale del modello (24/11/2026)
- Installati nel `.venv` sentence-transformers 6.3.0, torch 2.15.0, transformers 5.24.0. Modello
  Granite scaricato nella cache di Hugging Face (circa 630 MB), revisione
  `44399559930365213510b1ee2eb15ded83374f0e`.
- Pratica interamente sintetica: 15 documenti da 10 pagine, 120 chunk, 9.240 parole.
- Vettori di dimensione 768 e norma 1. Su 5 domande, la sezione giusta è al primo posto in 5.
- Tempi su questo PC (CPU, 4 thread): 120 chunk in 37 s con l'adattatore del progetto in float32;
  in bfloat16, il formato salvato nel modello, 142 s. Aggiunto `ConfigEmbedding.tipo_dati`, con
  float32 come predefinito.
- Prefisso "query: " provato: peggiora molto (coseno migliore da 0,92 a 0,48). Confermato: nessun
  prefisso.
- **Coseni compressi:** il chunk migliore ha coseno 0,84-0,92, ma la mediana di tutti i chunk è
  0,82-0,88. La tau provvisoria della specifica (0,45 in "form") lascerebbe passare quasi tutto.
  Va tarata sul gold set in Fase 7; il dato è parziale perché la pratica di prova ripete pochi
  argomenti.

- 24/11/2026: revisione del modello fissata (A23) e float32 predefinito. Revisione delle modifiche:
  a posto con l'API reale (caricamento offline dalla revisione, 768 dimensioni, vettori identici tra
  due caricamenti). Corretti: i test dell'adattatore dipendevano da PyTorch installato (ora usano un
  modulo finto e passano anche senza), tipi di dati non decimali e revisioni non commit ("main")
  rifiutati subito. Indici salvati prima del 24/11 risultano incompatibili: è voluto (A23).

### Fase 5
- `config/famiglie.json`: le 5 schede unite (39 query ufficiali) con i nomi di tipo di
  `docs/tipi_documento.md`.
- `core/config.py`: `CONFIG` per modalità ("form", "domanda") con k, tau, preferenza per tipo
  (`delta_k_tipo_atteso`, `delta_tau_tipo_atteso`), canali (unione, solo denso, solo BM25) e
  `tau_su_bm25` (A1); `ConfigTipiDocumento` per A32.
- `core/famiglie.py`: catalogo con validazione del file, hash canonico delle query (B20) e avvisi
  specifici (query non ufficiali, gruppo sconosciuto o duplicato, famiglie mancanti, query diverse),
  pulizia e confronto di `documentType` (A32).
- `core/ricerca.py`: `analizza_richiesta` (errori senza valori, modalità non valida, query vuote),
  `trova_candidati` (top-k densi e BM25 per documento, unione, tau, preferenza per tipo solo per
  famiglie note, A9), `componi_risultato` (deduplica, gruppi, canali, coseno massimo, ordine B19),
  `cerca` (registra la ricerca dopo il controllo di compatibilità del modello e prima del lavoro lungo; "domanda" mai ufficiale, A14).
- `core/schemi.py`: richiesta e risposta della ricerca.
- `eval/`: gold e casi "domanda" in CSV, metriche aggregate (B27), valutazione di "form" e
  "domanda", taratura a griglia con il modello vero e cache degli indici.
- `eval/sintetico/`: generatore deterministico (A33). `tests/fixtures/sintetico/`: 3 pratiche (77,
  73 e 68 pagine; 17, 17 e 15 documenti), `gold.csv` (174 righe, 34 ASSENTE), `domande.csv`.
  Ogni estratto sta in un solo chunk; nessun avviso di input; intestazioni, piè di pagina e indice
  tolti dal chunking. Casi "domanda": tutte le domande di esempio delle schede tranne quella sui
  sub-responsabili (contesto, non campo).
- Taratura con Granite (`docs/taratura.md`): coseni compressi, giusti ~0,89 e sbagliati ~0,85 in
  "form". `CONFIG`: "form" k 3+3, tau 0,87, tipo atteso k +1 e tau -0,02 (recall 100%, 76 chunk
  per pratica contro ~150 senza filtro); "domanda" k 2+2, tau 0,80 (recall 97%, contacts 83%, 25 chunk; verificato dopo la revisione). Il gold
  sintetico è ottimista: da ritarare in Fase 7.
- Revisione di fine fase: algoritmo, preferenza per tipo, B20, A14, generatore e valutazione
  conformi. Corretti: variante "BM25 esente da tau" che dipendeva da k_denso (medio); ramo per
  modalità in `cerca` sostituito da `verifica_query_ufficiali` in `ConfigModalita`; `ConfigModalita`
  rifiuta k e preferenze negative; firme del piano aggiornate; 3 domande di esempio di Contacts
  aggiunte ai casi "domanda"; autorità di vigilanza del generatore resa fittizia; test unitari delle
  metriche e test "un estratto in un solo chunk" reso stretto. Queste correzioni non hanno avuto
  un'ulteriore revisione.
- Documentazione tecnica (25/11/2026): `docs/documentazione_tecnica.md`, scritta da un sub-agente
  leggendo il codice, con le risposte dell'utente ai punti dubbi. Le 14 incongruenze trovate sono
  corrette (elenco nella sua sez. 10): in `cerca` il controllo del modello ora precede la
  registrazione della ricerca, così una ricerca rifiutata non sposta la scadenza (nuovo test);
  default di `delta_tau_tipo_atteso` portato a 0,02 come in `CONFIG`; docstring di `telefono.py` e
  `storage.py`; piano (versioni, struttura, firme, chiavi), specifica (sez. 5.6 e 8), Fase 3 e 4 di
  questo file, `MODELLO.md` allineati al codice. Revisore a contesto pulito: modifica a `cerca`
  corretta; residui del piano (firme, `ConfigBM25`, `meta.json`) e un nome di fornitore negli
  esempi corretti.
- Fornitori inventati del generatore sintetico e della scheda Corporate Parties rinominati con nomi
  palesemente fittizi (es. "Servizi Digitali Esempio S.r.l."), per non rischiare ragioni sociali
  esistenti; dati rigenerati. Verifica con Granite: recall invariata ("form" 100%, "domanda"
  97,3%), "form" 79 chunk per pratica invece di 76 (`docs/taratura.md`).

## Test
`.venv/Scripts/python.exe -m pytest -q`: **768 passati**, 0 falliti. I test dell'embedding passano
anche con PyTorch bloccato.

## Limiti noti
- Il chunking è euristico e provato solo su dati sintetici; la qualità sui documenti OCR reali va
  misurata con il gold set in Fase 7.
- Il conteggio dei token del chunking è una stima (parole per 1,3), non il tokenizer del modello.
- IBAN: riconosciuti solo i paesi in `lunghezze_iban`; non riconosciuti se divisi tra celle di
  tabella (" | "); un IBAN troncato seguito da lettere maiuscole può essere completato da quelle.
- Date in formato ISO (`2025-03-01`) non riconosciute: la specifica non le cita. Con il punto o con
  separatori spaziati serve l'anno a 4 cifre.
- Importi oltre 4 gruppi di migliaia (oltre 999 miliardi) non riconosciuti: limite voluto per i tempi.
- Modello reale provato solo su dati sintetici e su questo PC; i tempi su Azure andranno misurati
  in Fase 6.
- Archivio locale: con salvataggi sovrapposti della stessa pratica vince quello iniziato per ultimo.
  Resta una finestra di microsecondi tra controllo e scrittura del manifest; su Azure Blob servirà
  una scrittura condizionale.

## Da fare nelle prossime fasi
- Fase 7: completare le metriche della specifica sez. 10 (recall per documento, token per
  famiglia, indicatori dei campi ASSENTE di A13); il conteggio dei campi con estratto assente dall'indice
  è già in `campi_senza_estratto_nell_indice`; valutare il confronto per parole intere per gli estratti brevi ("Alto", "Medio");
  ritarare `CONFIG` sul gold reale; se la separazione dei coseni resta stretta, proporre
  alternative al filtro tau fisso (A24).
- Fase 6: valutare un limite di lunghezza dei nomi di gruppo riportati negli avvisi B20.
- Fase 6: installare `azure-functions` (approvato, non presente); collegare `ConfigArchivio` e la
  pulizia periodica degli indici scaduti.

## Domande aperte
Dettagli e proposte in `docs/piano.md`, sezione 5.

- Decise dall'utente: A1-A5, A8, A10-A12, A15-A21. Valori `null` dall'OCR: solo in `documentType`.
- Decise il 24/11/2026: A22 (partita IVA lasciata com'è), A23 (revisione del modello fissata),
  A24 (taratura dei parametri di ricerca in Fase 5; altri metodi se il coseno non separa bene).
- Per A24, prima della Fase 5: su quali dati tarare? Il gold set reale non posso leggerlo. Opzioni:
  un gold set sintetico costruito da me sul formato di `docs/specifica.md` sez. 10, oppure anticipare
  lo strumento di valutazione della Fase 7, che lanci tu sui dati reali e che restituisce solo
  numeri aggregati.
- Conferma su A21: senza valuta "1500,00" e "250,00" (senza punto delle migliaia) non sono importi.
- Fase 5: la tau provvisoria (0,45 "form", 0,35 "domanda") è troppo bassa per Granite; va tarata
  in Fase 5 (A24).
- Decise il 24/11/2026: A25 (float32 e bfloat16 restano compatibili), A26 (taratura su gold set
  sintetico in Fase 5 e su quello reale in Fase 7).

## Decisioni prima di avviare la Fase 5
- Deciso il 25/11/2026 (A33): gold set sintetico (3 pratiche, documenti di 10-20 pagine, distrattori
  brevi, italiano con parole inglesi sporadiche, generatore deterministico in `eval/sintetico/`).
- Deciso il 25/11/2026 (A32): `documentType` è il nome del file; confronto per contenimento di parole
  intere dopo la pulizia (prefisso dell'allegato tolto, perché la lettera cambia). Da implementare in
  Fase 5. Nomi dei tipi ricevuti dall'utente e riportati, senza sigle del gruppo né nomi di aziende,
  in `docs/tipi_documento.md` con i tipi attesi per famiglia; sezione 3 delle 5 schede allineata;
  query 1 di Contacts senza la lettera dell'allegato. I documenti sul rischio (Regulatory) hanno nomi
  inventati, da sostituire se l'utente darà quelli veri.
- Decise il 24/11/2026: A9 (preferenza in "domanda" solo per famiglie note), A14 (nessun confronto
  con le query ufficiali in "domanda", `query_ufficiali` = `false`), A21 confermato.
- Domande di esempio per Copilot Studio: quelle delle schede (A33); finiranno nel README (Fase 8) e
  come casi "domanda" nel gold set sintetico.
- Deciso il 25/11/2026: A7 chiusa con le 5 schede approvate in `docs/famiglie/` (famiglie, campi,
  query ufficiali) e i tipi attesi in `docs/tipi_documento.md`. L'unione delle schede in
  `config/famiglie.json` si fa all'inizio della Fase 5.
- **Tutte le decisioni prima della Fase 5 sono prese.**
- Da discutere in Fase 6: A6 (hosting e distribuzione su Azure).
- Da chiudere prima della Fase 7: A13.

## Modifiche recenti
- Campo di ingresso rinominato da `caseId` a `caseID` in tutto il progetto (specifica, schemi, parser,
  fixture, test, documentazione), per allinearsi all'output OCR di AI Builder. Un JSON con `caseId`
  viene rifiutato per campo mancante. Il nome interno `case_id` resta nelle firme Python.
- `eval/sintetico/genera.py` scrive i JSON con `\n` esplicito: su Windows `write_text` scriveva `\r\n`
  e il test dei fixture generati falliva.
- Aggiunto `tests/fixtures/ocr_sintetico_contratto.json` (dati inventati, forma dell'output OCR) e il
  test che lo valida.
- Revisione del rename da parte di un sub-agente a contesto pulito: nessun problema bloccante.
  Risolti dopo la revisione: `.gitattributes` fissa a LF i fixture JSON; `versione_formato` passa da 1 a
  2 e `_leggi_meta` controlla il formato prima dello schema, quindi gli indici di formato precedente
  risultano "non compatibili" (test dedicato). Nessun indice esisteva in `data/indici`.
- Campo del documento rinominato da `documentId` a `documentID` in tutto il progetto, per lo stesso
  motivo di `caseID` (output OCR di AI Builder). Un JSON con `documentId` viene rifiutato per campo
  mancante. `versione_formato` passa da 2 a 3: i chunk salvati in formato 2 contengono `documentId`
  e ora risultano "non compatibili" (test dedicato). Revisione del sub-agente: un solo problema, il
  formato non alzato, già corretto.

- Chat per caso e pagina web locale (`fei_agent/chat.py`, `web.py`, `web_pagina.html`; test in `tests/test_fei_web.py`): vedi `docs/fei_agent.md`. Revisore a contesto pulito eseguito, problemi corretti. Non provata con Gemini reale (solo modello finto): la qualità delle risposte della chat va vista da Stefano in locale.

- 15/12 (sera): ritentativo dei soli campi mancanti nei gruppi, analisi/rianalisi per famiglie, riepilogo di revisione (vedi `docs/fei_agent.md`). Revisore a contesto pulito eseguito, problemi corretti.

- 16/12: correzioni dopo le prove sul caso 7 (pause e nuovi tentativi con Gemini, campi riusciti tenuti, `SENSITIVE_DATA_TRANSFER` solo dichiarato, pertinenza per ICT, gold 7 e 9, Word, riprova nella chat): vedi `docs/fei_agent.md`. Revisore a contesto pulito: vedi sotto/nel log.

- 17/12 (thread A, campi mancanti): **Baseline 0** su `origin/main` 77e736c, 9 casi sintetici, `eval/baseline_fei.py` (test in `tests/test_fei_baseline.py`), `EmbedderFinto` + `CONFIG_PROVA` + modello finto, `DEFINIZIONI_TUTTE`: 12 chiamate per caso, 108 totali; caratteri/4 di istruzioni+contenuto: caso 1 26011, 2 25296, 3 25699, 4 25056, 5 24927, 6 24519, 7 15216, 8 24723, 9 16959, totale 208406 (dettaglio per chiamata in `docs/fei/baseline_0.json`). È una proxy relativa (prima/dopo), non token reali di Gemini né ricerca con Granite.

- 18/12 (thread A, campi mancanti): anagrafica per 5 dei 24 campi non nei contratti (organo decisionale predefinito, relazione di gruppo da elenco per caso, LEI/registrazione/autorità scritti dall'analista con fonte obbligatoria); nuova `Fonte.ANAGRAFICA`, `fonte_dettaglio`, endpoint `elenco-gruppo`, pagina e Word. Chiamate invariate (12 per caso, baseline identica). Test: 953 (927 + 26 nuovi); revisore a contesto pulito: nessun problema alto o medio, 6 bassi corretti; nessun test o gold preesistente modificato (l'orchestratore non cambia). Vedi `docs/fei_agent.md`.

- 18/12 (thread B, limiti noti): pertinenza delle citazioni per quasi tutti i campi (il valore resta, segnalato `citazione_non_pertinente`, mai sicurezza alta; cambia il comportamento di `valutazione_ict`), coerenza tra famiglie dopo analisi/rianalisi (`fei_agent/coerenza.py`, regole in `ConfigFEI.regole_coerenza`, solo segnalazioni), ritentativo dei timeout di rete in `ModelloConPause`. Chiamate invariate (12 per caso). Test modificati: due in `tests/test_fei_revisore.py` (ICT); nuovi in `tests/test_fei_limiti.py`. Vedi `docs/fei_agent.md`, sezione "Limiti noti rimossi".

- 18/12 (thread C, token): token stimati in ingresso 208406 -> 203601 (-2,3%) sui 9 casi (proxy caratteri/4), chiamate invariate (12 per caso), passaggi per chiamata invariati; leve: testi comuni una volta, etichette corte, risposta breve. Test: 1018 passati più l'eccezione nota (1009 + 10 nuovi; 1 sostituito: il confronto "prompt identici alla baseline" di B, ora in `tests/test_fei_token.py`), eccezione nota `test_file_generati_aggiornati`. `eval/baseline_fei.py` registra anche i passaggi per chiamata (numeri della baseline identici). C5 (prova reale di Stefano, due giorni) ancora da fare: `docs/fei/prova_c5.md`; merge in attesa. Vedi `docs/subsystems/fei-token.md`.

- 21/12 (thread "LEI da GLEIF e data rinnovo", parte da wevik4): (1) LEI del fornitore cercato su GLEIF (`fei_agent/gleif.py`, `RicercaFornitore` ora restituisce `EsitoRicerca`; nessuna dipendenza nuova, solo `urllib`): compilato solo se la denominazione corrisponde a una sola società, inferenza "da rivedere" con fonte visibile; ambiguo o errore di rete = segnalazione, LEI deciso dall'analista mai toccato; registrazione e autorità restano a mano. Nel cloud `api.gleif.org` non è raggiungibile: test con risposte finte, prova reale sul PC di Stefano. (2) `data_prossimo_rinnovo` calcolata (`fei_agent/rinnovo.py`, regola confermata da Stefano il 21/12), nuova `Fonte.CALCOLATO`; servono due campi di supporto (`rinnovo_automatico`, `durata_rinnovo`, 86 campi in totale) estratti nella stessa chiamata della famiglia (`campi_per_chiamata_famiglia`): chiamate invariate (12 per caso), proxy token 203601 -> 204884 (+0,6%, sempre sotto la baseline 208406). Test: 1039 passati più l'eccezione nota; revisore a contesto pulito eseguito, 3 problemi medi e i bassi corretti; modificati solo i conteggi dei campi (84 -> 86, famiglia contratto 11 -> 13) e il fixture sintetico (gold: rinnovo "sì", durata "dodici mesi" già nella frase di riempitivo). La prova C5 con Gemini reale non include ancora i due campi nuovi.

- 21/12 (stesso thread, seguito): numero di registrazione del fornitore da GLEIF (`registeredAs`, registro nella fonte; l'autorità di vigilanza resta a mano), rinnovo ricalcolato a ogni decisione dell'analista, casi in revisione vecchi completati con i due campi di supporto al caricamento (`_con_campi_nuovi`). Test in `tests/test_fei_lei_rinnovo.py`: 1048 passati più l'eccezione nota; revisore a contesto pulito eseguito, problemi medi e bassi corretti (registrazione solo se il LEI trovato coincide con quello deciso, valori GLEIF con i limiti dell'analista). Nota: la riga del 18/12 "registrazione e autorità restano a mano" vale ora solo per l'autorità.
