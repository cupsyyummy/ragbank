# Agente FEI

Servizio separato (`fei_agent/`) che legge i contratti di un caso e prepara una BOZZA dei campi della notifica BCE
(84 campi nel modulo ufficiale, più 2 di supporto al calcolo del rinnovo: 86, di cui 62 estratti dal modello e 24 sempre "non trovato"). Usa `core/` solo per indice e ricerca (retrieval classico, una
chiamata per caso). Il piano completo è nel Claude Doc "Piano FEI Analyst Agent Italy".

## Famiglie implementate (`campi.py`)
- **cloud_data_location** (5 campi): paesi, località dei dati, modello di servizio, deployment, sì/no sul trasferimento.
- **regulatory_criticality** (9 campi, scheda in `docs/famiglie/`): descrizioni brevi, tranne
  `funzione_critica_importante` e `time_critical` che sono sì/no. L'agente riporta SOLO ciò che i
  documenti dichiarano: non valuta lui la criticità né il rischio. I due sì/no (funzione critica o importante, time critical) sono accettati solo se dichiarati
  esplicitamente (stato "fatto"): mai dedotti, né "sì" né "no"; il silenzio è "non trovato".
- **contacts** (5 campi S21): nome_cognome, ruolo, telefono, email, indirizzo. Gli S41 (solo l'elenco dei
  documenti) si ignorano. Telefoni ed email possono essere più d'uno.
- **corporate_parties** (14 campi): otto con estrazione, nomi di aziende e paesi (istituzione notificante, entità
  firmatarie, entità coperte, fornitore, paese della sede, capogruppo, paese della capogruppo, subfornitori); sei NON
  sono nei contratti (Stefano, 15/12): entità firmataria non elencata, organo decisionale, LEI, registrazione e
  autorità del fornitore, relazione di gruppo.
- **contract_date_notice** (11 campi): tre date (stipula, decorrenza, scadenza; il modulo BCE vuole AAAA-MM-GG), due
  preavvisi di uscita in giorni (il più breve per la banca e per il fornitore, come il modulo: se il testo dice mesi, il
  valore in giorni è "inferenza" da rivedere), categoria e descrizione della funzione, descrizioni di modifiche
  materiali ed eventi gravi (solo se i documenti le riportano), riferimento interno (codice identificativo di una
  persona: dato personale, mai nei riepiloghi di dettaglio). La data del prossimo rinnovo NON è nei documenti.
- **contract_clauses** (18 campi, seconda metà del modulo BCE): legge applicabile, costo annuo in EUR, clausole sui rischi,
  contratto standard, sicurezza, subappalto, audit, SLA, reporting, monitoraggio, sostituibilità (solo se dichiarata),
  continuità operativa, strategia di uscita, transizione, casi di recesso. Le opzioni a scelta fissa del modulo
  (`Confronto.OPZIONI`) vanno scritte come nel modulo. "no" solo se il contratto lo afferma.
- **valutazioni_interne** (17 campi): esiti di rischio, due diligence, conflitti di interesse, misure di protezione dei
  dati del fornitore, date di audit e di monitoraggio. Sono giudizi o date della banca: NON nei contratti, sempre
  "non trovato". L'agente non risponde alle domande di conformità del modulo (nessun parere).
- **Campi non nei contratti** (`DefinizioneCampo.non_nei_contratti`, 24 in tutto): sempre "non trovato", senza ricerca,
  senza chiamata al modello, nemmeno con l'agentico; nella bozza risultano "non presente nei contratti: da compilare a
  mano". Anche se un contratto riportasse il dato, il campo resta da compilare a mano finché Stefano non cambia l'indicazione.
- **valutazioni** (5 campi): outsourcing, ICT, cloud, criticità/importanza, applicabilità normativa. Vedi sotto.
- Totale 86 campi (84 del modulo + 2 di supporto, da decidere anche loro in revisione), di cui 62 con chiamata al modello. Con il piano gratuito di Gemini (20 richieste al giorno) un caso
  intero non basta: serve un piano a pagamento o l'estrazione raggruppata per famiglia (da decidere).
- La guida (`guida.py`) estrae di default tutte le famiglie (86 campi), `analizza_caso` solo il cloud
  se non gli si passa `definizioni`. Il verdetto sulla soglia 25/30 si stampa solo per il cloud.
