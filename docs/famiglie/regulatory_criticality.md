# Famiglia: Regulatory & Criticality

Nome del gruppo in `/search`: `regulatory_criticality`.

## 1. Scopo
Campi del form che descrivono la posizione regolamentare dell'accordo di esternalizzazione verso la BCE
(tipo di notifica, servizio non core) e la classificazione di criticità della funzione esternalizzata
(funzione critica o importante, data e motivi della valutazione, rischio, sostituibilità, obblighi
regolamentari). Servono all'agente per compilare la sezione regolamentare del form.

## 2. Campi

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| tipo_notifica_bce | Scope / tipo dell'evento che determina la notifica BCE (Scope of Outsourcing Notification, Notification Type) | scelta da elenco: `Nuovo accordo pianificato`, `Modifica materiale di accordo esistente`, `Rinnovo rilevante`, `Trasferimento o cessione`, `Altro evento oggetto di notifica` | sì | Nuovo accordo pianificato |
| funzione_critica_importante | La funzione esternalizzata è critica o importante (FEI, Critical or Important Function, esternalizzazione materiale) e stato della classificazione | sì/no + stato (`confermata`, `preliminare`, `proposta`) | sì | Sì – confermata |
| data_valutazione_criticita | Data dell'ultima valutazione di criticità/importanza (criticality / materiality assessment date) | data gg/mm/aaaa | sì | 14/03/2026 |
| motivi_criticita | Motivazioni della classificazione: impatto dell'interruzione, dipendenza operativa, impatto su clienti, impatto regolamentare/finanziario, sostituibilità, concentrazione | testo libero | sì | Interruzione con impatto diretto sui clienti; difficile sostituzione del fornitore |
| servizio_non_core | La funzione è un non-core support service ai sensi dell'art. 1(17) della Decisione BCE 2019/322 | sì/no | sì | No |
| time_critical | La funzione supporta operazioni time-critical o richiede disponibilità permanente (permanent availability) | sì/no | sì | Sì |
| risk_rating | Rating di rischio dell'accordo (da IRQ, Control Assessment, Outsourcing/Compliance Determination) | `alto` / `medio` / `basso` | sì | medio |
| sostituibilita_exit | Il fornitore è sostituibile ed esiste una exit strategy / exit plan (reinternalizzazione, fornitore alternativo) | sì/no | sì | Sì |
| obblighi_regolamentari | L'accordo prevede gli obblighi regolamentari (audit, ispezioni, diritti di accesso delle autorità, regole sul sub-outsourcing, notifiche) | sì/no | sì | Sì |

## 3. Tipi di documento attesi
Documenti tecnici interni della banca (questionari e schede di valutazione dell'esternalizzazione:
Inherent Risk Questionnaire, Control Assessment Questionnaire, Outsourcing/Compliance Determination,
bozza di notifica BCE). Nomi di tipo **inventati**, da sostituire quando l'utente darà i nomi veri:
- `inherent risk questionnaire`
- `control assessment questionnaire`
- `outsourcing determination`
- `compliance determination`
- `notifica bce`

Nomi di tipo confrontati per contenimento di parole intere sul nome del file pulito (A32; elenco
completo in `docs/tipi_documento.md`). Gli altri documenti sono comunque sempre cercati.

## 4. Query ufficiali
Una sola lista: ogni query è usata sia dalla ricerca densa sia da BM25. Approvate dall'utente (9 query,
una per campo, in deroga al massimo di 8 del modello).

1. `notifica BCE scope of outsourcing notification tipo di notifica notification type nuovo accordo pianificato new planned outsourcing modifica materiale material change rinnovo trasferimento`
2. `funzione critica o importante critical or important function FEI classificazione criticità materialità material outsourcing esternalizzazione materiale confermata preliminare`
3. `data valutazione criticità criticality assessment date date of last assessment materiality assessment __data__`
4. `motivi della criticità criticality reasons assessment reasons impatto interruzione dipendenza operativa impatto clienti impatto regolamentare`
5. `non-core support service servizio di supporto non core articolo 1(17) article 1(17) decisione BCE 2019/322`
6. `time critical operazioni critiche nel tempo permanent availability disponibilità permanente tolleranza all'interruzione`
7. `risk rating alto medio basso valutazione del rischio inherent risk questionnaire IRQ control assessment questionnaire outsourcing determination compliance determination approving body management body`
8. `sostituibilità substitutability exit strategy exit plan reinternalizzazione fornitore alternativo`
9. `obblighi regolamentari audit ispezioni diritti di accesso autorità di vigilanza sub-outsourcing`

## 5. Come appaiono nei documenti
- **Layout:** misto. Caselle (`[X] Sì  [ ] No`, `[X] Yes  [ ] No`) e moduli etichetta-valore
  (riga in maiuscolo seguita da riga che inizia con `:`); motivazioni ed exit strategy in testo libero.
- **Vicinanza:** data della valutazione e motivi stanno vicino alla classificazione di criticità
  (stessa sezione o sezione adiacente).
- **Titoli tipici:** "Classificazione della funzione", "Criticality Assessment", "Materiality Assessment",
  "Notifica BCE" / "Scope of Outsourcing Notification", "Inherent Risk Questionnaire",
  "Control Assessment", "Outsourcing Determination", "Compliance Determination", "Exit Strategy".
- **Parole e sigle ricorrenti:** FEI, CIF (Critical or Important Function), IRQ, NFRM, Legal,
  Management Body, approving body, material outsourcing, non-core support service, time-critical,
  permanent availability, substitutability, reinternalizzazione, sub-outsourcing.
