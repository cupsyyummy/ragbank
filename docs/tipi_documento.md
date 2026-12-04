# Tipi di documento di una pratica (A32)

`documentType` è il nome del file. La lettera dell'allegato cambia da pratica a pratica, quindi il
confronto usa solo il **nome di tipo**: la parte del nome, dopo la pulizia di A32, che identifica il
documento. I nomi di tipo sono scritti già puliti (minuscole, senza accenti, punteggiatura come
spazi) e si confrontano come sequenza di parole intere.

Nomi di aziende e sigle di gruppo sono sostituiti da `<gruppo>` o `<azienda>`: non entrano mai nella
configurazione. I nomi dei file troncati sono riportati solo fino alla parte leggibile.

## Documenti forniti dall'utente (struttura dei nomi, 25/11/2026)

| Nome del file (esempio, lettera variabile) | Nome di tipo |
| --- | --- |
| Contratto di Appalto di Servizi `<azienda>` | `contratto di appalto di servizi` |
| All. A - Condizioni generali appalto di servizi… | `condizioni generali appalto` |
| All. B - Descrizione del Servizio e SLA | `descrizione del servizio` |
| All. E - Elenco società del Gruppo `<gruppo>` e del… | `elenco societa del gruppo` |
| All. F - Polizze assicurative - dichiarazione… (anche più di uno) | `polizze assicurative` |
| All. G - Informativa D.Lgs 81-08 | `informativa d lgs 81 08` |
| All. H - Nomina a responsabile del trattamento… | `nomina a responsabile del trattamento` |
| All. I - Elenco delle Policy `<gruppo>` applicabili al… | `elenco delle policy` |
| All. L - Exit Plan | `exit plan` |
| All. M - Diritti di Accesso, di informazione… | `diritti di accesso` |
| All. N - Oversight Governance | `governance` |

## Documenti sul rischio (inventati, da confermare)

L'utente non li ha forniti. Nomi inventati sulla base della scheda Regulatory, usati per i documenti
sintetici della Fase 5; quando arriveranno quelli veri (solo i nomi) si sostituiscono.

| Nome del file inventato | Nome di tipo |
| --- | --- |
| Inherent Risk Questionnaire | `inherent risk questionnaire` |
| Control Assessment Questionnaire | `control assessment questionnaire` |
| Outsourcing Determination | `outsourcing determination` |
| Compliance Determination | `compliance determination` |
| Notifica BCE - bozza | `notifica bce` |

## Tipi attesi per famiglia (preferenza, mai esclusione)

| Famiglia | Nomi di tipo |
| --- | --- |
| corporate_parties | `contratto di appalto di servizi`, `notifica bce` |
| regulatory_criticality | `inherent risk questionnaire`, `control assessment questionnaire`, `outsourcing determination`, `compliance determination`, `notifica bce` |
| cloud_data_location | `nomina a responsabile del trattamento`, `contratto di appalto di servizi` |
| contacts | `governance` |
| contract_date_notice | `contratto di appalto di servizi` |
