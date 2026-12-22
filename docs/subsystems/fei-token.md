---
title: Agente FEI: riduzione dei token (thread C)
type: subsystem
created: 2026-12-18
updated: 2026-12-18
sources:
  - code: fei_agent/agenti.py
  - code: fei_agent/config.py
  - code: eval/baseline_fei.py
  - code: tests/test_fei_token.py
verified_at: e0e4314
---
# Riduzione dei token

Misura: `python -m eval.baseline_fei file.json` (proxy relativa: caratteri/4 di istruzioni + contenuto per chiamata, modello e ricerca finti; NON token reali di Gemini). Prima: `docs/fei/baseline_0.json` (codice del thread B). Dopo: `docs/fei/baseline_c.json`.

| | chiamate (9 casi) | token stimati in ingresso |
|---|---|---|
| Baseline 0 | 108 (12 per caso) | 208406 |
| Dopo C | 108 (12 per caso) | 203601 (-2,3%; per caso da -2,1% a -3,5%) |

## Cosa è cambiato (leve ammesse: testo dei prompt, deduplica)
1. **Testi comuni scritti una volta** (`agenti._frasi_comuni`): nel prompt di gruppo, una regola di assenza o un formato di almeno `frase_comune_min_caratteri` (40) uguale in `frase_comune_min_ripetizioni` (2) o più campi compare una volta sotto "REGOLE COMUNI" con una sigla (R1, F1...); i campi la richiamano. Il testo non cambia. Ordine di prima comparsa: deterministico.
2. **Etichette più corte** ("FORMATO:", "NON TROVATO SE:").
3. **Risposta breve** (riduce i token in USCITA, che la proxy non misura): le istruzioni dicono di omettere le chiavi vuote e che per "non_trovato" basta `{"stato": "non_trovato"}`. Lo schema ha già i valori predefiniti, quindi la lettura non cambia e non servono chiamate in più. Costa ~20 token in ingresso nelle chiamate dei campi singoli. L'effetto vero sull'uscita si vede solo con Gemini (C5).

Tutti i parametri sono in `ConfigFEI`. Chiamate per caso: 12, invariate (C2: <= quelle di B).

## Cosa NON è cambiato (C3)
Passaggi di ogni chiamata: stessi o più di quelli della baseline (test sugli identificativi documento|posizione, `tests/test_fei_token.py`); ricerca, `tau`, k, chunking, modello di embedding e tipo di documento non sono stati toccati. Le regole chiave (assenza != "no", testo del contratto = materiale, citazioni letterali, niente giudizi di conformità) restano nel testo inviato, anche in `ISTRUZIONI_GRUPPO`; ogni regola di assenza, formato e descrizione di ogni campo è nel prompt, per intero o per sigla. Gold dei 9 casi invariato (suite con modello finto).

## Scartato
- **Unire le cinque valutazioni in una chiamata** (-4 chiamate, -4 serie di istruzioni): rompe l'indipendenza richiesta (esternalizzazione, ICT, cloud, criticità, normativa separate) e il rischio di contaminazione tra valutazioni non è misurabile con il modello finto.
- **Unire famiglie piccole** (es. cloud + contatti): i passaggi si sommerebbero (più token per chiamata) e `campi_per_chiamata` è già al tetto per alcune famiglie.
- **Togliere la parte sovrapposta tra chunk adiacenti** (overlap di un blocco): sui contratti sintetici ogni documento ha un solo chunk, quindi il guadagno non è misurabile; sui contratti veri è piccolo e rischia di spezzare passaggi (C3).
- **Accorciare descrizioni e regole dei campi**: sono le regole che impediscono i "no" inventati; non si toccano senza una prova reale.
- Non toccati per decisione di CLAUDE.md: `tau`/`tau_su_bm25`, k, chunking, soglie, modello, tipo documento come preferenza.

## C4: quota e tempo
La pausa minima tra le chiamate è globale (`pausa_minima_chiamate_s` = 13 s, anche con più chiamate in parallelo): tempo minimo per caso = (chiamate - 1) x pausa = 11 x 13 = **143 s**, a cui si aggiunge la durata delle chiamate. Verificato con l'orologio finto (`test_tempo_minimo_per_caso_con_orologio_finto`). Piano gratuito: 12 richieste per caso su ~20 al giorno (un caso al giorno, non due). Nessuna chiamata in più.

## C5: prova reale (Stefano)
`docs/fei/prova_c5.md`: due prove sullo stesso caso, una col codice di B e una col codice di C.
