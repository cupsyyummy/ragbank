# Famiglia: Contacts

Scheda compilata con l'utente e approvata il 25/11/2026. Nessun dato reale: tutti gli esempi sono inventati.

## 1. Scopo
Identificare il responsabile dell'azienda appaltata (il fornitore) e i suoi recapiti: nome, ruolo,
telefoni ed email, più l'indirizzo della sede del committente (il cliente). Il form li usa come punto
di contatto. La pratica indica una sola persona di contatto, e tutti i dati stanno nell'allegato
"Oversight Governance" (la lettera dell'allegato cambia da pratica a pratica).

## 2. Campi

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| nome_cognome | Nome e cognome del responsabile dell'azienda appaltata | Testo libero (nome e cognome) | sì | Mario Esempio |
| ruolo | Ruolo del responsabile nell'azienda appaltata | Testo libero | sì | Responsabile Servizi Gestiti |
| telefono | Recapiti telefonici del responsabile; possono essere più di uno (fisso, cellulare) | Uno o più numeri, sempre con il prefisso +39 | sì | +39 000 0000001; +39 000 0000002 |
| email | Indirizzo email del responsabile; possono essere più di uno | Uno o più indirizzi email | sì | m.esempio@fornitore-fittizio.example |
| indirizzo | Indirizzo di business: la sede del committente (il cliente) | Via, numero civico, CAP, città | sì | Via del Committente 3, 00000 Città Fittizia (XX) |

Secondo l'utente nessun campo manca mai: l'allegato di governance contiene sempre tutti i dati. Telefono ed email
possono avere più valori, e l'agente li riporta tutti.

## 3. Tipi di documento attesi
- `governance`: allegato "Oversight Governance".

La lettera dell'allegato cambia da pratica a pratica e non entra nel confronto. Nomi di tipo confrontati per contenimento di parole intere sul nome del file pulito (A32; elenco
completo in `docs/tipi_documento.md`).
Gli altri documenti restano sempre cercati, come per tutte le famiglie.

## 4. Query ufficiali
1. `oversight governance referente responsabile nome cognome ruolo`
2. `persona di contatto referente operativo funzione referente`
3. `responsabile dell'azienda appaltatrice nominativo e ruolo aziendale`
4. `recapito telefonico telefono cellulare del referente __telefono__`
5. `indirizzo e-mail casella e-mail del referente __email__`
6. `indirizzo della sede del committente contatto per le notifiche`

I token `__telefono__` ed `__email__` sono nuovi: l'utente ha deciso di aggiungerli (A27, A31; vedi la
sezione 9).

## 5. Come appaiono nei documenti
- **Documento**: allegato dedicato "Oversight Governance", con una sola persona di contatto.
- **Layout**: non noto all'utente. Si possono ipotizzare un modulo etichetta-valore (riga MAIUSCOLA,
  poi una riga che inizia con ":"), una tabella oppure testo libero. Gli esempi sintetici della
  sezione 8 coprono tutti e tre i casi.
- **Parole ricorrenti (italiano)**: referente, referente operativo, responsabile, persona di contatto,
  funzione referente, contatto notifica, contatto regolamentare, recapito telefonico, telefono,
  e-mail, casella e-mail, indirizzo, sede del committente.
- **Sinonimi del responsabile in inglese** (molto rari): notification contact, ECB contact,
  regulatory contact, FEI contact, contact person, primary contact, service owner, contract owner,
  vendor manager, client manager, NFRM TPRM, vendor management, subject matter expert,
  IT application owner. L'utente ha confermato che ECB, regulatory e FEI contact (e "contatto
  regolamentare") sono solo altri modi di chiamare il responsabile.
- **Recapiti in inglese** (molto rari): telephone, phone, mobile, email.
- **Lingua**: italiano.

Termini scartati dall'utente, perché non riguardano questa famiglia: allegati rilevanti o richiesti,
documenti da allegare o di supporto, submission package, inventario file e documenti, evidenza di
approvazione, business case, checklist del contratto o del fornitore, outsourcing policy,
questionari IRQ e di valutazione dei controlli, evidenze BCM, business continuity e disaster recovery,
exit strategy ed exit plan.

## 6. Casi difficili
- **"Responsabile" con un altro significato**: nei documenti sulla protezione dei dati compare
  "Responsabile del trattamento" (art. 28 GDPR), che indica il ruolo del fornitore e non una persona.
  Il chunk sembra pertinente ma non contiene il valore.
- **Clausola "Comunicazioni" del contratto**: rimanda agli indirizzi delle parti e alla PEC, senza
  nominativo né recapiti del responsabile.
- **Elenco degli allegati nel contratto**: una riga come "Allegato N – Oversight Governance" nell'indice o
  nell'elenco degli allegati fa salire il punteggio BM25 della query 1 ma non contiene dati.
- **Intestazioni e piè di pagina**: centralino, sito web o sede legale della banca ripetuti su ogni
  pagina. Somigliano a telefoni e indirizzi ma non sono i valori da riportare.
