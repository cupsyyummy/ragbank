# Prova C5 (Gemini vero): token e errori, prima e dopo

Serve a confermare che i token non salgono e che nessun campo peggiora. Due giorni (quota gratuita ~20 richieste al giorno, 12 per caso). Usa lo STESSO caso (sintetico o uno tuo) e lo stesso modello nelle due prove.

## Giorno 1: codice del thread B (baseline)
1. `git fetch origin` e `git checkout claude/project-thread-iajlun` (commit 00645c1).
2. Avvia la pagina come al solito (`python -m fei_agent.web`) e analizza il caso.
3. Segna dalla pagina: token in ingresso, token in uscita, chiamate, errori; esporta la bozza (Word) e salva `caso.json` del caso (o lo screenshot dei valori).

## Giorno 2: codice del thread C
1. `git checkout claude/project-thread-wevik4`.
2. Stesso caso, stesso modello (`FEI_MODELLO_GEMINI`), stessa pagina. Se la pagina ricorda il caso, creane uno nuovo con gli stessi documenti.
3. Segna gli stessi numeri e salva la bozza.

## Cosa confrontare
- Token in ingresso e in uscita del giorno 2 <= quelli del giorno 1 (a parità di caso); chiamate uguali (12).
- Per ogni campo: stesso stato (fatto/inferenza/conflitto/non trovato), stesso valore (o equivalente) e stessa fonte. Un campo che passa da "fatto" a "non trovato" o con valore diverso è un peggioramento: segnalalo, con il nome del campo.
- Errori: stessi codici o meno (503/429 dipendono dal servizio, non dal codice).
Il thread C resta in attesa del merge finché questo confronto non è fatto.

## Risultato (Stefano, 21-22/12/2026)
Caso sintetico di 6 documenti, `gemini-3.5-flash-lite`, 3 chiamate in parallelo, una prova per codice (FEI-0004 = codice di B, FEI-0005 = codice di C).

| | Codice B | Codice C | Variazione |
|---|---|---|---|
| Token in ingresso | 30407 | 27836 | -8,5% |
| Token in uscita | 7666 | 6203 | -19,1% |
| Campi "fatto" / "non trovato" / non nei contratti | 57 / 4 / 23 | 57 / 4 / 23 | uguali |

Confronto campo per campo (84 campi): stesso stato e fonte per tutti. Differenze: `DATA_LOCATIONS` (nel caso B l'analista aveva confermato un valore a mano; nel caso C il valore dell'agente è "Francia (primario); Francia (backup e ripristino)", equivalente); tre campi (`SENSITIVE_DATA_TRANSFER`, `indirizzo`, `preavviso_uscita_istituzione_giorni`) con sicurezza "alta" invece di "media" e senza segnalazioni; le segnalazioni `campo_ritentato`, `citazioni_non_verificate_scartate` e `no_senza_affermazione_esplicita` del caso B non compaiono nel caso C. Limiti: una sola prova per codice, e Gemini non è deterministico anche a temperatura 0, quindi sicurezza e segnalazioni possono variare da sola.
Esito C5: token <= baseline, nessun campo peggiorato.