- **Lingua:** italiano con molti termini e alcune etichette in inglese (lo stemmer italiano lascia
  i termini inglesi quasi invariati: per questo le query li ripetono in entrambe le lingue).
- **Posizione:** documenti interni brevi-medi, spesso a modulo; i valori sono nelle prime sezioni
  della scheda di valutazione o del questionario.

## 6. Casi difficili
- **Definizioni senza valore:** contratti e policy citano "funzione critica o importante" o
  "art. 1(17)" in clausole generali (definizioni, obblighi del fornitore) senza dire come è
  classificata la funzione. Sono pertinenti per la parola, non per il valore.
- **Classificazione in più stati:** la stessa funzione può comparire come "preliminare" in un documento
  e "confermata" in un altro, o con date di valutazione diverse (revisioni). L'agente deve prendere
  la più recente/confermata; la ricerca deve restituire entrambe.
- **Caselle ambigue dall'OCR:** entrambe le caselle vuote o entrambe marcate; casella separata dalla
  domanda per cambio pagina.
- **Obblighi regolamentari (campo 9):** spesso sono clausole del contratto (audit, accesso) e non una
  risposta sì/no in un questionario; l'agente deduce il sì/no dalla presenza delle clausole.
- **Campi assenti (gold set: ASSENTE):** sezione non-core o time-critical non compilata;
  data della valutazione non indicata; nessuna exit strategy documentata; nessuna notifica BCE
  (accordo non soggetto a notifica).

## 7. Domande di esempio per la modalità "domanda"

| Domanda dell'utente | Query che l'agente dovrebbe generare |
| --- | --- |
| La funzione è classificata come critica o importante? | `funzione critica o importante critical or important function FEI classificazione` |
| Quando è stata fatta l'ultima valutazione di criticità? | `data valutazione criticità criticality assessment date __data__` |
| Perché la funzione è considerata critica? | `motivi della criticità criticality reasons impatto interruzione dipendenza` |
| Che tipo di notifica va fatta alla BCE? | `notifica BCE tipo di notifica notification type scope of outsourcing notification` |
| È un servizio di supporto non core? | `non-core support service articolo 1(17) decisione BCE 2019/322` |
| Il servizio richiede disponibilità permanente? | `time critical permanent availability disponibilità permanente` |
| Qual è il risk rating dell'accordo? | `risk rating alto medio basso valutazione del rischio` |
| C'è una exit strategy se il fornitore va sostituito? | `exit strategy exit plan sostituibilità reinternalizzazione` |
| Il contratto prevede il diritto di audit per le autorità? | `audit ispezioni diritti di accesso autorità di vigilanza` |

## 8. Esempi sintetici
Estratti inventati, in righe visive come le produce l'OCR. Nessun dato reale.

**Esempio A – scheda di valutazione (etichetta-valore + caselle)**
```
SCHEDA DI CLASSIFICAZIONE DELLA FUNZIONE ESTERNALIZZATA
FORNITORE
: Fornitore Esempio S.r.l.
SERVIZIO
: Gestione dell'archivio documentale digitale
Critical or Important Function (FEI)
[X] Sì [ ] No
Stato della classificazione
[X] Confermata [ ] Preliminare [ ] Proposta
CRITICALITY ASSESSMENT DATE
: 14/03/2026
MOTIVI DELLA CRITICITÀ
: L'interruzione del servizio avrebbe impatto diretto sui
clienti e sulla continuità operativa; dipendenza elevata dal
fornitore e difficoltà di sostituzione nel breve periodo.
```

**Esempio B – questionario (caselle, italiano con termini inglesi)**
```
3.
Non-core support service
La funzione rientra tra i non-core support service ai sensi
dell'articolo 1(17) della Decisione BCE 2019/322?
[ ] Sì [X] No
4.
Time-critical
La funzione supporta operazioni time-critical o richiede
permanent availability?
[X] Sì [ ] No
5.
RISK RATING
: Medio
```

**Esempio C – bozza di notifica ed exit strategy**
```
SCOPE OF OUTSOURCING NOTIFICATION
: Nuovo accordo pianificato
Exit strategy
[X] Sì [ ] No
È presente un exit plan che prevede la reinternalizzazione
o il passaggio a un fornitore alternativo entro 12 mesi.
```

**Esempio D – difficile: clausola contrattuale senza valore**
```
12.
OBBLIGHI DEL FORNITORE
12.1 Qualora il Servizio supporti una funzione critica o
importante ai sensi della normativa applicabile, il Fornitore
garantisce alle autorità di vigilanza pieni diritti di accesso,
audit e ispezione, e non ricorre a sub-outsourcing senza il
preventivo consenso scritto della Banca.
```
Contiene "funzione critica o importante" ma non dice come è classificata la funzione (per
`funzione_critica_importante` è un falso positivo); è invece l'estratto giusto per `obblighi_regolamentari` (sì).

## 9. Domande aperte
- **`documentType`:** valori prodotti dall'OCR per i documenti tecnici interni non noti; fino ad allora
  tipi attesi vuoti (nessuna preferenza). Da verificare sui dati reali (solo l'utente).
- **Voci del campo 1** (tipo di notifica BCE): proposte da Claude sulla base dei termini indicati,
  da confermare sul form reale.
- **9 query** contro il massimo di 8 del modello: deroga approvata dall'utente; la sessione principale
  verifichi che non crei problemi in Fase 5.
- **Query lunghe e bilingui:** utili per BM25, possono diluire l'embedding. Da misurare sul gold set
  sintetico (eventuale accorciamento solo con l'accordo dell'utente).
- **Stemmer italiano su termini inglesi:** i termini inglesi non vengono ridotti alla radice
  (es. "assessment"/"assessments"); valutare in Fase 5 se è un problema.