- `--dettaglio-file` non scrive i dati di contatto (dati personali): solo lo stato.
- Il modulo ufficiale (foto di Stefano, 15/12) è la fonte dei campi; i codici ufficiali (S12_...) mancano ancora.
- **Formati del modulo** (`fei_agent/formati.py`, in codice, non nel modello): date AAAA-MM-GG; preavvisi in giorni
  (mesi e settimane convertiti: stato "inferenza"); importi in sole cifre; opzioni a scelta fissa controllate contro
  `DefinizioneCampo.opzioni`. Un valore fuori formato resta com'è ma è segnalato e da rivedere.
- Ogni campo ha un tipo di confronto (`Confronto`) usato dalla valutazione: elenchi di paesi, modelli,
  sì/no, date (anche "14 marzo 2026"), telefoni, email; le descrizioni si confrontano per somiglianza di
  parole (`soglia_testo` in `ConfigFEI`). Il gold dei casi reali deve avere tutti i campi richiesti.

## Flusso (`fei_agent/orchestratore.py`)
1. `caricamento.py`: PDF con pdfplumber (righe e coordinate), Word con python-docx (paragrafi e
   righe di tabella raggruppati in pagine virtuali da 25 paragrafi). Nessun OCR.
2. Indice del caso in una cartella temporanea (un archivio per caso: nessuno stato tra casi).
3. Una ricerca `form` con un gruppo per campo estratto, 60 in tutto (`campi.py`); i campi non nei contratti non hanno gruppo.
4. Un agente per **famiglia** (`agenti.py`, `estrai_gruppo`): una chiamata Gemini per un gruppo di campi della stessa
   famiglia (massimo `campi_per_chiamata` = 10; circa 12 chiamate per caso invece di 60), con i passaggi dei campi del
   gruppo una volta sola. Le cinque valutazioni NON si raggruppano: una chiamata ciascuna, con i soli propri
   passaggi. Due tentativi se il JSON non è valido; un campo mancante o non valido nella risposta torna "non trovato" da solo, senza
   nuovo tentativo (possibile perdita di recall rispetto al campo singolo: da misurare sui casi reali);
   senza passaggi non c'è chiamata.
5. Revisore (`revisore.py`, solo codice): ogni valore richiede una citazione il cui estratto sia
   ritrovato nei chunk recuperati (la posizione, "pag. N" o "par. N", la calcola il codice, non il
   modello); "non trovato" non diventa mai "no"; valori come "n/a" o "non applicabile" diventano
   "non trovato"; linguaggio di conformità tolto dalle note e segnalato; esito sempre BOZZA.
6. Quattro stati: fatto, inferenza, non trovato, conflitto (due alternative citate).

Case ID: `FEI-<progressivo>` assegnato da noi (`RichiestaCaso.numero`), il cliente è solo
l'etichetta. Costi per caso: token in/out e chiamate (`Costi`); il listino va in `ConfigFEI`.

## Le cinque valutazioni separate (`DEFINIZIONI_VALUTAZIONI`)
Outsourcing, ICT, cloud, criticità/importanza e applicabilità normativa sono cinque campi indipendenti: ciascuno ha
le sue query di ricerca, il suo agente, il suo prompt. Nessuno vede la risposta di un altro e nessuna è la risposta
automatica di un'altra (test: `test_valutazioni_indipendenti_nel_prompt`). Riportano EVIDENZE nei documenti, non pareri:
- outsourcing, ICT, cloud: "sì" con citazione (stato "fatto" se dichiarato, "inferenza" se dedotta, da rivedere,
  sicurezza al massimo "media"); "no" solo se un documento lo afferma; il silenzio è "non trovato".
- criticità/importanza e applicabilità normativa: SOLO se i documenti lo dichiarano esplicitamente (`solo_dichiarato`);
  una deduzione diventa "non trovato". Applicabilità normativa = norme che i documenti stessi dichiarano applicabili
  (elenco separato da punto e virgola: formato provvisorio, da confermare con Stefano).
- Caso di prova SaaS (caso 9 sintetico): cloud sì (con citazione), ICT sì, outsourcing, criticità e normativa
  "non trovato". Il gold dei casi 1-8 ha anche queste cinque valutazioni.
- La valutazione "criticità/importanza" e il campo `funzione_critica_importante` leggono la stessa dichiarazione dai
  documenti, ma con ricerche e agenti separati: possono quindi divergere, e la divergenza va rivista dall'analista.

## Valutazione
`valutazione.py` confronta con un `gold.json` (valori equivalenti contano: "Italy" = "Italia").
Soglia (per il cloud): almeno 25 valori corretti su 30; sotto soglia si prova l'agentico (vedi sotto).
Il riepilogo contiene solo conteggi, nomi di campo e token.

