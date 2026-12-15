# Famiglia: Cloud & Data Location

## 1. Scopo
Descrivere le caratteristiche cloud del servizio affidato al fornitore e dove si trovano i dati:
modello di servizio e di deployment, luoghi di erogazione, luoghi di conservazione e trattamento
(compresi backup e disaster recovery), categorie di dati trattati, trasferimenti verso paesi terzi
e accesso remoto da altri paesi.

## 2. Campi

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| Modello di servizio cloud | Tipo di servizio cloud erogato dal fornitore | valore (SaaS, PaaS, IaaS o testo) | sì | SaaS |
| Modello di deployment | Modalità di deployment del cloud | valore (private, public, hybrid, community cloud, VPC o testo) | sì | Virtual Private Cloud su cloud pubblico |
| Località di erogazione del servizio | Paesi o località da cui il servizio è fornito, supportato o gestito | valore (uno o più paesi o città) | sì | Italia (Torino); supporto di secondo livello dalla Spagna |
| Localizzazione dei dati | Paesi, regioni, città o data center in cui i dati sono conservati e trattati, compresi backup e disaster recovery | valore (elenco di luoghi, con il ruolo di ciascuno) | sì | Primario: data center in Italia (Milano); DR: Irlanda |
| Categorie di dati trattati | Categorie di dati trattati nell'ambito del servizio | valore (elenco) | sì | dati personali dei clienti, dati dei dipendenti, informazioni bancarie |
| Trasferimento dei dati (campo 21 del modulo BCE) | Dati riservati, personali o sensibili trasferiti fuori dai locali dell'istituzione che esternalizza (aggiornato il 15/12/2026: non più "fuori dall'UE/SEE") | sì/no | sì | no |
| Accesso remoto da un altro paese | I dati sono accessibili da remoto da un paese diverso da quello di conservazione | sì/no | sì | sì |

Contesto utile alla ricerca, non campi del form: ruoli privacy (titolare, responsabile,
sub-responsabile), fornitori tecnologici e sub-processor, controlli tecnici (cifratura, gestione
degli accessi, segregazione dei tenant, logging, backup). Solo i sub-responsabili sono coperti
dalle query (Q8), perché la loro lista di solito indica anche i paesi.

## 3. Tipi di documento attesi
- `nomina a responsabile del trattamento`: allegato sulla nomina a responsabile del trattamento
  (fonte principale).
