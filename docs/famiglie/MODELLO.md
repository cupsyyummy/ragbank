# Modello di scheda famiglia

Ogni famiglia di campi del form ha una scheda in `docs/famiglie/<nome>.md`, compilata con l'utente.
Le schede servono a tre cose: le query ufficiali e i tipi attesi della Fase 5 (`config/famiglie.json`),
il gold set sintetico per tarare la ricerca, e le domande di esempio per le istruzioni di Copilot Studio.

**Riservatezza (regola assoluta, da `CLAUDE.md`):** nessun dato reale. Niente nomi di aziende o persone,
codici fiscali, partite IVA, IBAN, indirizzi o estratti copiati da pratiche vere. L'utente descrive la
struttura e il tipo di testo; gli esempi li inventa Claude.

---

# Famiglia: <nome>

## 1. Scopo
A cosa servono questi campi nel form, in due o tre righe.

## 2. Campi

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| | | | sì/no | |

## 3. Tipi di documento attesi
Valori di `documentType` (come li produce il flusso OCR) dei documenti in cui di solito si trovano
questi campi. Servono alla preferenza per tipo: gli altri documenti restano sempre cercati.

## 4. Query ufficiali
Da 3 a 8 query in italiano (o nella lingua dei documenti, se diversa), scritte con le parole che
compaiono davvero nei documenti: sinonimi, formule tipiche, titoli di sezione. Possono contenere i token
di tipo `__data__`, `__importo__`, `__cf__`, `__piva__`, `__iban__`, `__percentuale__`, `__telefono__`, `__email__` (A27).

## 5. Come appaiono nei documenti
- Layout: clausole numerate, modulo etichetta-valore, tabella, caselle, testo libero.
- Titoli tipici delle sezioni in cui si trovano.
- Parole e formule ricorrenti, sinonimi, abbreviazioni.
- Posizione tipica (prime pagine, allegati, firma, ecc.) e lunghezza.
- Lingua, se non è l'italiano.

## 6. Casi difficili
- Clausole o sezioni che sembrano pertinenti ma non contengono il valore.
- Valori che compaiono più volte o in conflitto tra documenti.
- Casi in cui il campo manca (per il gold set: ASSENTE).

## 7. Domande di esempio per la modalità "domanda"
Da 5 a 10 domande che un utente potrebbe fare all'agente su questa famiglia, con la query che
l'agente dovrebbe generare per ciascuna.

## 8. Esempi sintetici
Da 2 a 4 estratti di documento inventati da Claude, nella forma in cui li produrrebbe l'OCR
(righe visive), che contengono i campi della famiglia, più almeno un estratto "difficile" del punto 6.

## 9. Domande aperte
Punti da decidere o da verificare.