Formato del gold: `{"<caso>": {"<CAMPO>": {"stato": "fatto", "valore": "Italia; Spagna"}}}`.
Stati: `fatto`, `non_trovato`, `conflitto` (con `"alternative": ["Italia", "Irlanda"]`).
I valori attesi dei contratti reali li scrive Stefano, restano sul suo computer fuori dal repo.

## Dati di prova
`tests/fixtures/fei/contratti.py` genera 9 casi sintetici (PDF e Word, anche misti nello stesso caso): sei
normali, uno con campi assenti (caso 7), uno con fonti in conflitto (caso 8), uno SaaS (caso 9: cloud sì,
esternalizzazione e criticità senza evidenza). I test usano un
embedder finto e `tests/llm_finto.py` (regole a parole chiave): provano la catena, non la qualità
di Gemini. Con tau = -1 perché l'embedder finto non è Granite.

## Recupero agentico (`agentico.py`, opzionale)
Si attiva con `analizza_caso(..., agentico=True)` o `--agentico` nello script. Dopo il classico, solo
per i campi ancora "non trovato": il modello propone una query nuova (poche decine di token), si fa una
ricerca in modalità "domanda" sull'indice del caso e si estrae SOLO dai chunk non ancora visti (se non
ce ne sono, nessuna chiamata di estrazione). Tetti in `ConfigFEI`: 10 ricerche per caso
(`max_ricerche_agentiche`), 2 per campo (`max_ricerche_per_campo`). Un solo giro di chiamate dà sia il
risultato classico (`EsitoCaso.esito_classico`) sia quello agentico, quindi lo script stampa i due
riepiloghi affiancati con i rispettivi costi. Citazioni e regole del revisore valgono come prima.
Rischio da misurare: un campo davvero assente consuma comunque le ricerche (costo) e non deve diventare
un valore inventato (errori gravi nel riepilogo).

## Guida alla creazione del caso (`guida.py`, `cli_guida.py`)
Logica a fasi senza interfaccia: **documenti** (si aggiungono PDF/Word) -> **revisione** (per ogni campo
l'utente conferma, scrive il valore, lascia "non trovato" o sceglie una fonte in conflitto) -> **bozza**
(`bozza.md`, sempre BOZZA, con valori, origine e citazioni). Il caso ha un nome unico (FEI-0001...) e
l'etichetta del cliente; ogni caso ha la sua cartella in `data/fei_casi/` (ignorata da git, contiene nomi
di clienti e percorsi). Un conflitto non si conferma: l'utente sceglie. Confermare un campo assente non
lo trasforma in "no". `cli_guida.py` è un adattatore a terminale (`nuovo`, `riprendi`, `elenco`); chat
o web useranno la stessa classe `Guida`.

