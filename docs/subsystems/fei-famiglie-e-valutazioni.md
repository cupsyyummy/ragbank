---
title: Agente FEI: famiglie di campi e cinque valutazioni
type: subsystem
created: 2026-12-15
updated: 2026-12-18
sources:
  - code: fei_agent/campi.py
  - code: fei_agent/orchestratore.py
  - code: fei_agent/revisore.py
  - code: fei_agent/schemi.py
  - code: fei_agent/formati.py
  - code: fei_agent/agenti.py
  - code: fei_agent/bozza_word.py
  - code: tests/fixtures/fei/contratti.py
  - code: tests/test_fei_fase2.py
  - code: fei_agent/chat.py
  - code: fei_agent/web.py
  - code: fei_agent/llm.py
  - code: fei_agent/guida.py
  - code: fei_agent/coerenza.py
  - code: tests/test_fei_limiti.py
verified_at: 4843261
---

# Agente FEI: famiglie di campi e cinque valutazioni

Il servizio `fei_agent/` prepara una BOZZA della notifica BCE da un insieme di contratti. Usa `core/` solo per
indice e ricerca. Dettaglio d'uso in `docs/fei_agent.md`.

## Famiglie (84 campi)
Definite in `fei_agent/campi.py` (`DEFINIZIONI_TUTTE`): cloud (5), criticità (9), contatti (5), parti (14),
contratto/date/preavvisi (11), clausole (18), valutazioni interne (17, non nei contratti), valutazioni (5). I campi
seguono il modulo BCE ufficiale (foto di Stefano, 15/12) ma i nomi sono nostri: i codici ufficiali (S12_..., S13_...)
mancano ancora. Le opzioni a scelta fissa si scrivono come nel modulo (`Confronto.OPZIONI`).

## Campi non nei contratti
Con `DefinizioneCampo.non_nei_contratti` il campo è sempre "non trovato": niente ricerca, niente modello, niente
agentico (`fei_agent/orchestratore.py`, `risultato_non_nei_contratti` in `fei_agent/revisore.py`). Sono sei campi
delle parti, la data del prossimo rinnovo (indicazione di Stefano) e le 17 valutazioni interne della banca.

> ⚠️ Un campo `non_nei_contratti` non deve avere query né finire nei gruppi di ricerca: il catalogo li salta
> (`catalogo()` in `fei_agent/campi.py`), e il ciclo agentico deve saltarli, altrimenti consuma ricerche e chiamate.

## Le cinque valutazioni
Outsourcing, ICT, cloud, criticità/importanza, applicabilità normativa: ognuna ha query, agente e prompt propri.
Riportano evidenze con citazione, non pareri.

> ⚠️ Nessuna valutazione deve vedere o riusare la risposta di un'altra: il prompt di un campo contiene solo il suo
> nome e i suoi passaggi (test `test_valutazioni_indipendenti_nel_prompt`). Non aggiungere contesto condiviso.

> ⚠️ L'assenza di evidenza è "non trovato", mai "no" né "non critico". Criticità e normativa hanno
> `solo_dichiarato`: una deduzione diventa "non trovato" (`_rivedi_campo` in `fei_agent/revisore.py`).

## Campo 21 (trasferimento dati)
`SENSITIVE_DATA_TRANSFER` segue il modulo BCE ufficiale: dati trasferiti fuori dai locali dell'istituzione.

> ⚠️ Non confonderlo con "trasferimento fuori UE/SEE" (vecchia definizione, abbandonata il 15/12): "sì" se il testo dice che
> il fornitore conserva, tratta o accede ai dati fuori dai locali della banca; "no" solo se lo afferma esplicitamente.

## Chiamate raggruppate
Un caso fa circa 12 chiamate: una per famiglia (al massimo 10 campi, `campi_per_chiamata`) più una per ciascuna delle cinque
valutazioni (`_unita_di_estrazione` in `fei_agent/orchestratore.py`, `estrai_gruppo` in `fei_agent/agenti.py`).

