# Famiglia: Corporate & Parties

Nome del gruppo nella richiesta di ricerca: `corporate_parties`.

**Riservatezza:** tutti i nomi, i codici e gli indirizzi di questa scheda sono inventati.

## 1. Scopo
Identificare le parti dell'accordo di outsourcing da notificare alla BCE: la banca che notifica e
firma, le entità vigilate che ricevono il servizio, il fornitore (dati societari, identificativi,
gruppo di appartenenza, eventuale vigilanza), i subfornitori e l'organo che ha approvato l'accordo.

## 2. Campi

| Campo | Descrizione | Formato del valore | Obbligatorio | Valore inventato di esempio |
| --- | --- | --- | --- | --- |
| istituzione_notificante | Banca che invia la notifica (submitting / notifying institution) | Denominazione legale | sì | Banca Esempio S.p.A. |
| entita_firmataria | Entità del lato banca che firma il contratto e il suo ruolo (Committente, Customer, Bank) | Denominazione + ruolo | sì | Banca Esempio S.p.A., Committente |
| entita_coperte | Entità vigilate che ricevono il servizio (Legal Entity Receiving the Service) | Elenco di denominazioni | sì | Banca Esempio S.p.A.; Esempio Leasing S.p.A. |
| fornitore_denominazione | Ragione sociale e forma giuridica del fornitore (service provider) | Testo | sì | Servizi Digitali Esempio S.r.l. |
| fornitore_sede | Sede legale e paese del fornitore (registered office, legal seat) | Indirizzo + paese | sì | Via dell'Esempio 1, 20100 Milano, Italia |
| fornitore_identificativi | N. Registro Imprese, codice fiscale, partita IVA / VAT number, LEI | Codici: P.IVA 11 cifre, CF, LEI 20 caratteri alfanumerici | sì (LEI se esiste) | P.IVA 12345678901; LEI 815600ABCDEF12345678 |
| capogruppo_fornitore | Ultimate parent / società controllante del fornitore e suo paese | Denominazione + paese | no (se il fornitore non ha capogruppo) | Holding Esempio S.A., Lussemburgo |
| autorita_competente_fornitore | Autorità di vigilanza sul fornitore, se il fornitore è vigilato | Nome dell'autorità | no | Banca d'Italia |
| relazione_intragruppo | Accordo infragruppo (intra-group) o con fornitore esterno | intra-group / esterno | sì | esterno |
| organo_approvativo | Organo che ha approvato l'accordo e atto di approvazione | Organo + atto + data | sì | Consiglio di Amministrazione, delibera del 12/03/2026 |
| subfornitori | Subfornitori / subcontractor: denominazione, sede, paese, ruolo | Elenco | no | Cloud Fittizio S.r.l., Torino, Italia, hosting |

## 3. Tipi di documento attesi
- `contratto di appalto di servizi`: contratto principale.
- `notifica bce`: modulo di notifica (nome inventato, da confermare: è tra i documenti sul rischio).

Nomi di tipo confrontati per contenimento di parole intere sul nome del file pulito (A32; elenco
completo in `docs/tipi_documento.md`).
Gli altri documenti della pratica restano sempre cercati (preferenza, mai esclusione).