## Taratura di tau sui sintetici
`python -m eval.taratura_fei` (sul tuo computer, serve Granite): tabella di recall e token per k e tau
sui contratti sintetici (token stimati come in produzione: un'estrazione per campo, quindi per eccesso rispetto alle chiamate raggruppate), con i coseni dei
passaggi giusti e sbagliati e il tau massimo che non perde nessuna evidenza (calcolato esattamente,
non sulla griglia), con un tau suggerito = massimo - 0,01. Un campo conta come trovato solo se ogni
frase di evidenza ha un chunk passato. Il modello non è scaricabile dal container di Claude (rete). Dopo, impostare tau
in `core/config.py` solo per queste query, con una decisione esplicita.

## Bozza Word (`bozza_word.py`)
Per ogni campo il documento riporta: **valore**; **dove è stato trovato** (documento, pagina per i PDF o
paragrafo per i Word, sezione, frase citata; per un conflitto ogni alternativa con la sua fonte); **sicurezza**
(alta, media, bassa); **revisione** (nessuna segnalazione oppure "da rivedere" con il motivo) e la decisione
dell'utente. Le righe da rivedere sono gialle. Regole in codice (`revisore.valuta_affidabilita`): non trovato
e conflitto sono sempre da rivedere; un valore dedotto non supera "media"; la sicurezza dichiarata dal modello
è solo un tetto; le segnalazioni del revisore la portano a "media". `bozza_agente.docx` si scrive subito dopo
l'analisi; `bozza.docx` dopo la revisione dell'utente. Sempre BOZZA, mai approvazioni. Le fonti diverse dai
contratti (che Stefano indicherà) useranno lo stesso campo "dove è stato trovato".

## Prova rapida su contratti sintetici (con Gemini vero)
Senza dati reali, per vedere l'agente all'opera:
```
python -m tests.fixtures.fei.contratti C:\percorso\prova_sintetica
python -m fei_agent.esegui_reali C:\percorso\prova_sintetica --agentico --dettaglio-file dettaglio.json
```
Il primo comando scrive 9 casi (PDF e Word) e il gold; il secondo li analizza con Gemini e stampa il
riepilogo. Sono dati inventati: si può mostrare tutto, anche `dettaglio.json`. Serve `GOOGLE_API_KEY`,
`HF_HUB_OFFLINE=1` e Granite già scaricato.

## Prova su contratti reali (locale)
```
set HF_HUB_OFFLINE=1
set GOOGLE_API_KEY=...        (mai nel repo)
python -m fei_agent.esegui_reali C:\percorso\contratti_reali
python -m fei_agent.esegui_reali C:\percorso\contratti_reali --agentico   (classico + agentico affiancati)
python -m fei_agent.esegui_reali C:\percorso\contratti_reali --famiglie cloud   (anche: criticita, contatti, parti, contratto, clausole, interne, valutazioni, tutte)
```
Cartella: `gold.json` + una sottocartella per caso con i PDF/.docx. Stampa solo risultati aggregati.
Prima della prova reale: tarare `tau` della modalità `form` per le query del cloud con Granite
(`eval/taratura.py`), perché 0,87 è stata tarata sulle famiglie del form originale.

## Assunzioni da confermare
- Formato dei valori confermato: nomi o elenchi di paesi, nome dell'infrastruttura (SaaS/PaaS/IaaS,
  private/public/hybrid/community), "sì"/"no" solo per SENSITIVE_DATA_TRANSFER.
- SDK `google-genai` e modello `gemini-3.5-flash` scelti da Stefano (2.5-flash non è più offerto ai nuovi utenti) (variabile `FEI_MODELLO_GEMINI`).
- SENSITIVE_DATA_TRANSFER: "no" solo se il contratto lo afferma; il silenzio è "non trovato".

## Limiti noti
- Word: intestazioni, piè di pagina, celle annidate e controlli di contenuto non sono letti; celle
  adiacenti con lo stesso testo (celle unite) contano una volta.
- PDF a più colonne: l'ordine delle righe dipende da pdfplumber.
- Un valore con linguaggio di conformità ("conforme", "approvato") è solo segnalato, non scartato
  (confermato da Stefano). Il nome del file arriva a Gemini nel prompt (serve a citare il documento).
- Il costo è misurato in token (anche i token di ragionamento di Gemini); il listino va in `ConfigFEI`.
- Dopo la revisione del sub-agente sono state corrette le segnalazioni; le correzioni non hanno avuto
  un secondo giro di revisione.

## Chiamate in parallelo e soglia tau (14/12/2026)
- Le estrazioni dei campi partono in parallelo (`ConfigFEI.chiamate_parallele`, predefinito 1 dal 16/12 per il limite di richieste al minuto del piano gratuito, env `FEI_CHIAMATE_PARALLELE`; 1 = in sequenza). Ogni campo ha un contatore di costi suo, unito in ordine: esito e costi identici alla sequenza (test). Il recupero agentico resta in sequenza per rispettare i tetti.
- `ConfigFEI.tau_form = 0.81`: tau della ricerca "form" solo per l'agente FEI (`config_ricerca_fei`); il RAG di ragbank resta a 0,87. Taratura sui contratti sintetici (0,87 → passaggio giusto nel 57% dei casi, 0,82 → 100%): da ricontrollare sui contratti veri. Modifica non rivista da un sub-agent revisore.