- **Valori multipli**: due o più telefoni o email della stessa persona. Il gold set deve avere una
  riga per ogni valore.
- **Prefisso**: nelle pratiche ogni telefono ha il +39 e l'OCR conserva il "+". Il token
  `__telefono__` richiede il +39 oppure un'etichetta di telefono subito prima del numero (A31):
  un numero senza nessuno dei due non riceve il token, anche se il chunk contiene la parola
  "telefono" (per esempio nell'intestazione di una tabella). Nel gold set sintetico tutti i
  telefoni hanno il +39.
- **ASSENTE**: secondo l'utente nella pratica i campi non mancano mai. Per il gold set sintetico è
  utile comunque una pratica senza allegato di governance, per verificare che non escano chunk pertinenti.

## 7. Domande di esempio per la modalità "domanda"

| Domanda dell'utente | Query che l'agente dovrebbe generare |
| --- | --- |
| Chi è il referente del fornitore? | `referente responsabile dell'azienda appaltatrice nome cognome` |
| Che ruolo ha il responsabile del fornitore? | `ruolo aziendale del referente responsabile` |
| Qual è il numero di telefono del referente? | `recapito telefonico telefono cellulare del referente __telefono__` |
| C'è un cellulare del referente? | `cellulare mobile recapito telefonico referente __telefono__` |
| A che email posso scrivere al referente? | `indirizzo e-mail casella e-mail del referente __email__` |
| Qual è l'indirizzo della sede del committente? | `indirizzo sede del committente` |
| Chi contattare per le notifiche al fornitore? | `contatto per le notifiche persona di contatto referente` |
| Chi è il contatto regolamentare? | `contatto regolamentare referente responsabile` |
| Cosa dice l'allegato di governance sui contatti? | `oversight governance referente contatti` |

## 8. Esempi sintetici
Estratti inventati, scritti come righe visive dell'OCR. Nomi, numeri e indirizzi sono fittizi
(dominio `.example`, numeri a zeri, CAP 00000).

**Esempio 1: modulo etichetta-valore (Oversight Governance)**
```
ALLEGATO N
GOVERNANCE
1.
Referente del Fornitore
NOMINATIVO
: Mario Esempio
RUOLO
: Responsabile Servizi Gestiti
RECAPITO TELEFONICO
: +39 000 0000001 / cell. +39 000 0000002
CASELLA E-MAIL
: m.esempio@fornitore-fittizio.example
SEDE DEL COMMITTENTE
: Via del Committente 3, 00000 Città Fittizia (XX)
Pagina 1 di 2
```

**Esempio 2: testo libero (Oversight Governance)**
```
2. Persona di contatto
Il Fornitore individua quale referente operativo per
l'esecuzione del Contratto la Sig.ra Lucia Campione,
in qualità di Service Delivery Manager, reperibile al
recapito telefonico +39 000 1111111 e all'indirizzo e-mail
l.campione@appaltatore-prova.example. Il servizio è
reso presso la sede del committente in Piazza
Immaginaria 7, 00000 Borgo Inventato.
```

**Esempio 3: tabella (Oversight Governance)**
```
Funzione referente      Nominativo        Telefono             E-mail
Responsabile contratto  Paolo Fittizio    +39 000 2222222      p.fittizio@fornitore-demo.example
                                          +39 000 3333333
Sede del committente: Viale del Campione 12, 00000 Città di Prova
```

**Esempio 4: difficile, non contiene il valore (contratto)**
```
18.
COMUNICAZIONI
18.1 Tutte le comunicazioni tra le Parti dovranno essere
inviate per iscritto agli indirizzi indicati in epigrafe,
ovvero via PEC.
18.2 Il Fornitore agisce in qualità di Responsabile del
trattamento ai sensi dell'art. 28 del Regolamento.
Allegati: ... Allegato N – Oversight Governance ...
```

## 9. Domande aperte
1. **Token `__telefono__` ed `__email__`: chiusa.** Implementati nella tokenizzazione con i loro
   test; testi sostitutivi per l'embedding "telefono" ed "email" (A27). Formati dei telefoni
   (A31, 25/11/2026): serve il prefisso +39/0039 (anche "(+39)", "+39(0)2") oppure un'etichetta
   di telefono ("tel.", "cell.", "fax", "recapito telefonico"...) come ultima parola prima del
   numero; separatori ammessi spazio, punto, trattino e barra; esteri e numeri verdi esclusi.
   Più numeri dopo un solo indizio si dividono se ogni parte è un numero valido; solo il primo
   vince sulla partita IVA (A28).
2. **Layout reale dell'allegato di governance**: non noto. Da verificare sulla valutazione aggregata
   in Fase 7 (recall per famiglia sui documenti "Oversight Governance").
3. **Query 1 e lettera dell'allegato: chiusa (25/11/2026).** La lettera cambia da pratica a pratica
   (A32): le query usano "oversight governance" invece di "All. N Governance".
