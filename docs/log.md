# Work log

Append-only. Newest entries at the bottom.

---

## [2026-12-15] setup | docs/ wiki scaffolded

- Categories: concepts - architecture - subsystems - decisions - reference - operations - history
- Baseline commit: `61e55d7`
- Created: `docs/{CLAUDE,index,log}.md`, `raw/`, 4 `.claude/commands/docs-*`,
  and `.claude/scripts/docs-lint.py`

## [2026-12-15] lite | prima pagina

- Avviato in modalità "grow": pagine aggiunte man mano che il lavoro tocca nuove aree.
- Scritta `subsystems/fei-famiglie-e-valutazioni.md` dal codice della fase 2 dell'agente FEI. I file piatti
  esistenti in `docs/` non sono stati toccati.

## [2026-12-15] fix | campo 21 del modulo BCE

- `SENSITIVE_DATA_TRANSFER` riscritto come nel modulo ufficiale: dati trasferiti fuori dai locali dell'istituzione (non più "fuori dall'UE/SEE"). Fixture e gold aggiornati (approvato da Stefano).

## [2026-12-15] fix | formati del modulo e revisione

- Aggiunti 84 campi del modulo BCE (prima e seconda metà), `fei_agent/formati.py` e controlli di formato nel revisore. Revisore a contesto pulito eseguito, problemi corretti.

## [2026-12-15] feat | chat per caso e pagina web locale

- Aggiunti `fei_agent/chat.py`, `fei_agent/web.py`, pagina HTML, nome dell'analista nel caso. Solo libreria standard. Revisore a contesto pulito eseguito, problemi corretti.

## [2026-12-16] fix | correzioni dopo le prove sul caso 7

- `ModelloConPause`, analisi parziale con campi non analizzati, `SENSITIVE_DATA_TRANSFER` solo dichiarato, `termini_pertinenti` per `valutazione_ict`, gold 7 e 9, descrizioni nel Word, riprova nella chat.

## [2026-12-18] feat | limiti noti dell'agente FEI (thread B)

- Pertinenza delle citazioni per quasi tutti i campi (il valore resta, segnalato), coerenza tra famiglie dopo analisi e rianalisi, ritentativo dei timeout di rete. Nessuna chiamata in più. Test in `tests/test_fei_limiti.py`.

## [2026-12-18] feat | token dell'agente FEI (thread C)

- Prompt di gruppo con testi comuni scritti una volta, etichette corte, risposta breve: -3,0% token stimati in ingresso, chiamate invariate (12 per caso), passaggi invariati. Test in `tests/test_fei_token.py`; istruzioni per la prova reale C5 in `docs/fei/prova_c5.md`.
