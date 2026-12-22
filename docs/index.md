# ragbank -- documentation

RAG per la compilazione di form da pratiche e agente FEI per la notifica BCE (sempre BOZZA, mai pareri di conformità).

This directory is a wiki maintained by an LLM: linked markdown pages, nothing outside the
repository. The rules are in [`CLAUDE.md`](CLAUDE.md).

## Start here

1. [[fei-famiglie-e-valutazioni]] -- come l'agente FEI compila i campi e separa le cinque valutazioni.

Le specifiche storiche (`specifica.md`, `piano.md`, `stato.md`, `fei_agent.md`) sono ancora file piatti in `docs/`
e non sono ancora pagine del wiki.

---

## concepts

<!-- TODO: pages under Domain and product concepts. Mostly survive code changes. `- [[page-name]] -- one line` -->

## architecture

<!-- TODO: pages under System structure, data model, main flows. `- [[page-name]] -- one line` -->

## subsystems

- [[fei-famiglie-e-valutazioni]] -- famiglie di campi, campi non nei contratti, cinque valutazioni indipendenti.
- [[fei-token]] -- riduzione dei token dei prompt dell'agente FEI, misure, scartati, prova C5.
- [[fei-anagrafica]] -- organo decisionale, relazione di gruppo e dati del fornitore da fonti non contrattuali.

## decisions

<!-- TODO: pages under Why it was decided that way (ADRs, known defects). `- [[page-name]] -- one line` -->

## reference

<!-- TODO: pages under Schemas, APIs, env vars -- documents you look values up in. `- [[page-name]] -- one line` -->

## operations

<!-- TODO: pages under Install, deploy, checks, incident response. `- [[page-name]] -- one line` -->

## history

<!-- TODO: pages under Development history, lessons, migrated records. `- [[page-name]] -- one line` -->

---

## Using this wiki

```
/docs-sync     right after a deploy or release -- reads only what changed since verified_at
/docs-lint     integrity check (orphans, broken links, broken sources, stale, unverified)
/docs-query    ask the docs. If it is not there, the answer says so
/docs-status   commits not yet reflected, stale pages, recent work
```

Every page carries `verified_at`, the commit it was checked against. Change code, run
`/docs-sync`.
