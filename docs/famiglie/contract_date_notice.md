# Famiglia: Contract Date & Notice

Scheda compilata con l'utente il 24/11/2026. Nessun dato reale: tutti gli esempi sono inventati.
Famiglia distinta da Contacts (confermato dall'utente). Fonti: intervista e una vecchia configurazione
di query dell'utente, usata solo come elenco di campi e termini (le sue query non sono vincolanti).

## 1. Scopo
Identifica l'accordo con il fornitore (riferimenti, servizio, funzione esternalizzata) e ne raccoglie
il ciclo di vita: firma, decorrenza, durata, scadenza, rinnovo, proroga, preavvisi di disdetta e di
recesso della Banca e del fornitore, assistenza all'uscita.

## 2. Campi

**Identificazione dell'accordo**

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| Riferimento contrattuale | Numero o codice del contratto | codice alfanumerico | no | CTR-2027-0815 |
| Engagement ID / riferimento interno | Riferimento interno della Banca; spesso non presente nei documenti | codice alfanumerico | no | ENG-0042 |
| Descrizione del servizio | Servizi resi dal fornitore; di solito nell'allegato tecnico | testo libero (una-due frasi) | sì | Gestione applicativa e hosting della piattaforma di simulazione |
| Funzione esternalizzata | Funzione o processo della Banca affidato al fornitore | testo libero | sì | Gestione dei sistemi di simulazione finanziaria |

**Date e durata**

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| Data prevista di firma | Data in cui è prevista la sottoscrizione (pratiche non ancora firmate) | gg/mm/aaaa | no | 10/01/2027 |
| Data di stipula | Data di sottoscrizione; di solito nell'articolo "Durata e recesso" | gg/mm/aaaa | no | 15/01/2027 |
| Data di decorrenza | Inizio dell'efficacia del contratto | gg/mm/aaaa | sì | 01/02/2027 |
| Durata | Durata iniziale | numero + unità | sì | 36 mesi |
| Data di scadenza | Fine del periodo iniziale (sempre scritta, non si calcola) | gg/mm/aaaa | sì | 31/01/2030 |
| Rinnovo | Rinnovo tacito alla scadenza | sì/no; vuoto se il contratto tace | no | sì |
| Durata del rinnovo | Durata di ciascun periodo di rinnovo | numero + unità | no | 12 mesi |
| Data prossimo rinnovo | Prossima data di rinnovo | gg/mm/aaaa se scritta; altrimenti la formula del documento (es. "si rinnova tra 1 anno") | no | 31/01/2030 |
| Proroga / estensione | Proroga o estensione del contratto | nuova scadenza gg/mm/aaaa o durata numero + unità | no | 6 mesi |

**Preavvisi e uscita**

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| Preavviso di disdetta della Banca | Anticipo con cui la Banca comunica il mancato rinnovo | numero + unità | no | 90 giorni |
| Preavviso di disdetta del fornitore | Anticipo con cui il fornitore comunica il mancato rinnovo | numero + unità | no | 180 giorni |
| Preavviso di recesso della Banca | Preavviso per il recesso anticipato della Banca | numero + unità | no | 60 giorni |
| Preavviso di recesso del fornitore | Preavviso per il recesso anticipato del fornitore | numero + unità | no | 6 mesi |
| Assistenza all'uscita | Assistenza del fornitore alla cessazione / transizione | sì/no + durata | no | sì, 6 mesi |

Nei documenti la parte del cliente è chiamata "Banca"; il non rinnovo è detto "disdetta" (o
"mancato rinnovo"), il recesso anticipato "recesso". Nel form "istituzione" corrisponde alla Banca.

## 3. Tipi di documento attesi
- `contratto di appalto di servizi` (date, durata, rinnovo, preavvisi, assistenza all'uscita).

Nomi di tipo confrontati per contenimento di parole intere sul nome del file pulito (A32; elenco
completo in `docs/tipi_documento.md`).

L'allegato tecnico (descrizione del servizio) ha tipi vari o `null`: non è tra i tipi attesi.

Gli altri allegati (condizioni generali) possono contenere preavvisi o rinnovo e restano comunque
cercati (preferenza, mai esclusione).

## 4. Query ufficiali
1. `durata e recesso del contratto stipulato in data __data__ data di inizio e data di fine __data__`
2. `il contratto decorre e ha efficacia dal __data__ fino alla scadenza del __data__`
3. `rinnovo tacito proroga ed estensione del contratto per un ulteriore periodo di mesi`
4. `disdetta e mancato rinnovo del contratto con preavviso prima della scadenza`
5. `recesso della Banca e del fornitore con preavviso di giorni o mesi`
6. `assistenza alla cessazione e uscita dal contratto con transizione dei servizi`
7. `descrizione dei servizi forniti e della funzione esternalizzata`
8. `numero e riferimento del contratto`

Nessuna query in inglese: i termini inglesi stanno solo nel form, non nei documenti.

## 5. Come appaiono nei documenti
- Layout: clausole numerate nell'articolo "Durata e recesso" del contratto (sottosezioni "12.1",
  "12.2"), con data di inizio, data di fine e data di stipula. La descrizione dei servizi è
  nell'allegato tecnico. Riferimenti contrattuali e interni spesso non compaiono.
- Titoli tipici: "Durata e recesso" (spesso su due righe: "12." e poi il titolo), anche nella pagina
  di indice ("12. DURATA E RECESSO..........9"), che non è indicizzata.
- Formule ricorrenti: "decorre dal", "ha efficacia dal", "decorrenza", "fino al", "scadenza",
  "si rinnova tacitamente", "rinnovo", "si rinnova tra 1 anno", "proroga", "disdetta",
  "mancato rinnovo", "recesso", "preavviso", "assistenza alla cessazione".
- Le date compaiono sia come date (gg/mm/aaaa o "1 febbraio 2027", riconosciute da `__data__`) sia
  come frasi relative ("tra 1 anno", "per periodi successivi di 12 mesi").
- Allegati: le condizioni generali possono ripetere o integrare preavvisi e rinnovo.
- Lingua: italiano.

## 6. Casi difficili
- **Rinnovo assente:** il contratto esclude il rinnovo tacito o lo ammette solo con accordo scritto.
  Rinnovo = no; durata del rinnovo, prossimo rinnovo e preavvisi di disdetta = ASSENTE.
- **Rinnovo non menzionato:** il contratto tace. Rinnovo = ASSENTE (vuoto): l'agente non deduce "no".
- **Allegati in conflitto (raro):** le condizioni generali danno un preavviso diverso dal contratto.
  Prevale il contratto; l'allegato vale solo se il contratto tace.
- **Risoluzione:** risoluzione per inadempimento e per motivi regolamentari non sono campi del form:
  il termine di una diffida o di un'autorità non è un preavviso di recesso.
- **Disdetta o recesso:** stesso tipo di valore (giorni/mesi) in clausole vicine; disdetta = rispetto
  alla scadenza, recesso = in qualsiasi momento / anticipato.
- **Preavviso per una sola parte:** il campo dell'altra parte è ASSENTE.
- **Riferimenti interni:** Engagement ID e riferimento interno spesso mancano nella pratica: ASSENTE.
  Numeri di articolo, di pagina o di protocollo non sono il riferimento contrattuale.
- **Proroga solo possibile:** "le Parti possono concordare una proroga" non è una proroga: ASSENTE.
  Si compila solo se la proroga è concordata.
- **Data prevista di firma:** compare raramente nei documenti: di solito ASSENTE.
- **Prossimo rinnovo relativo:** "si rinnova tra 1 anno" senza data: si riporta la formula.
- **Pagina di indice:** "DURATA E RECESSO......" corrisponde alle query ma non contiene valori.

## 7. Domande di esempio per la modalità "domanda"

| Domanda dell'utente | Query che l'agente dovrebbe generare |
| --- | --- |
| Quando è stato firmato il contratto? | `contratto stipulato e sottoscritto in data __data__` |
| Da quando è in vigore il contratto? | `il contratto decorre e ha efficacia dal __data__` |
| Quando scade il contratto? | `durata del contratto fino alla scadenza del __data__` |
| Il contratto si rinnova automaticamente? Quando è il prossimo rinnovo? | `rinnovo tacito del contratto alla scadenza per un ulteriore periodo` |
| Con quanto anticipo la Banca deve dare disdetta? | `disdetta della Banca con preavviso prima della scadenza` |
| Il fornitore può recedere prima della scadenza? Con che preavviso? | `recesso del fornitore con preavviso di giorni o mesi` |
| Il contratto è stato prorogato? | `proroga ed estensione della durata del contratto` |
| Il fornitore deve assisterci in caso di uscita? | `assistenza alla cessazione e transizione dei servizi` |
| Quali servizi svolge il fornitore? | `descrizione dei servizi forniti e funzione esternalizzata` |
| Qual è il numero del contratto? | `numero e riferimento del contratto` |

## 8. Esempi sintetici
Estratti inventati, in righe visive come le produrrebbe l'OCR.

**Esempio A – Contratto con rinnovo tacito e assistenza all'uscita**
```
12.
DURATA E RECESSO
12.1 Il presente Contratto è stipulato in data 15/01/2027,
decorre dal 01/02/2027 e ha efficacia fino al 31/01/2030,
per una durata complessiva di 36 (trentasei) mesi.
12.2 Alla scadenza il Contratto si rinnova tacitamente per
periodi successivi di 12 (dodici) mesi, salvo disdetta da
comunicarsi a mezzo PEC con un preavviso di almeno 90 giorni,
se inviata dalla Banca, e di almeno 180 giorni, se inviata dal
Fornitore, rispetto alla scadenza.
12.3 La Banca ha facoltà di recedere dal Contratto in qualsiasi
momento con un preavviso di 60 giorni. Il Fornitore può recedere
con un preavviso non inferiore a 6 mesi.
12.4 In caso di cessazione, il Fornitore presta assistenza alla
Banca per la transizione dei servizi per un periodo di 6 mesi.
```
Valori: stipula 15/01/2027; decorrenza 01/02/2027; durata 36 mesi; scadenza 31/01/2030; rinnovo sì,
12 mesi; disdetta Banca 90 giorni, fornitore 180 giorni; recesso Banca 60 giorni, fornitore 6 mesi;
assistenza all'uscita sì, 6 mesi.

**Esempio B – Date in lettere, rinnovo relativo, recesso per una sola parte**
```
Art. 9 - Durata e recesso
9.1 Il presente accordo, sottoscritto in data 3 marzo 2027,
ha decorrenza dal 1° aprile 2027 e termina il 31 marzo 2029.
Salvo disdetta, si rinnova tra 1 anno alle medesime condizioni.
9.2 È facoltà della Banca recedere anticipatamente con un
preavviso scritto di 3 mesi, senza oneri aggiuntivi.
```
Valori: stipula 03/03/2027; decorrenza 01/04/2027; durata 24 mesi; scadenza 31/03/2029; rinnovo sì;
prossimo rinnovo "si rinnova tra 1 anno"; disdetta ASSENTE (preavviso non indicato); recesso Banca
3 mesi; recesso fornitore ASSENTE.

**Esempio C – Allegato tecnico (descrizione del servizio)**
```
ALLEGATO TECNICO
1. Descrizione dei servizi
Il Fornitore eroga in modalità ASP la piattaforma di
simulazione finanziaria, comprensiva di hosting, gestione
applicativa, manutenzione e supporto tecnico agli utenti
della Banca.
```
Valori: descrizione del servizio "piattaforma di simulazione in ASP con hosting, gestione applicativa,
manutenzione e supporto"; riferimento contrattuale ed Engagement ID ASSENTE.

**Esempio D (difficile) – Rinnovo escluso e proroga**
```
7.
Durata e recesso
7.1 Il Contratto decorre dal 01/06/2027 e scade il
31/05/2028. È escluso il rinnovo tacito; le Parti possono
concordare per iscritto una proroga fino al 30/11/2028.
```
Valori: rinnovo no; proroga ASSENTE (solo possibile, non concordata: si compila solo se concordata);
durata del rinnovo e disdetta ASSENTE.

**Esempio E (difficile) – Condizioni generali in conflitto e risoluzione**
```
CONDIZIONI GENERALI DI SERVIZIO
5. Recesso
Ciascuna Parte può recedere dal servizio con un preavviso
di 30 giorni da comunicarsi per iscritto.
6. Risoluzione
Il Contratto si risolve di diritto in caso di inadempimento
grave, previa diffida ad adempiere entro 15 giorni, o su
richiesta dell'autorità di vigilanza.
```
Con l'Esempio A prevale il contratto (Banca 60 giorni). I "15 giorni" della risoluzione non sono un
preavviso di recesso.

## 9. Domande aperte
- Data prevista di firma: raramente nei documenti (di solito ASSENTE); nessuna query dedicata. Da
  verificare sul gold set reale se serve.
- In Fase 5 verificare che pagina di indice e clausole di risoluzione non superino tau con le query 4-5,
  e che la query 8 (riferimenti spesso assenti) non porti chunk spuri.
