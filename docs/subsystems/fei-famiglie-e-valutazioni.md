---
title: Agente FEI: famiglie di campi e cinque valutazioni
type: subsystem
created: 2026-12-15
updated: 2026-12-15
sources:
  - code: fei_agent/campi.py
  - code: fei_agent/orchestratore.py
  - code: fei_agent/revisore.py
  - code: fei_agent/schemi.py
  - code: fei_agent/bozza_word.py
  - code: tests/fixtures/fei/contratti.py
  - code: tests/test_fei_fase2.py
verified_at: da57528
---

# Agente FEI: famiglie di campi e cinque valutazioni

Il servizio `fei_agent/` prepara una BOZZA della notifica BCE da un insieme di contratti. Usa `core/` solo per
indice e ricerca. Dettaglio d'uso in `docs/fei_agent.md`.

## Famiglie (44 campi)
Definite in `fei_agent/campi.py` (`DEFINIZIONI_TUTTE`): cloud (5), criticità (9), contatti (5), parti (11),
contratto/date/preavvisi (9), valutazioni (5). I nomi dei campi seguono le schede in `docs/famiglie/`, non i codici
ufficiali BCE (S12_..., S13_..., S14_...), che mancano ancora.

## Campi non nei contratti
Con `DefinizioneCampo.non_nei_contratti` il campo è sempre "non trovato": niente ricerca, niente modello, niente
agentico (`fei_agent/orchestratore.py`, `risultato_non_nei_contratti` in `fei_agent/revisore.py`). Sono sei campi
delle parti e la data del prossimo rinnovo (indicazione di Stefano, 15/12).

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

## Dati personali
`dato_personale` (contatti e riferimento interno) esclude il valore dai riepiloghi di dettaglio locali.

## Dati di prova
`tests/fixtures/fei/contratti.py` genera 9 casi sintetici; il caso 9 è il SaaS (cloud sì, outsourcing e criticità
senza evidenza). Il modello finto prova la catena, non la qualità di Gemini.

> ⚠️ `tests/llm_finto.py` toglie l'ultimo carattere (il punto della frase) dai valori etichettati: un valore che
> finisce con un punto (es. "S.p.A.") va scritto con il punto in più nella fixture.
