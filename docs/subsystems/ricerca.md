---
title: Ricerca sui documenti di una pratica
type: subsystem
created: 2026-12-14
updated: 2026-12-14
sources:
  - code: core/ricerca.py
  - code: core/config.py
  - code: core/bm25.py
  - code: core/famiglie.py
  - code: docs/specifica.md
verified_at: 79f0dc0
---
# Ricerca sui documenti di una pratica

`cerca` (`core/ricerca.py:105`) è l'operazione completa di `POST /search`: carica l'indice dall'archivio,
verifica che il modello di embedding sia compatibile, registra l'accesso e poi cerca. La specifica è in
`docs/specifica.md` (sezioni 8-9).

## Flusso

1. `trova_candidati` codifica tutte le query in una sola chiamata all'embedder (una chiamata per tutte
   le famiglie) e cicla su gruppi, query e documenti.
2. `_candidati_documento` prende per ogni documento i top-k densi (coseno su vettori normalizzati) e i
   top-k BM25, li unisce e marca ogni candidato con l'esito del filtro tau.
3. `componi_risultato` tiene solo i candidati che passano, deduplica per chunk (gruppi e canali uniti,
   coseno massimo) e ordina per `documentName`, `documentID`, posizione.

I parametri (`k_denso`, `k_bm25`, `tau`, scostamenti per il tipo atteso, `canali`, `tau_su_bm25`) stanno in
`CONFIG` per modalità `form` / `domanda`, mai in rami `if` sparsi (`core/config.py`).

## Tipo di documento: preferenza, mai esclusione

Se il tipo del documento è tra quelli attesi dalla famiglia (`core/famiglie.py`), `k` sale di
`delta_k_tipo_atteso` e `tau` scende di `delta_tau_tipo_atteso`. Gli altri documenti restano in gioco.

> ⚠️ Non trasformare la preferenza in un filtro: un documento di tipo "sbagliato" può contenere la
> risposta, ed è una decisione fissata in `CLAUDE.md`.

> ⚠️ Tau vale anche per i candidati BM25 (decisione A1, `tau_su_bm25=True`). Il ramo "esente" in
> `_candidati_documento` esiste ancora ma è disattivato: non riattivarlo senza chiedere.

> ⚠️ Per i gruppi con nome non presente nel catalogo non c'è nessuna preferenza (A9); la modalità
> `domanda` usa il nome neutro `domanda`, cioè il caso peggiore.

## Determinismo

Le parità si risolvono per posizione: `_top_k_densi` usa `np.lexsort` con l'indice come chiave
secondaria. Mantenere questo comportamento, perché stesso input deve dare stesso output.

## Ordine delle operazioni

> ⚠️ In `cerca` la verifica di compatibilità viene prima di `registra_ricerca`: una ricerca rifiutata non
> deve spostare la scadenza dell'indice. `registra_ricerca` va a sua volta prima del lavoro lungo, così
> una ricerca iniziata prima della scadenza non fallisce a metà.

Le query di una `domanda` non si confrontano con quelle ufficiali (A14, `verifica_query_ufficiali`).
