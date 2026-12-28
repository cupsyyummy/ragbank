---
title: Agente FEI: recupero agentico ampio
type: subsystem
created: 2026-12-28
updated: 2026-12-28
sources:
  - code: fei_agent/agentico_ampio.py
  - code: fei_agent/orchestratore.py
  - code: tests/test_fei_agentico_ampio.py
verified_at: a46503a
---
Ciclo a più giri (cerca, leggi, calcola data, concludi) per i campi da riprovare; dettagli e tetti in `docs/fei_agent.md`.

> ⚠️ Le citazioni si verificano solo sui passaggi mostrati al modello (gli ultimi `agentico_max_passaggi_contesto`), non su tutti quelli visti.

> ⚠️ Un errore del servizio ferma le unità successive: i tetti contano chiamate logiche, i ritentativi di `ModelloConPause` no.