- `contratto di appalto di servizi`: contratto principale (il nome del file prosegue con il nome
  dell'azienda, che non entra nel confronto).

Nomi di tipo confrontati per contenimento di parole intere sul nome del file pulito (A32; elenco
completo in `docs/tipi_documento.md`).

## 4. Query ufficiali
Generiche e senza nomi di fornitori. Uniscono le parole italiane e i termini tecnici inglesi che
compaiono nei documenti.

| # | Campo | Query |
| --- | --- | --- |
| Q1 | Modello di servizio | modello di servizio cloud del fornitore: Software as a Service SaaS, Platform as a Service PaaS, Infrastructure as a Service IaaS, cloud provider, hosting |
| Q2 | Modello di deployment | modello di deployment cloud: private cloud, public cloud, hybrid cloud, community cloud, cloud dedicato o condiviso, virtual private cloud VPC, infrastruttura logicamente isolata |
| Q3 | Località di erogazione | paese e località di erogazione del servizio: service location, place of performance, luogo di esecuzione, sede operativa, centro di supporto |
| Q4 | Localizzazione dei dati | localizzazione dei dati: data center, cloud region, availability zone, paese in cui i dati sono conservati e trattati, storage location, processing location, data residency |
| Q5 | Localizzazione dei dati (backup/DR) | backup e disaster recovery: backup location, disaster recovery site, replica dei dati, data center secondario, paese del sito di ripristino |
| Q6 | Categorie di dati | categorie di dati trattati: dati personali, dati sensibili, dati riservati, confidential data, dati dei clienti, dati dei dipendenti, informazioni bancarie e finanziarie, credenziali |
| Q7 | Trasferimento internazionale | trasferimento internazionale dei dati verso paesi terzi fuori dall'Unione Europea: international transfer, cross-border transfer, third country |
| Q8 | Accesso remoto + contesto | accesso remoto ai dati da un altro paese, modifica dei luoghi di trattamento e conservazione, sub-responsabili e sub-processor del fornitore cloud |

## 5. Come appaiono nei documenti
- Layout: soprattutto clausole numerate in testo libero nell'allegato H; nel contratto principale,
  clausole sull'oggetto del servizio e sul trattamento dei dati. Possibili elenchi di luoghi o di
  sub-responsabili.
- Titoli tipici: nomina del responsabile del trattamento, categorie di dati, luogo del trattamento,
  trasferimenti di dati, sub-responsabili, misure di sicurezza.
- Parole ricorrenti (italiano e inglese): cloud provider, hosting, data center, cloud region,
  availability zone, service location / località servizio, place of performance / luogo di
  esecuzione, data location / localizzazione dati, processing location / luogo di trattamento,
  storage location / luogo di conservazione, data residency, backup location, disaster recovery
  site, personal data / dati personali, sensitive data / dati sensibili, confidential data / dati
  riservati, international transfer / trasferimento internazionale, cross-border transfer, third
  country / paese terzo, data processor / responsabile del trattamento, sub-processor /
  sub-responsabile, SaaS / PaaS / IaaS, private / public / hybrid / community cloud, VPC.
- Codici di regione dei fornitori cloud (es. "eu-south-1") e nomi di città o paesi (Italia,
  Milano, Irlanda) indicano la localizzazione.
- Lingua: italiano, con termini tecnici inglesi dentro il testo; nessun documento interamente in
  inglese.

## 6. Casi difficili
Secondo l'utente non ci sono casi difficili noti. Da tenere comunque presente nel gold set
sintetico:
- clausole privacy generiche (ruoli, misure di sicurezza) che non indicano luoghi;
- un campo sì/no può mancare in forma esplicita (es. nessuna clausola sull'accesso remoto):
  nel gold set va marcato ASSENTE.

## 7. Domande di esempio per la modalità "domanda"

| Domanda dell'utente | Query che l'agente dovrebbe generare |
| --- | --- |
| Il servizio è SaaS, PaaS o IaaS? | modello di servizio cloud Software as a Service SaaS Platform as a Service PaaS Infrastructure as a Service IaaS |
| È un cloud pubblico o privato? | modello di deployment private cloud public cloud hybrid cloud virtual private cloud |
| Da dove viene erogato il servizio? | paese e località di erogazione del servizio service location place of performance |
| In quale paese sono conservati i dati? | localizzazione dei dati data center cloud region paese di conservazione storage location data residency |
| Dove si trova il sito di disaster recovery? | backup location disaster recovery site data center secondario replica dei dati |
| Il fornitore tratta dati sensibili? | categorie di dati trattati dati personali dati sensibili dati riservati |
| I dati vengono trasferiti fuori dall'UE? | trasferimento internazionale dei dati paesi terzi extra UE cross-border transfer third country |
| Il fornitore può accedere ai dati da un altro paese? | accesso remoto ai dati da un altro paese |
| Quali sub-responsabili usa il fornitore e dove si trovano? | sub-responsabili sub-processor fornitore cloud paese di trattamento |

## 8. Esempi sintetici
Estratti inventati, in righe visive come le produce l'OCR. Nomi di fornitori fittizi.

**Esempio A: allegato H, luogo del trattamento**
```
5.
LUOGO DEL TRATTAMENTO
5.1 Il Responsabile si impegna a conservare e trattare i
Dati Personali esclusivamente presso data center situati
nel territorio dell'Unione Europea. Il servizio è erogato
in modalità SaaS su infrastruttura di public cloud, in un
Virtual Private Cloud (VPC) dedicato al Committente.
5.2 La cloud region primaria è ubicata in Italia (Milano);
il disaster recovery site è ubicato in Irlanda, con replica
asincrona dei dati e backup giornalieri nella medesima
region.
```

**Esempio B: allegato H, categorie di dati e trasferimenti**
```
3.
CATEGORIE DI DATI E INTERESSATI
Il trattamento ha ad oggetto le seguenti categorie di dati:
- dati personali identificativi dei clienti;
- dati dei dipendenti del Committente;
- informazioni bancarie e finanziarie (confidential data).
Non sono trattati dati sensibili ai sensi dell'art. 9 GDPR.
7.
TRASFERIMENTI DI DATI
Non è previsto alcun trasferimento di Dati Personali verso
paesi terzi (third country) al di fuori dello SEE.
```

**Esempio C: contratto principale, accesso remoto e località di erogazione**
```
12.4 Il servizio è gestito dalla sede operativa del
Fornitore in Italia (service location). Il supporto di
secondo livello può accedere da remoto ai sistemi dalla
Spagna, previa autorizzazione del Committente e nel
rispetto delle misure di sicurezza dell'All. H.
```

**Esempio D (difficile): clausola privacy generica senza luogo**
```
9.
MISURE DI SICUREZZA
Il Responsabile adotta misure tecniche e organizzative
adeguate, tra cui cifratura dei dati (encryption at rest
e in transit), gestione delle identità e degli accessi,
segregazione dei tenant e logging degli accessi.
```
Contiene termini vicini alla famiglia ma nessun valore dei campi. In una pratica in cui l'accesso
remoto non è disciplinato, il campo "Accesso remoto da un altro paese" va marcato ASSENTE.

## 9. Domande aperte
- **Confronto su `documentType`: chiusa (A32).** Contenimento di parole intere sul nome pulito, senza
  il prefisso dell'allegato e senza nomi di aziende in configurazione: "contratto di appalto di
  servizi" trova "Contratto di appalto di servizi <nome dell'azienda>".
- **Stringhe esatte: chiusa (A32).** `documentType` è il nome del file; la lettera dell'allegato cambia
  da pratica a pratica, quindi "All. H" non entra nel confronto: il nome di tipo è "nomina a
  responsabile del trattamento" (nome reale del file, fornito dall'utente).
- **Termini inglesi e BM25:** lo stemmer italiano tratta male le parole inglesi (es. "location",
  "transfer"). Probabilmente non è un problema, perché le query usano le stesse forme dei
  documenti, ma va verificato in taratura.
- **Codici di regione:** forme come "eu-south-1" vanno tokenizzate in modo che BM25 le trovi; le query
  sono generiche e non le contengono, quindi in "form" conta soprattutto la ricerca densa.
