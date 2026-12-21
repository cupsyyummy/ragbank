---
title: Agente FEI: anagrafica (campi non nei contratti)
type: subsystem
created: 2026-12-18
updated: 2026-12-21
sources:
  - code: fei_agent/anagrafica.py
  - code: fei_agent/guida.py
  - code: fei_agent/bozza_word.py
  - code: fei_agent/web.py
  - code: tests/test_fei_anagrafica.py
  - code: fei_agent/gleif.py
  - code: fei_agent/rinnovo.py
  - code: tests/test_fei_lei_rinnovo.py
verified_at: 1eef306
---
# Anagrafica

Tre campi vengono da fonti non contrattuali, tutti senza chiamare Gemini: organo decisionale (predefinito in `ConfigFEI`), relazione di gruppo (elenco società per caso) e LEI, registrazione e autorità del fornitore (ricerca online fatta dall'analista, con fonte obbligatoria). Dettagli, formati e regole: `docs/fei_agent.md`, sezione "Anagrafica".

> ⚠️ L'orchestratore continua a restituire "non trovato" per questi campi: la nuova fonte si applica nella guida (`_applica_anagrafica`), dopo l'analisi. Un test sull'orchestratore non vede i valori nuovi.

> ⚠️ "Fuori dal gruppo" è un'inferenza dall'assenza nell'elenco: è corretta solo se l'elenco è completo, per questo resta da rivedere.

## LEI da GLEIF e rinnovo calcolato (21/12)

- `gleif.RicercaGleif` (urllib, nessuna dipendenza) compila `fornitore_lei` e, se GLEIF lo riporta, `fornitore_registrazione` (registro nella fonte; mai l'autorità di vigilanza), se la denominazione normalizzata corrisponde a una sola società; ambiguo o errore = segnalazione, il caso non si rompe (`_applica_lei` cattura ogni eccezione).
- `rinnovo.calcola_rinnovo` calcola `data_prossimo_rinnovo` da `data_scadenza`, `rinnovo_automatico`, `durata_rinnovo`; fonte `Fonte.CALCOLATO`, sempre inferenza da rivedere.

> ⚠️ I due campi di supporto portano `contract_date_notice` a 12 campi estratti: restano in una sola chiamata solo grazie a `campi_per_chiamata_famiglia`. Senza, le chiamate per caso salgono da 12 a 13 (quota gratuita di Gemini).

> ⚠️ `api.gleif.org` non è raggiungibile dal cloud di sviluppo: i test usano risposte finte, la prova reale va fatta sul PC di Stefano. La query `filter[fulltext]` non è stata provata dal vivo.