## Chat per caso e pagina web locale (15/12/2026)
Decisione di Stefano: la prima interfaccia è una pagina web che gira in locale sul suo computer; dove girerà il servizio in futuro non è deciso (il bot Teams resta rimandato).
- Avvio: `python -m fei_agent.web` (con `.venv`, `HF_HUB_OFFLINE=1`, `GOOGLE_API_KEY`), poi `http://127.0.0.1:8765`. Solo libreria standard, nessuna dipendenza nuova. Ascolta solo su questo computer, controlla Host e Origin, intestazioni di sicurezza, limiti di dimensione (`web_*` in `ConfigFEI`).
- La pagina fa quello che fa `cli_guida.py`: crea il caso (cliente + nome dell'analista, mostrato accanto al Case ID), carica PDF/Word, avvia l'analisi (in un thread, la pagina controlla lo stato), revisione campo per campo con il testo ufficiale del modulo, bozza Word scaricabile. La logica resta in `guida.py` (`aggiungi_documento_da_byte`), l'adattatore è `web.py`.
- Chat (`chat.py`): memoria = ultimi `chat_turni_nel_prompt` turni + stato strutturato del caso; tutta la cronologia in `chat.json` nella cartella del caso (nessuna memoria condivisa tra casi). I campi con dati personali non vanno nel prompt. Un valore scritto dall'analista è presentato come "dichiarato dall'analista, non documentato", mai come fatto. La chat non modifica i campi. Se la risposta contiene linguaggio di conformità viene sostituita da un messaggio neutro e segnalata.
- Revisore a contesto pulito eseguito: corretti dati personali nei conflitti, Content-Length non valido, lock globale durante la chiamata al modello, intestazioni di sicurezza, stato della pagina al cambio caso. Limite noto: il lavoro di un'analisi è in un thread del processo; se il processo si ferma il caso resta in fase documenti e si rilancia.
- Analisi con errori del modello: se il modello non risponde per NESSUN campo estratto, `Guida.analizza` fallisce con un messaggio chiaro e il caso resta in fase documenti (si rilancia senza ricaricare i file). Se risponde solo per alcuni, i campi riusciti si tengono e gli altri diventano "non analizzato" (con la segnalazione `errore_llm_*`), da completare con `Rianalizza` senza ripagare i riusciti (dal 16/12; prima la soglia era la metà dei campi).
- Campi mancanti in una chiamata di gruppo: se la risposta valida del modello non contiene un campo (o è non valido), una chiamata in più riguarda solo quei campi (`ritenti_campi_mancanti`, 1); un "non trovato" dichiarato dal modello non è un campo mancante. Segnalazione `campo_ritentato`.
- Analisi per famiglie: `Guida.analizza(famiglie=[...])` analizza (e paga) solo quelle; gli altri campi restano "non trovato / non analizzato" (da decidere, non confermabili a vuoto). `Guida.rianalizza` rilancia solo i campi NON ancora decisi di certe famiglie: i campi decisi non si toccano mai e i token si sommano. Dopo ogni analisi e rianalisi i confronti tra famiglie si rifanno sui valori decisi (vedi "Limiti noti rimossi").
- `Guida.riepilogo()` (decisi, dai documenti, scritti dall'analista, da compilare a mano, dedotti, con segnalazioni) è nella pagina e in testa alla bozza.

## Correzioni dopo le prove sul caso 7 (16/12/2026)
Dalla prova di Stefano con `gemini-3.5-flash-lite` (rapporto in `risultati_prove_fase2_caso7.md`):
- Affidabilità: `ModelloConPause` (in `llm.py`) avvolge Gemini con pausa minima tra le chiamate (`pausa_minima_chiamate_s`, 13 s per stare sotto le 5 al minuto, env `FEI_PAUSA_CHIAMATE_S`; la pagina web usa UN solo avvolgitore per tutte le richieste, quindi la pausa vale anche tra chat e analisi) e nuovi tentativi con attesa crescente su 429/500/503/504 (`tentativi_errori_servizio`, `attesa_iniziale_errori_s`, tetto `attesa_massima_errori_s`; se il messaggio indica l'attesa si usa quella). Gli altri errori passano subito. Gli agenti NON ritentano più sugli errori del servizio (solo sul JSON non valido) e la fase agentica salta i campi falliti, per non moltiplicare le chiamate. Costo: un caso da circa 12 chiamate dura almeno 2-3 minuti.
- `SENSITIVE_DATA_TRANSFER` è `solo_dichiarato`: né "sì" né "no" per deduzione (es. da "in ambito cloud").
- (SUPERATO il 18/12) `valutazione_ict` aveva `termini_pertinenti` e scartava il valore con citazione fuori tema: ora vale la regola descritta in "Limiti noti rimossi", estesa a quasi tutti i campi.
- Indirizzo del contatto: la sede del Committente basta (Stefano, 16/12), nessun cambio.
- Gold dei casi 7 e 9 completato (parti, preavvisi, sede dichiarati nel contratto con `_dati_accordo`); il testo comune non dichiara più il preavviso di 180 giorni, che contraddiceva gli allegati, e nei casi con allegati la sede del Committente nel contratto è quella dell'allegato dei contatti. Per rigenerare i contratti sul tuo computer: `python -m tests.fixtures.fei.contratti <cartella>`.
- Revisore a contesto pulito eseguito su queste correzioni: corretti la pausa condivisa tra richieste, i tentativi moltiplicati, la fase agentica con servizio giù, la pertinenza sulle alternative e le contraddizioni dei fixture.
- Word: i campi fuori dal modulo mostrano la descrizione in italiano sopra il nome interno; l'intestazione conta anche i campi decisi dall'analista ("Da rivedere" resta anche per i campi decisi senza fonte nei documenti).
- Chat: se il modello non risponde, la pagina mostra "Riprova" e la stessa domanda non si duplica.
- Diagnostica (16/12 sera, dopo un'analisi durata oltre 25 minuti senza esito): `ModelloConPause.statistiche()` conta chiamate, riuscite ed errori per codice e tiene l'ultimo errore (160 caratteri, senza testi dei contratti); la pagina li mostra mentre l'analisi è in corso. Un 429 di quota GIORNALIERA ("per day") non si ritenta più: aspettare secondi non serve. (SUPERATO il 18/12: il timeout di rete si ritenta, vedi "Limiti noti rimossi".)

## Anagrafica: campi che non stanno nei contratti (17/12/2026, fase A)

Dei 24 campi `non_nei_contratti` restano sempre "non trovato" per l'orchestratore (nessuna ricerca, nessun modello, gold e test dell'orchestratore invariati). Dopo l'analisi la guida (`Guida._applica_anagrafica`, logica pura in `fei_agent/anagrafica.py`) compila alcuni campi da una fonte propria, `Fonte.ANAGRAFICA`, e ne scrive il dettaglio in `VoceCampo.fonte_dettaglio`. Sempre deterministico: zero chiamate a Gemini in più (12 per caso, come la baseline 0).

| Campo | Fonte | Formato e regola | Se manca |
|---|---|---|---|
| `organo_decisionale` | valore predefinito `ConfigFEI.organo_decisionale_predefinito` ("Management Board") | testo libero, l'analista conferma o cambia | - |
| `relazione_gruppo` | elenco delle società del gruppo caricato per il caso (`elenco_gruppo.csv`, una società per riga o prima colonna di un CSV) confrontato con `fornitore_denominazione` (nomi normalizzati: senza accenti, punteggiatura, forme giuridiche; solo uguaglianza esatta) | `Intragruppo` (stato fatto, riga dell'elenco citata) oppure `Fuori dal gruppo` (stato inferenza: assenza dall'elenco, da controllare); a mano anche `IPS` | senza elenco o senza nome del fornitore: "non trovato", mai "esterno" né "no" |
| `fornitore_lei`, `fornitore_registrazione`, `fornitore_autorita` | LEI: cercato su GLEIF (vedi sotto, se la ricerca è attiva) o scritto dall'analista; gli altri due: a mano dall'analista (fonte non certa) | LEI: 20 caratteri alfanumerici (ultime due cifre), maiuscolo; gli altri testo libero; **la fonte va dichiarata** (`campi_con_fonte_obbligatoria`) | "non trovato" |
| `entita_firmataria_non_elencata`, le 17 valutazioni interne | portale non raggiungibile / nessuna fonte | restano "non trovato"; l'analista può scrivere il valore (fonte `utente`) | "non trovato" |
| `data_prossimo_rinnovo` | CALCOLATA dal codice (`rinnovo.py`) con `data_scadenza`, `rinnovo_automatico`, `durata_rinnovo` (gli ultimi due sono campi di supporto, non del modulo, estratti con la famiglia `contract_date_notice` senza chiamate in più: `campi_per_chiamata_famiglia`) | rinnovo automatico: scadenza del periodo iniziale se futura, altrimenti si aggiunge la durata di rinnovo finché è futura. Inferenza "da rivedere", fonte `calcolato` con la data di riferimento e le citazioni dei campi usati | "non trovato" (senza rinnovo automatico, senza scadenza, o scadenza passata e senza durata) |

Ricerca automatica: `anagrafica.RicercaFornitore` (Protocol). Oggi c'è `gleif.RicercaGleif` (API pubblica api.gleif.org, nessuna chiave) che compila `fornitore_lei` e, se GLEIF lo riporta, `fornitore_registrazione` (numero di registrazione; il registro che lo ha emesso va nella fonte): se la denominazione normalizzata corrisponde a una sola società il LEI è un'inferenza "da rivedere" con fonte GLEIF e società trovata; se sono più di una resta "non trovato" con segnalazione `lei_ambiguo` e i candidati nei motivi; se GLEIF non risponde, segnalazione `ricerca_lei_non_riuscita`. La richiesta contiene solo la denominazione del fornitore. L'autorità competente di vigilanza NON si cerca (il registro di GLEIF è un'altra cosa) e resta a mano. Un valore deciso dall'analista non si tocca. Il rinnovo calcolato si aggiorna a ogni analisi, rianalisi, caricamento dell'elenco del gruppo e a ogni decisione dell'analista (conferma, correzione, scelta, "lascia non trovato"). I casi in revisione salvati prima dei due campi di supporto li ricevono al caricamento come "non analizzato": basta `Rianalizza` sulla famiglia `contract_date_notice` (le bozze chiuse non cambiano). I test usano risposte finte (nessuna rete); la prova reale va fatta sul PC di Stefano (`python -m fei_agent.web`).

- Elenco: `POST /api/casi/<id>/elenco-gruppo` (corpo = file), `Guida.carica_elenco_gruppo`; vive nella cartella del caso (isolamento per Case ID). Si può caricare prima o dopo l'analisi; un campo già deciso dall'analista non si ricalcola mai.
- Fonte visibile: pagina ("Fonte: anagrafica ..."), bozza Word (colonna fonte: "Anagrafica (non dai contratti): ..."; "Inserito dall'utente (fonte indicata: ...)"), riepilogo (`da_anagrafica`), chat (stato "da anagrafica"). I valori scritti dall'analista restano `utente`.
- La riga citata è quella dell'elenco senza intestazione né righe vuote (il file è salvato una società per riga; solo la prima colonna di un CSV conta). `bozza_agente.docx` (risultato dell'agente prima delle decisioni) NON si rigenera dopo il caricamento dell'elenco: i valori nuovi stanno in `bozza.docx` e nella pagina. La forma giuridica (S.p.A., S.r.l., ...) si ignora solo in coda al nome. Il limite di lunghezza dei valori si applica solo ai campi anagrafica (`campi_anagrafica`). `eval/baseline_fei.py` importa dai test (embedder e modello finti).
- Dati personali: nessuno di questi campi lo è; l'elenco non entra mai nel prompt della chat.
- Test: `tests/test_fei_anagrafica.py` (26). Nessun test o gold preesistente è stato modificato.

## Limiti noti rimossi (thread B, 18/12/2026)
Nessuna chiamata in più a Gemini: sono regole fisse in codice e configurazione (misurato: chiamate per caso invariate, 12 sui 9 casi, il vecchio test di prompt identici è sostituito dal thread C da `tests/test_fei_token.py`).

**B1, pertinenza delle citazioni.** Le espressioni di pertinenza stanno in `campi.TERMINI_PERTINENTI` (un elenco per campo, regex senza maiuscole, in italiano e inglese). Se NESSUNA citazione di un campo parla dell'argomento, il valore RESTA (decisione di Stefano, 17/12), con la segnalazione `citazione_non_pertinente`, "da rivedere" nel motivo e sicurezza al massimo "media" (la segnalazione è in `ConfigFEI.segnalazioni_da_rivedere`). Se almeno una citazione è pertinente, le altre si tolgono. Per un conflitto le alternative restano tutte (con la segnalazione sul campo, sicurezza "bassa" come sempre). Il filtro è largo: toglie le citazioni fuori argomento, non verifica il valore. Per alcuni campi (`riferimento_interno` e `costo_annuo_stimato_eur` accettano qualunque cifra; `data_locations` e `sensitive_data_transfer` la parola "data"; descrizioni, categoria funzione, paesi di erogazione e preavvisi parole come "servizi" o "giorni") la segnalazione scatta di rado: l'errore possibile è una segnalazione mancata, non un valore perso. Le date si riconoscono in forma numerica, a parole italiane e inglesi (anche abbreviate e con ordinali); una citazione senza data scritta (es. "tre anni dalla decorrenza") è segnalata per scelta.
- Campi coperti (tutti quelli estratti dal modello): cloud (5), criticità (9), contatti `telefono`, `email`, `indirizzo`, parti (8 estratti), contratto/date (10), clausole (18), valutazioni (5). Non coperti: `nome_cognome` e `ruolo` (un nome di persona non ha parole chiave), i campi `non_nei_contratti` e i cinque dell'anagrafica (organo decisionale, relazione di gruppo, LEI, registrazione, autorità: non hanno citazioni, la loro fonte è già dichiarata come `ANAGRAFICA` o dall'analista).
- Dove si vede: sul campo come `segnalazioni` ("Attenzione" nella pagina) e `motivi_revisione` ("Da rivedere" nella pagina e nel Word). Non è un errore grave nella valutazione sul gold (che conta solo valori sbagliati o inventati).
- Prova: nessuna citazione giusta dei 9 casi sintetici è segnalata (`test_gold_sintetico_nessuna_citazione_corretta_segnalata`); per 15 campi (una per famiglia) un esempio pertinente e uno fuori tema. Con Gemini vero i termini vanno ricontrollati: un sinonimo non previsto produce una segnalazione in più (mai un valore perso).