## 4. Query ufficiali
Lista unica: ogni query va sia alla ricerca densa sia a BM25 (decisione dell'utente).
Testo in italiano con i termini inglesi che compaiono nei documenti.

1. `parti del contratto: banca committente, Customer, Bank, istituzione notificante, submitting institution, entità firmataria`
2. `fornitore, service provider, Supplier, appaltatore: denominazione legale, ragione sociale, forma giuridica S.p.A. S.r.l.`
3. `sede legale del fornitore, registered office, legal seat, paese della sede`
4. `iscritta al Registro delle Imprese, codice fiscale __cf__, partita IVA __piva__, VAT number, LEI Legal Entity Identifier`
5. `entità vigilate coperte dall'accordo, Legal Entity Receiving the Service, società beneficiarie, destinatari del servizio`
6. `capogruppo del fornitore, società controllante, ultimate parent undertaking, gruppo societario, accordo infragruppo intra-group o fornitore esterno, autorità di vigilanza competente`
7. `subfornitori e subappaltatori, subcontractor, sub-provider: denominazione, sede, paese, ruolo nella fornitura`
8. `organo che ha approvato l'accordo, delibera del Consiglio di Amministrazione, Approving Body, Management Board, autorizzazione dell'outsourcing`

Sinonimi raccolti dalla configurazione precedente (riferimento per ritocchi, non query):
submitting institution, istituzione notificante, notifying institution, signing entity, entità
firmataria, contracting party, parte contraente, customer, client, bank, committente, supplier,
provider, appaltatore, fornitore, service provider legal name, denominazione legale provider, legal
entity receiving the service, entità legale che riceve il servizio, institution receiving the service,
covered entity, entità coperta, supervised entity, entità vigilata, service recipient, società
beneficiaria, registered office, sede legale, legal seat, headquarters, company registration number,
numero registrazione societaria, business register, registro imprese, codice fiscale, partita iva,
vat number, lei, legal entity identifier, competent authority, autorità competente, autorità di
vigilanza, ultimate parent, parent undertaking, ultimate holding company, capogruppo, approving body,
organo approvativo, decision-making body, organo decisionale, management board, consiglio di gestione,
governing body, intra-group, infragruppo, external arrangement, fornitore esterno, subcontractor,
subappaltatore.

## 5. Come appaiono nei documenti
- **Contratto principale:** preambolo "TRA … E …" con denominazione, forma giuridica, sede legale,
  Registro Imprese, codice fiscale e partita IVA di ciascuna parte, seguito da "di seguito il
  'Fornitore'" / "di seguito la 'Banca'". Poi articoli numerati ("Definizioni", "Oggetto",
  "Subappalto", "Società del Gruppo"); firme in fondo.
- **Modulo di notifica:** etichetta-valore, etichetta in MAIUSCOLO e riga successiva che inizia
  con ":"; termini inglesi come LEI, service provider.
- Parole ricorrenti: ragione sociale, denominazione, con sede legale in, iscritta al Registro delle
  Imprese di, C.F. e P.IVA, in persona del legale rappresentante, di seguito, capogruppo, controllata.
- Posizione: prima pagina del contratto (preambolo), articolo sul subappalto, allegati;
  prima sezione del modulo di notifica.
- Lingua: italiano con alcuni termini inglesi (LEI, service provider).

## 6. Casi difficili
- **Stesse etichette per due parti:** sede legale, CF e P.IVA compaiono sia per la banca sia per il
  fornitore nello stesso preambolo; il valore va attribuito in base al ruolo ("di seguito il Fornitore").
- **Elenco del gruppo ≠ entità coperte:** liste di società del gruppo, affiliate o "potenziali
  beneficiari" non sono le entità effettivamente coperte dall'accordo.
- **Subfornitore ≠ fornitore principale:** l'articolo sul subappalto cita altre società con sede e
  ruolo; non vanno confuse con il provider.
- **Definizioni senza valore:** "Fornitore indica la società indicata in epigrafe" sembra pertinente
  ma non contiene il nome.
- **Persona firmataria ≠ entità firmataria:** il blocco firme riporta nomi di persone; il campo chiede
  l'entità.
- **Conflitti tra documenti:** denominazione diversa tra contratto e modulo (cambio di ragione sociale,
  fusione).
- **Campi ASSENTE tipici:** LEI del fornitore, capogruppo (fornitore indipendente), autorità competente
  (fornitore non vigilato), subfornitori (nessun subappalto).

## 7. Domande di esempio per la modalità "domanda"

