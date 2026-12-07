"""Genera le pratiche sintetiche, il gold set e i casi "domanda" in tests/fixtures/sintetico/.

Uso: python -m eval.sintetico.genera
Deterministico: stessa versione del codice, stessi file.
"""

import json
from pathlib import Path
from typing import Any

from eval.gold import ASSENTE, CasoDomanda, RigaGold, scrivi_csv
from eval.sintetico.documenti import documenti
from eval.sintetico.impagina import impagina
from eval.sintetico.scenari import CAMPI, SCENARI, Scenario

CARTELLA = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "sintetico"

# Domande di esempio delle schede (sezione 7) con il campo che cercano. Esclusa solo quella sui
# sub-responsabili (scheda Cloud): sono contesto della ricerca, non un campo del form
DOMANDE: dict[str, tuple[tuple[str, str, str], ...]] = {
    "corporate_parties": (
        ("Chi è il fornitore?", "fornitore service provider denominazione legale ragione sociale",
         "fornitore_denominazione"),
        ("Qual è la partita IVA del fornitore?", "partita IVA __piva__ codice fiscale del fornitore",
         "fornitore_identificativi"),
        ("Il fornitore ha un LEI?", "LEI Legal Entity Identifier fornitore", "fornitore_identificativi"),
        ("Dove ha sede il fornitore?", "sede legale registered office del fornitore paese", "fornitore_sede"),
        ("Quali società della banca ricevono il servizio?",
         "entità vigilate coperte Legal Entity Receiving the Service società beneficiarie", "entita_coperte"),
        ("Il fornitore fa parte di un gruppo? Chi è la capogruppo?",
         "capogruppo ultimate parent società controllante del fornitore", "capogruppo_fornitore"),
        ("È un accordo infragruppo?", "accordo infragruppo intra-group fornitore esterno", "relazione_intragruppo"),
        ("Ci sono subappaltatori?", "subappalto subappaltatori subcontractor sub-provider", "subfornitori"),
        ("Chi ha approvato l'outsourcing?",
         "organo approvativo delibera Consiglio di Amministrazione approvazione dell'outsourcing",
         "organo_approvativo"),
        ("Il fornitore è vigilato da qualche autorità?",
         "autorità di vigilanza competente competent authority del fornitore", "autorita_competente_fornitore"),
    ),
    "regulatory_criticality": (
        ("La funzione è classificata come critica o importante?",
         "funzione critica o importante critical or important function FEI classificazione",
         "funzione_critica_importante"),
        ("Quando è stata fatta l'ultima valutazione di criticità?",
         "data valutazione criticità criticality assessment date __data__", "data_valutazione_criticita"),
        ("Perché la funzione è considerata critica?",
         "motivi della criticità criticality reasons impatto interruzione dipendenza", "motivi_criticita"),
        ("Che tipo di notifica va fatta alla BCE?",
         "notifica BCE tipo di notifica notification type scope of outsourcing notification", "tipo_notifica_bce"),
        ("È un servizio di supporto non core?",
         "non-core support service articolo 1(17) decisione BCE 2019/322", "servizio_non_core"),
        ("Il servizio richiede disponibilità permanente?",
         "time critical permanent availability disponibilità permanente", "time_critical"),
        ("Qual è il risk rating dell'accordo?", "risk rating alto medio basso valutazione del rischio", "risk_rating"),
        ("C'è una exit strategy se il fornitore va sostituito?",
         "exit strategy exit plan sostituibilità reinternalizzazione", "sostituibilita_exit"),
        ("Il contratto prevede il diritto di audit per le autorità?",
         "audit ispezioni diritti di accesso autorità di vigilanza", "obblighi_regolamentari"),
    ),
    "cloud_data_location": (
        ("Il servizio è SaaS, PaaS o IaaS?",
         "modello di servizio cloud Software as a Service SaaS Platform as a Service PaaS Infrastructure as a "
         "Service IaaS", "modello_servizio"),
        ("È un cloud pubblico o privato?",
         "modello di deployment private cloud public cloud hybrid cloud virtual private cloud", "modello_deployment"),
        ("Da dove viene erogato il servizio?",
         "paese e località di erogazione del servizio service location place of performance", "localita_erogazione"),
        ("In quale paese sono conservati i dati?",
         "localizzazione dei dati data center cloud region paese di conservazione storage location data residency",
         "localizzazione_dati"),
        ("Dove si trova il sito di disaster recovery?",
         "backup location disaster recovery site data center secondario replica dei dati", "localizzazione_dati"),
        ("Il fornitore tratta dati sensibili?", "categorie di dati trattati dati personali dati sensibili dati riservati",
         "categorie_dati"),
        ("I dati vengono trasferiti fuori dall'UE?",
         "trasferimento internazionale dei dati paesi terzi extra UE cross-border transfer third country",
         "trasferimento_internazionale"),
        ("Il fornitore può accedere ai dati da un altro paese?", "accesso remoto ai dati da un altro paese",
         "accesso_remoto"),
    ),
    "contacts": (
        ("Chi è il referente del fornitore?", "referente responsabile dell'azienda appaltatrice nome cognome",
         "nome_cognome"),
        ("Che ruolo ha il responsabile del fornitore?", "ruolo aziendale del referente responsabile", "ruolo"),
        ("Qual è il numero di telefono del referente?",
         "recapito telefonico telefono cellulare del referente __telefono__", "telefono"),
        ("C'è un cellulare del referente?", "cellulare mobile recapito telefonico referente __telefono__", "telefono"),
        ("A che email posso scrivere al referente?", "indirizzo e-mail casella e-mail del referente __email__",
         "email"),
        ("Qual è l'indirizzo della sede del committente?", "indirizzo sede del committente", "indirizzo"),
        ("Chi contattare per le notifiche al fornitore?",
         "contatto per le notifiche persona di contatto referente", "nome_cognome"),
        ("Chi è il contatto regolamentare?", "contatto regolamentare referente responsabile", "nome_cognome"),
        ("Cosa dice l'allegato di governance sui contatti?", "oversight governance referente contatti",
         "nome_cognome"),
    ),
    "contract_date_notice": (
        ("Quando è stato firmato il contratto?", "contratto stipulato e sottoscritto in data __data__", "data_stipula"),
        ("Da quando è in vigore il contratto?", "il contratto decorre e ha efficacia dal __data__", "data_decorrenza"),
        ("Quando scade il contratto?", "durata del contratto fino alla scadenza del __data__", "data_scadenza"),
        ("Il contratto si rinnova automaticamente? Quando è il prossimo rinnovo?",
         "rinnovo tacito del contratto alla scadenza per un ulteriore periodo", "rinnovo"),
        ("Con quanto anticipo la Banca deve dare disdetta?", "disdetta della Banca con preavviso prima della scadenza",
         "preavviso_disdetta_banca"),
        ("Il fornitore può recedere prima della scadenza? Con che preavviso?",
         "recesso del fornitore con preavviso di giorni o mesi", "preavviso_recesso_fornitore"),
        ("Il contratto è stato prorogato?", "proroga ed estensione della durata del contratto", "proroga"),
        ("Il fornitore deve assisterci in caso di uscita?", "assistenza alla cessazione e transizione dei servizi",
         "assistenza_uscita"),
        ("Quali servizi svolge il fornitore?", "descrizione dei servizi forniti e funzione esternalizzata",
         "descrizione_servizio"),
        ("Qual è il numero del contratto?", "numero e riferimento del contratto", "riferimento_contrattuale"),
    ),
}