**B2, coerenza tra famiglie.** `fei_agent/coerenza.py` applica le regole di `ConfigFEI.regole_coerenza` ai campi decisi (fatto o inferenza): decorrenza e stipula non dopo la scadenza, preavviso di banca e fornitore non oltre la durata decorrenza-scadenza, modello di servizio o di deployment "Not applicable" con valutazione cloud "sì", `funzione_critica_importante` contro `valutazione_criticita_importanza` (sì/no opposti). `Guida` le rifà da zero dopo `analizza`, `rianalizza`, `correggi`, `scegli_alternativa` e `lascia_non_trovato`: le segnalazioni di un confronto superato spariscono. Un campo non deciso o con un formato non leggibile non partecipa. Le regole SEGNALANO (`incoerenza:<regola>` sul campo e motivo "incoerenza tra campi: ..." in "Da rivedere"; pagina e Word); valore, stato, citazioni, fonte e sicurezza dei campi già decisi non cambiano mai, e non sono errori gravi. Non ci sono regole sui preavvisi in mesi (già convertiti in giorni) né sulla stipula dopo la decorrenza (un contratto può avere efficacia retroattiva).

Da fare da Stefano con Gemini vero: guardare quante `citazione_non_pertinente` compaiono su un caso reale e dire se i termini vanno corretti. Le regole di coerenza capiscono "sì", "si", "yes", "true" come sì (`risposte_si_no_positive`); se un'incoerenza viene risolta, la revisione dovuta solo a lei sparisce.