| Domanda dell'utente | Query che l'agente dovrebbe generare |
| --- | --- |
| Chi è il fornitore? | `fornitore service provider denominazione legale ragione sociale` |
| Qual è la partita IVA del fornitore? | `partita IVA __piva__ codice fiscale del fornitore` |
| Il fornitore ha un LEI? | `LEI Legal Entity Identifier fornitore` |
| Dove ha sede il fornitore? | `sede legale registered office del fornitore paese` |
| Quali società della banca ricevono il servizio? | `entità vigilate coperte Legal Entity Receiving the Service società beneficiarie` |
| Il fornitore fa parte di un gruppo? Chi è la capogruppo? | `capogruppo ultimate parent società controllante del fornitore` |
| È un accordo infragruppo? | `accordo infragruppo intra-group fornitore esterno` |
| Ci sono subappaltatori? | `subappalto subappaltatori subcontractor sub-provider` |
| Chi ha approvato l'outsourcing? | `organo approvativo delibera Consiglio di Amministrazione approvazione dell'outsourcing` |
| Il fornitore è vigilato da qualche autorità? | `autorità di vigilanza competente competent authority del fornitore` |

## 8. Esempi sintetici
Estratti inventati, in righe visive come le produce l'OCR.

**Esempio 1: preambolo del contratto principale**
```
CONTRATTO DI FORNITURA DI SERVIZI
TRA
Banca Esempio S.p.A., con sede legale in Via
Immaginaria 10, 20121 Milano, iscritta al Registro
delle Imprese di Milano, codice fiscale e partita
IVA 98765432109, in persona del legale
rappresentante pro tempore (di seguito la "Banca")
E
Servizi Digitali Esempio S.r.l., con sede legale in Via
dell'Esempio 1, 20100 Milano, codice fiscale e
partita IVA 12345678901 (di seguito il "Fornitore")
```

**Esempio 2: modulo di notifica, etichetta-valore**
```
SEZIONE A - IDENTIFICAZIONE DELLE PARTI
ISTITUZIONE NOTIFICANTE
: Banca Esempio S.p.A.
LEGAL ENTITY RECEIVING THE SERVICE
: Banca Esempio S.p.A.; Esempio Leasing S.p.A.
SERVICE PROVIDER
: Servizi Digitali Esempio S.r.l.
LEI DEL SERVICE PROVIDER
: 815600ABCDEF12345678
CAPOGRUPPO (ULTIMATE PARENT)
: Holding Esempio S.A. - Lussemburgo
ACCORDO INFRAGRUPPO
[ ] Sì [X] No
```

**Esempio 3: subappalto e approvazione**
```
12.
Subappalto
12.1 Il Fornitore si avvale, per i servizi di
hosting, della società Cloud Fittizio S.r.l., con sede
in Torino, Italia, in qualità di subfornitore.
[pag. 4]
L'accordo è stato approvato dal Consiglio di
Amministrazione della Banca con delibera del
12/03/2026.
```

**Esempio 4 (difficile): elenco del gruppo e definizioni senza valore**
```
1.
Definizioni
"Fornitore": la società indicata in epigrafe.
"Società del Gruppo": la Banca e le società da
questa controllate, tra cui Esempio Leasing S.p.A.,
Esempio Fiduciaria S.p.A. ed Esempio Factoring
S.p.A., che potranno aderire al presente contratto.
```
Non contiene la denominazione del fornitore; l'elenco è di potenziali beneficiari, non delle
entità coperte.

## 9. Domande aperte
Nessuna domanda aperta.

Decisi con l'utente:
- Tipi di documento: restano i nomi descrittivi "contratto principale" e "modulo di notifica";
  la sessione principale li allinea ai valori di `documentType` in Fase 5.
- LEI: nessun token di tipo dedicato; si cerca con le parole "LEI" e "Legal Entity Identifier"
  e l'agente estrae il codice.
- Nome del gruppo: `corporate_parties`.
- Autorità competente e organo approvativo restano in questa famiglia; la sovrapposizione con
  Regulatory & Criticality non è un problema (deduplicazione per chunk).