def genera_pratica(scenario: Scenario) -> tuple[dict[str, Any], list[RigaGold]]:
    """JSON della pratica (input di POST /index) e gold completo, con le righe ASSENTE."""
    documenti_json: list[dict[str, Any]] = []
    gold: list[RigaGold] = []
    for documento in documenti(scenario):
        dati, righe = impagina(documento, scenario.set_id)
        documenti_json.append(dati)
        gold.extend(righe)
    presenti = {(r.famiglia, r.campo) for r in gold}
    for famiglia, campi in CAMPI.items():
        for campo in campi:
            if (famiglia, campo) not in presenti:
                gold.append(RigaGold(scenario.set_id, famiglia, campo, ASSENTE, "", "", ASSENTE))
    sconosciuti = presenti - {(f, c) for f, campi in CAMPI.items() for c in campi}
    if sconosciuti:
        raise ValueError(f"campi non previsti dalle schede: {sorted(sconosciuti)}")
    ordine = {(f, c): i for i, (f, c) in enumerate((f, c) for f, campi in CAMPI.items() for c in campi)}
    gold.sort(key=lambda r: ordine[(r.famiglia, r.campo)])
    return {"caseID": scenario.set_id, "documents": documenti_json}, gold


def casi_domanda(scenario: Scenario) -> list[CasoDomanda]:
    """Casi "domanda" della pratica: uno per domanda di esempio delle schede."""
    return [
        CasoDomanda(scenario.set_id, famiglia, campo, domanda, query)
        for famiglia, voci in DOMANDE.items()
        for domanda, query, campo in voci
    ]


def genera(cartella: Path = CARTELLA) -> list[Path]:
    """Scrive le pratiche, gold.csv e domande.csv; restituisce i file scritti."""
    cartella.mkdir(parents=True, exist_ok=True)
    scritti: list[Path] = []
    gold: list[RigaGold] = []
    domande: list[CasoDomanda] = []
    for scenario in SCENARI:
        pratica, righe = genera_pratica(scenario)
        percorso = cartella / f"{scenario.set_id}.json"
        # Byte esatti con \n: write_text su Windows scriverebbe \r\n e il file non coinciderebbe più.
        percorso.write_bytes((json.dumps(pratica, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        scritti.append(percorso)
        gold.extend(righe)
        domande.extend(casi_domanda(scenario))
    scrivi_csv(cartella / "gold.csv", gold)
    scrivi_csv(cartella / "domande.csv", domande)
    return [*scritti, cartella / "gold.csv", cartella / "domande.csv"]


if __name__ == "__main__":
    for file in genera():
        print(file.name)