**B3, errori di rete.** `ModelloConPause` ritenta anche gli errori senza codice HTTP (timeout, connessione caduta) riconosciuti dal nome della classe dell'errore o delle sue madri (`ConfigFEI.nomi_errori_rete_ritentabili`, senza importare librerie di rete), con gli stessi tentativi e le stesse attese dei 429/500/503/504 (`tentativi_errori_servizio`, `attesa_iniziale_errori_s`). Gli errori non ritentabili (400, 401, 403, chiave non valida, errori di programma) passano subito senza attese; la quota giornaliera 429 non si ritenta. Test con tempo finto, con `TimeoutError`, `ConnectionResetError`, una classe `ReadTimeout` e (se `httpx` è installato) gli errori veri di `httpx`: in questo ambiente `httpx` manca e quel test si salta.

**Test modificati (decisione del 17/12):** `test_valutazione_ict_richiede_citazione_pertinente` e `test_alternative_senza_citazione_pertinente_scartate_per_ict` in `tests/test_fei_revisore.py` (rinominati e riscritti: ora il valore resta con la segnalazione). Nuovi: `tests/test_fei_limiti.py`.

## Token ridotti (thread C, 18/12/2026)
Chiamate invariate (12 per caso). Token stimati in ingresso (proxy caratteri/4, modello e ricerca finti) da 208406 a 203601 sui 9 casi (-2,3%); in uscita le istruzioni chiedono la risposta breve (chiavi vuote omesse, `{"stato": "non_trovato"}`), effetto da verificare con Gemini vero. Leve: testi comuni scritti una volta nel prompt di gruppo (`ConfigFEI.frase_comune_min_caratteri`, `frase_comune_min_ripetizioni`), etichette più corte, risposta breve. Ricerca, `tau`, k, chunking e modello non toccati; passaggi per chiamata invariati (test). Dettagli, scartati, tempo minimo per caso (143 s) e prova reale C5: `docs/subsystems/fei-token.md`, `docs/fei/prova_c5.md`. Il test dei prompt identici alla baseline (thread B) è stato sostituito da `tests/test_fei_token.py` (i prompt cambiano per costruzione).