> ⚠️ Le valutazioni hanno `chiamata_separata=True` e non vanno mai messe nello stesso prompt di altri campi: perderebbero
> l'indipendenza. Un campo mancante nella risposta di gruppo torna "non trovato" senza secondo tentativo.

## Formati del modulo
`fei_agent/formati.py` porta in codice date (AAAA-MM-GG), giorni e importi nel formato del modulo; il revisore segnala
i valori non convertibili e le opzioni non ammesse.

> ⚠️ Il mese vale 30 giorni nei preavvisi (`giorni_per_unita` in `fei_agent/config.py`): un preavviso scritto in mesi
> diventa "inferenza" da rivedere, mai "fatto". "Not applicable" è un'opzione valida solo per i campi cloud.

## Dati personali
`dato_personale` (contatti e riferimento interno) esclude il valore dai riepiloghi di dettaglio locali.

## Dati di prova
`tests/fixtures/fei/contratti.py` genera 9 casi sintetici; il caso 9 è il SaaS (cloud sì, outsourcing e criticità
senza evidenza). Il modello finto prova la catena, non la qualità di Gemini.

> ⚠️ `tests/llm_finto.py` toglie l'ultimo carattere (il punto della frase) dai valori etichettati: un valore che
> finisce con un punto (es. "S.p.A.") va scritto con il punto in più nella fixture.

## Chat e pagina web locale

`fei_agent/web.py` è un adattatore sottile (solo libreria standard) sopra `guida.py` e `chat.py`; la chat tiene una cronologia per caso in `chat.json`.

> ⚠️ Il riepilogo che va al modello nella chat non deve mai contenere il valore di un campo `dato_personale`, nemmeno nelle alternative di un conflitto, e un valore scritto dall'analista (`fonte=utente`) non va mostrato come "fatto dei documenti".

> ⚠️ La chiamata al modello della chat non deve stare sotto il lock globale dell'app: bloccherebbe anche il controllo dello stato di un'analisi. Si usa un lock per caso.

> ⚠️ `Guida.rianalizza` sostituisce solo le voci non ancora decise (`confermato` falso): se la condizione cambia, si perdono le decisioni dell'analista. I campi di famiglie non scelte in `analizza` restano "non analizzato" (non confermabili a vuoto); i campi `non_nei_contratti` hanno sempre il risultato standard dall'orchestratore; la guida poi compila organo decisionale e relazione di gruppo dall'anagrafica (vedi [[fei-anagrafica]]).

> ⚠️ Con Gemini gratuito servono pause e nuovi tentativi (`ModelloConPause`): non chiamare mai `ModelloGemini` da solo in un'interfaccia o in uno script, e non rimettere `chiamate_parallele` a 3 col piano gratuito (limite di circa 5 richieste al minuto). Un errore del servizio (`errore_llm_*`) non è un "non trovato": il campo diventa "non analizzato".

> ⚠️ `SENSITIVE_DATA_TRANSFER` e le valutazioni accettano solo dichiarazioni esplicite; `valutazione_ict` richiede in più una citazione pertinente (`termini_pertinenti`). Non allargare queste regole per "far tornare" il gold.

## Limiti noti rimossi (18/12)
- Citazione fuori tema: il valore resta con `citazione_non_pertinente`, "da rivedere" e sicurezza al massimo "media"; termini in `campi.TERMINI_PERTINENTI`.
- Coerenza tra famiglie: `fei_agent/coerenza.py`, regole in `ConfigFEI.regole_coerenza`, solo segnalazioni (`incoerenza:...`), rifatte dopo analisi, rianalisi e correzioni.
- Timeout di rete ritentati da `ModelloConPause` (nome della classe dell'errore, `nomi_errori_rete_ritentabili`).
- Nessuna chiamata in più; dettaglio in `docs/fei_agent.md`.
