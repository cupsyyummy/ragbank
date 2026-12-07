"""Documenti di una pratica sintetica: contenuto, valori del gold e casi difficili delle schede.

Nomi dei file come in docs/tipi_documento.md; la lettera dell'allegato cambia da pratica a pratica.
"""

import random

from eval.sintetico.blocchi import (
    Blocco,
    Caselle,
    Documento,
    Elenco,
    Indice,
    Modulo,
    NuovaPagina,
    Paragrafo,
    Riga,
    Tabella,
    Titolo,
    Valore,
)
from eval.sintetico.riempitivo import ARTICOLI_CONTRATTO, articoli, generatore, paragrafo
from eval.sintetico.scenari import LayoutContatti, Scenario

CP = "corporate_parties"
RC = "regulatory_criticality"
CL = "cloud_data_location"
CO = "contacts"
CD = "contract_date_notice"
SI_NO = ("Sì", "No")
INTESTAZIONE = "Banca Esempio S.p.A. - Uso interno - Centralino +39 000 9999999"


def v(famiglia: str, campo: str, valore: str, estratto: str | None = None) -> Valore:
    """Valore del gold; l'estratto predefinito è il valore stesso."""
    return Valore(famiglia, campo, valore, estratto if estratto is not None else valore)


def documenti(s: Scenario) -> list[Documento]:
    """Tutti i documenti della pratica, in ordine di caricamento."""
    casuale = generatore(s.seme)
    elenco = [
        contratto(s, casuale),
        condizioni_generali(s, casuale),
        descrizione_servizio(s, casuale),
        elenco_gruppo(s, casuale),
        polizza(s, casuale, 1),
        polizza(s, casuale, 2),
        informativa_sicurezza(s, casuale),
        nomina_responsabile(s, casuale),
        elenco_policy(s, casuale),
        diritti_accesso(s, casuale),
        inherent_risk(s, casuale),
        control_assessment(s, casuale),
        outsourcing_determination(s, casuale),
        compliance_determination(s, casuale),
        notifica_bce(s, casuale),
    ]
    if s.exit_plan:
        elenco.append(exit_plan(s, casuale))
    if s.contatti is not LayoutContatti.ASSENTE:
        elenco.append(governance(s, casuale))
    return elenco


def _allegato(s: Scenario, lettera: str, titolo: str) -> str:
    """Nome del file di un allegato; la forma del prefisso cambia da pratica a pratica (A32)."""
    lettere = "ABEFGHILMN"
    if s.set_id.endswith("2"):
        return f"Allegato {lettere.index(lettera) + 1} - {titolo}.pdf"
    if s.set_id.endswith("3"):
        return f"All. {chr(ord(lettera) + 1)} -{titolo}.pdf"
    return f"All. {lettera} - {titolo}.pdf"


def _id(s: Scenario, numero: int) -> str:
    """documentID stabile."""
    return f"{s.set_id}-DOC{numero:02d}"


# ---------------------------------------------------------------- contratto principale


def contratto(s: Scenario, casuale: random.Random) -> Documento:
    """Contratto di appalto di servizi: parti, durata, luoghi, subappalto, audit, comunicazioni."""
    art = _NumeratoreArticoli(stile_art=s.set_id.endswith("2"))
    blocchi: list[Blocco] = [Riga("CONTRATTO DI APPALTO DI SERVIZI")]
    if s.riferimento:
        blocchi.append(
            Riga(f"Contratto n. {s.riferimento}", (v(CD, "riferimento_contrattuale", s.riferimento),))
        )
    else:
        blocchi.append(Riga("Prot. n. 4521/2027 del registro contratti"))  # non è il riferimento
    blocchi += [Riga("TRA"), *_preambolo(s), Titolo("PREMESSE", None, False), *_premesse(s)]
    if not art.stile_art:
        blocchi += [NuovaPagina(), Titolo("INDICE", None, False), Indice(), NuovaPagina()]
    blocchi += art.titolo("Definizioni") + _definizioni(s)
    blocchi += art.titolo("Oggetto del contratto") + [
        Paragrafo(
            f"Il Fornitore si impegna a prestare in favore della Banca i servizi descritti "
            f"nell'Allegato B. La funzione esternalizzata è la {s.funzione}, come meglio "
            f"specificato nella documentazione tecnica.",
            (v(CD, "funzione_esternalizzata", s.funzione, f"La funzione esternalizzata è la {s.funzione}"),),
        )
    ]
    blocchi += art.riempitivo(casuale, ARTICOLI_CONTRATTO[:4])
    blocchi += art.titolo("Durata e recesso") + _durata(s)
    blocchi += art.riempitivo(casuale, ARTICOLI_CONTRATTO[4:7])
    blocchi += art.titolo("Luogo di esecuzione del servizio") + _luogo(s)
    if s.subfornitore:
        blocchi += art.titolo("Subappalto") + [_subappalto(s)]
    blocchi += art.titolo("Audit e diritti di accesso") + [_audit()]
    blocchi += art.riempitivo(casuale, ARTICOLI_CONTRATTO[7:11])
    blocchi += art.titolo("Protezione dei dati personali") + [
        Paragrafo(
            "Con la sottoscrizione dell'Allegato H il Fornitore è nominato Responsabile del "
            "trattamento ai sensi dell'art. 28 del Regolamento (UE) 2016/679 e opera secondo le "
            "istruzioni documentate della Banca."
        )
    ]
    blocchi += art.titolo("Comunicazioni") + [
        Paragrafo(
            "Tutte le comunicazioni relative al presente Contratto sono effettuate per iscritto "
            "a mezzo PEC agli indirizzi delle Parti indicati in epigrafe, ovvero agli altri "
            "indirizzi successivamente comunicati. Per la Banca: ufficio.contratti@pec.esempio.example; "
            "per il Fornitore: amministrazione@pec.fornitore.example."
        )
    ]
    blocchi += art.riempitivo(casuale, ARTICOLI_CONTRATTO[11:18])
    blocchi += art.titolo("Allegati") + [
        Elenco(
            (
                "Allegato A - Condizioni generali di appalto di servizi",
                "Allegato B - Descrizione del Servizio e SLA",
                "Allegato H - Nomina a responsabile del trattamento",
                "Allegato L - Exit Plan",
                "Allegato N - Oversight Governance",
            )
        )
    ]
    blocchi += [
        Riga("Per la Banca"), Riga(s.firmatario_banca),
        Riga("Per il Fornitore"), Riga(s.firmatario_fornitore),
    ]
    nome = f"Contratto di Appalto di Servizi {s.fornitore.replace('.', '')}.pdf"
    return Documento(_id(s, 1), nome, tuple(blocchi), INTESTAZIONE)


class _NumeratoreArticoli:
    """Numera gli articoli: "12." su due righe, oppure "Art. 12 -" su una riga."""

    def __init__(self, stile_art: bool) -> None:
        self.stile_art = stile_art
        self.numero = 0

    def titolo(self, testo: str) -> list[Blocco]:
        self.numero += 1
        if self.stile_art:
            return [Titolo(testo, f"Art. {self.numero} -", due_righe=False)]
        return [Titolo(testo.upper(), f"{self.numero}.")]

    def riempitivo(self, casuale: random.Random, titoli: tuple[str, ...]) -> list[Blocco]:
        blocchi: list[Blocco] = []
        for titolo in titoli:
            blocchi += self.titolo(titolo)
            for comma in range(1, casuale.randint(2, 4) + 1):
                testo = paragrafo(casuale, casuale.randint(2, 4)).testo
                blocchi.append(Paragrafo(f"{self.numero}.{comma} {testo}", rumore=comma % 2 == 0))
        return blocchi


def _preambolo(s: Scenario) -> list[Blocco]:
    """Parti del contratto: stesse etichette (sede, P.IVA) per banca e fornitore."""
    banca = (
        f"{s.banca}, con sede legale in {s.banca_sede}, iscritta al Registro delle Imprese di "
        f"Milano, codice fiscale e partita IVA {s.banca_piva}, in persona del legale "
        f"rappresentante pro tempore (di seguito la \"Banca\" o il \"Committente\")"
    )
    fornitore = (
        f"{s.fornitore}, con sede legale in {s.fornitore_sede}, {s.fornitore_paese}, iscritta al "
        f"Registro delle Imprese, codice fiscale e partita IVA {s.fornitore_piva}, in persona del "
        f"legale rappresentante pro tempore (di seguito il \"Fornitore\")"
    )
    return [
        Paragrafo(
            banca,
            (v(CP, "entita_firmataria", f"{s.banca}, Committente", f"{s.banca}, con sede legale in {s.banca_sede}"),),
        ),
        Riga("E"),
        Paragrafo(
            fornitore,
            (
                v(CP, "fornitore_denominazione", s.fornitore, f"{s.fornitore}, con sede legale in"),
                v(CP, "fornitore_sede", f"{s.fornitore_sede}, {s.fornitore_paese}",
                  f"con sede legale in {s.fornitore_sede}, {s.fornitore_paese}"),
                v(CP, "fornitore_identificativi", f"P.IVA {s.fornitore_piva}",
                  f"partita IVA {s.fornitore_piva}"),
            ),
        ),
    ]


def _premesse(s: Scenario) -> list[Blocco]:
    """Premesse: approvazione dell'organo e data prevista di firma."""
    blocchi: list[Blocco] = [
        Paragrafo(
            f"Premesso che il presente accordo è stato approvato dal {s.organo} della Banca con "
            f"delibera del {s.data_delibera}, nel rispetto della policy di esternalizzazione.",
            (v(CP, "organo_approvativo", f"{s.organo}, delibera del {s.data_delibera}",
               f"approvato dal {s.organo} della Banca con delibera del {s.data_delibera}"),),
        )
    ]
    if s.data_prevista_firma:
        blocchi.append(
            Paragrafo(
                f"La sottoscrizione del presente Contratto è prevista per il {s.data_prevista_firma}, "
                "a seguito del completamento delle verifiche interne.",
                (v(CD, "data_prevista_firma", s.data_prevista_firma,
                   f"è prevista per il {s.data_prevista_firma}"),),
            )
        )
    return blocchi


def _definizioni(s: Scenario) -> list[Blocco]:
    """Caso difficile: definizioni senza valore ed elenco del gruppo diverso dalle entità coperte."""
    gruppo = ", ".join(s.gruppo_banca[:-1]) + f" ed {s.gruppo_banca[-1]}"
    return [
        Paragrafo("\"Fornitore\": la società indicata in epigrafe."),
        Paragrafo(
            f"\"Società del Gruppo\": la Banca e le società da questa controllate, tra cui {gruppo}, "
            "che potranno aderire al presente contratto."
        ),
        Paragrafo(
            "\"Funzione critica o importante\": la funzione la cui interruzione pregiudicherebbe "
            "gravemente la continuità operativa, come definita dalla normativa applicabile."
        ),
    ]


def _durata(s: Scenario) -> list[Blocco]:
    """Articolo sulla durata: tre forme diverse, una per pratica (esempi A, B e D della scheda)."""
    if s.set_id.endswith("1"):
        return [
            Paragrafo(
                f"Il presente Contratto è stipulato in data {s.stipula_testo}, decorre dal "
                f"{s.decorrenza_testo} e ha efficacia fino al {s.scadenza_testo}, per una durata "
                "complessiva di 36 (trentasei) mesi.",
                (
                    v(CD, "data_stipula", s.stipula or "", f"è stipulato in data {s.stipula_testo}"),
                    v(CD, "data_decorrenza", s.decorrenza, f"decorre dal {s.decorrenza_testo}"),
                    v(CD, "data_scadenza", s.scadenza, f"ha efficacia fino al {s.scadenza_testo}"),
                    v(CD, "durata", s.durata, "per una durata complessiva di 36 (trentasei) mesi"),
                ),
            ),
            Paragrafo(
                "Alla scadenza il Contratto si rinnova tacitamente per periodi successivi di 12 "
                "(dodici) mesi, salvo disdetta da comunicarsi a mezzo PEC con un preavviso di "
                "almeno 90 giorni, se inviata dalla Banca, e di almeno 180 giorni, se inviata dal "
                "Fornitore, rispetto alla scadenza.",
                (
                    v(CD, "rinnovo", "sì", "si rinnova tacitamente per periodi successivi di 12"),
                    v(CD, "durata_rinnovo", "12 mesi", "periodi successivi di 12 (dodici) mesi"),
                    v(CD, "preavviso_disdetta_banca", "90 giorni",
                      "almeno 90 giorni, se inviata dalla Banca"),
                    v(CD, "preavviso_disdetta_fornitore", "180 giorni",
                      "almeno 180 giorni, se inviata dal Fornitore"),
                ),
            ),
            Paragrafo(
                "La Banca ha facoltà di recedere dal Contratto in qualsiasi momento con un preavviso "
                "di 60 giorni. Il Fornitore può recedere con un preavviso non inferiore a 6 mesi.",
                (
                    v(CD, "preavviso_recesso_banca", "60 giorni",
                      "recedere dal Contratto in qualsiasi momento con un preavviso di 60 giorni"),
                    v(CD, "preavviso_recesso_fornitore", "6 mesi",
                      "Il Fornitore può recedere con un preavviso non inferiore a 6 mesi"),
                ),
            ),
            Paragrafo(
                "In caso di cessazione, il Fornitore presta assistenza alla Banca per la transizione "
                "dei servizi per un periodo di 6 mesi.",
                (v(CD, "assistenza_uscita", "sì, 6 mesi",
                   "assistenza alla Banca per la transizione dei servizi per un periodo di 6 mesi"),),
            ),
        ]
    if s.set_id.endswith("2"):
        return [
            Paragrafo(
                f"Il presente accordo, sottoscritto in data {s.stipula_testo}, ha decorrenza dal "
                f"{s.decorrenza_testo} e termina il {s.scadenza_testo}, per una durata di 24 mesi. "
                "Salvo disdetta, si rinnova tra 1 anno alle medesime condizioni.",
                (
                    v(CD, "data_stipula", s.stipula or "", f"sottoscritto in data {s.stipula_testo}"),
                    v(CD, "data_decorrenza", s.decorrenza, f"ha decorrenza dal {s.decorrenza_testo}"),
                    v(CD, "data_scadenza", s.scadenza, f"termina il {s.scadenza_testo}"),
                    v(CD, "durata", s.durata, "per una durata di 24 mesi"),
                    v(CD, "rinnovo", "sì", "si rinnova tra 1 anno alle medesime condizioni"),
                    v(CD, "data_prossimo_rinnovo", "si rinnova tra 1 anno", "si rinnova tra 1 anno"),
                ),
            ),
            Paragrafo(
                "È facoltà della Banca recedere anticipatamente con un preavviso scritto di 3 mesi, "
                "senza oneri aggiuntivi.",
                (v(CD, "preavviso_recesso_banca", "3 mesi",
                   "recedere anticipatamente con un preavviso scritto di 3 mesi"),),
            ),
            Paragrafo(
                "Con atto integrativo sottoscritto dalle Parti è stata concordata una proroga di 6 "
                "mesi della durata del presente accordo.",
                (v(CD, "proroga", "6 mesi", "è stata concordata una proroga di 6 mesi"),),
            ),
            Paragrafo(
                "Alla cessazione del rapporto il Fornitore presta assistenza alla Banca per la "
                "migrazione dei servizi per un periodo di 12 mesi.",
                (v(CD, "assistenza_uscita", "sì, 12 mesi",
                   "assistenza alla Banca per la migrazione dei servizi per un periodo di 12 mesi"),),
            ),
        ]
    return [
        Paragrafo(
            f"Il Contratto decorre dal {s.decorrenza_testo} e scade il {s.scadenza_testo}, per una "
            "durata di 12 mesi. È escluso il rinnovo tacito; le Parti possono concordare per "
            "iscritto una proroga fino al 30/11/2028.",
            (
                v(CD, "data_decorrenza", s.decorrenza, f"Il Contratto decorre dal {s.decorrenza_testo}"),
                v(CD, "data_scadenza", s.scadenza, f"scade il {s.scadenza_testo}"),
                v(CD, "durata", s.durata, "per una durata di 12 mesi"),
                v(CD, "rinnovo", "no", "È escluso il rinnovo tacito"),
            ),
        ),
        Paragrafo(
            "La Banca può recedere in qualsiasi momento con un preavviso di 30 giorni. Il Fornitore "
            "può recedere con un preavviso di 90 giorni.",
            (
                v(CD, "preavviso_recesso_banca", "30 giorni",
                  "La Banca può recedere in qualsiasi momento con un preavviso di 30 giorni"),
                v(CD, "preavviso_recesso_fornitore", "90 giorni",
                  "Il Fornitore può recedere con un preavviso di 90 giorni"),
            ),
        ),
    ]


def _luogo(s: Scenario) -> list[Blocco]:
    """Località di erogazione e accesso remoto (esempio C della scheda Cloud)."""
    testo = f"Il servizio è gestito dalla sede operativa del Fornitore in {s.erogazione} (service location)."
    valori = [v(CL, "localita_erogazione", s.erogazione,
                f"dalla sede operativa del Fornitore in {s.erogazione}")]
    if s.accesso_remoto_da:
        da = "dalla" if s.accesso_remoto_da == "Spagna" else "dagli"
        estratto = f"può accedere da remoto ai sistemi {da} {s.accesso_remoto_da}"
        testo += (
            f" Il supporto di secondo livello {estratto}, previa autorizzazione del Committente e "
            "nel rispetto delle misure di sicurezza dell'Allegato H."
        )
        valori.append(v(CL, "accesso_remoto", "sì", estratto))
    return [Paragrafo(testo, tuple(valori))]


def _subappalto(s: Scenario) -> Paragrafo:
    """Subfornitore: non va confuso con il fornitore principale."""
    sub = s.subfornitore
    assert sub is not None
    estratto = f"della società {sub.nome}, con sede in {sub.citta}, {sub.paese}"
    return Paragrafo(
        f"Il Fornitore si avvale, per i servizi di {sub.ruolo}, {estratto}, in qualità di "
        "subfornitore, restando responsabile nei confronti della Banca dell'operato di questa.",
        (v(CP, "subfornitori", f"{sub.nome}, {sub.citta}, {sub.paese}, {sub.ruolo}", estratto),),
    )


def _audit() -> Paragrafo:
    """Obblighi regolamentari nel contratto (esempio D della scheda Regulatory)."""
    estratto = "garantisce alle autorità di vigilanza pieni diritti di accesso, audit e ispezione"
    return Paragrafo(
        "Qualora il Servizio supporti una funzione critica o importante ai sensi della normativa "
        f"applicabile, il Fornitore {estratto}, e non ricorre a sub-outsourcing senza il preventivo "
        "consenso scritto della Banca.",
        (v(RC, "obblighi_regolamentari", "Sì", estratto),),
    )


# ---------------------------------------------------------------- allegati


def condizioni_generali(s: Scenario, casuale: random.Random) -> Documento:
    """Condizioni generali: recesso diverso dal contratto e risoluzione (casi difficili)."""
    blocchi: list[Blocco] = [Riga("CONDIZIONI GENERALI DI SERVIZIO")]
    blocchi += articoli(casuale, ("Ambito di applicazione", "Obblighi del Committente", "Modalità di esecuzione",
                                  "Variazioni del servizio"), 1)
    blocchi += [
        Titolo("RECESSO", "5."),
        Paragrafo("Il Committente può recedere dal servizio con un preavviso di 30 giorni da comunicarsi per iscritto."),
        Titolo("RISOLUZIONE", "6."),
        Paragrafo(
            "Il Contratto si risolve di diritto in caso di inadempimento grave, previa diffida ad "
            "adempiere entro 15 giorni, o su richiesta dell'autorità di vigilanza."
        ),
    ]
    blocchi += articoli(casuale, ARTICOLI_CONTRATTO[:12], 7)
    return Documento(_id(s, 2), _allegato(s, "A", "Condizioni generali appalto di servizi"), tuple(blocchi), INTESTAZIONE)


def descrizione_servizio(s: Scenario, casuale: random.Random) -> Documento:
    """Descrizione del servizio e SLA: descrizione, funzione, tabelle dei livelli di servizio."""
    intestazione = f"Allegato B al Contratto n. {s.riferimento}" if s.riferimento else "Allegato B al Contratto"
    blocchi: list[Blocco] = [Riga("ALLEGATO TECNICO")]
    if s.riferimento:
        blocchi.append(Riga(intestazione, (v(CD, "riferimento_contrattuale", s.riferimento),)))
    else:
        blocchi.append(Riga(intestazione))
    blocchi += [
        Titolo("Descrizione dei servizi", "1.", due_righe=False),
        Paragrafo(
            f"Il Fornitore eroga in favore della Banca la {s.descrizione}, comprensiva di "
            "manutenzione e supporto tecnico agli utenti.",
            (v(CD, "descrizione_servizio", s.descrizione, f"Il Fornitore eroga in favore della Banca la {s.descrizione}"),),
        ),
        Titolo("Funzione esternalizzata", "2.", due_righe=False),
        Paragrafo(
            f"La funzione aziendale esternalizzata è la {s.funzione}.",
            (v(CD, "funzione_esternalizzata", s.funzione),),
        ),
        Titolo("Livelli di servizio", "3.", due_righe=False),
        Tabella(
            (
                ("Indicatore", "Soglia", "Misura"),
                ("Disponibilità", "99,5%", "mensile"),
                ("Presa in carico", "4 ore", "per ticket"),
                ("Risoluzione", "2 giorni", "per ticket"),
                ("Rapporto periodico", "trimestrale", "documento"),
            )
        ),
    ]
    blocchi += articoli(casuale, ("Modalità di erogazione", "Gestione delle richieste", "Manutenzione evolutiva",
                                  "Manutenzione correttiva", "Supporto agli utenti", "Monitoraggio",
                                  "Gestione dei rilasci", "Formazione", "Penali sui livelli di servizio",
                                  "Revisione dei livelli di servizio", "Reportistica"), 4)
    return Documento(_id(s, 3), _allegato(s, "B", "Descrizione del Servizio e SLA"), tuple(blocchi), INTESTAZIONE)


def elenco_gruppo(s: Scenario, casuale: random.Random) -> Documento:
    """Elenco delle società del gruppo: potenziali beneficiari, non entità coperte (difficile)."""
    righe = [("Società", "Sede", "Attività")]
    righe += [(nome, "Milano", "servizi finanziari") for nome in (s.banca, *s.gruppo_banca)]
    blocchi: list[Blocco] = [
        Riga("ELENCO DELLE SOCIETÀ DEL GRUPPO E DELLE SOCIETÀ BENEFICIARIE POTENZIALI"),
        Paragrafo("Le società elencate possono aderire al Contratto mediante lettera di adesione."),
        Tabella(tuple(righe)),
        paragrafo(casuale, 4),
    ]
    return Documento(_id(s, 4), _allegato(s, "E", "Elenco società del Gruppo Esempio e delle beneficiarie"), tuple(blocchi))


def polizza(s: Scenario, casuale: random.Random, numero: int) -> Documento:
    """Dichiarazione di assicurazione di una pagina."""
    blocchi: list[Blocco] = [
        Riga("Assicurazioni Fittizie S.p.A."),
        Riga("A chi di interesse"),
        Paragrafo(
            f"Si dichiara che {s.fornitore} è titolare di polizza di responsabilità civile "
            f"professionale n. RC-000{numero}, con massimale di euro 5.000.000,00 per sinistro, "
            "valida per l'anno in corso."
        ),
        paragrafo(casuale, 3),
    ]
    titolo = "Polizze assicurative - dichiarazione di assicurazione" if numero == 1 else (
        "Polizze assicurative - Dichiarazione di copertura"
    )
    return Documento(_id(s, 4 + numero), _allegato(s, "F", f"{titolo} 2026"), tuple(blocchi))


def informativa_sicurezza(s: Scenario, casuale: random.Random) -> Documento:
    """Informativa sui rischi per la sicurezza sul lavoro: parla di rischi, non di criticità."""
    blocchi: list[Blocco] = [Riga("INFORMATIVA SUI RISCHI SPECIFICI E SULLE MISURE DI PREVENZIONE")]
    blocchi += articoli(casuale, ("Rischi interferenziali", "Misure di prevenzione", "Gestione delle emergenze",
                                  "Dispositivi di protezione"), 1, (2, 3), maiuscolo=False)
    return Documento(_id(s, 7), _allegato(s, "G", "Informativa D.Lgs 81-08"), tuple(blocchi), INTESTAZIONE)


def nomina_responsabile(s: Scenario, casuale: random.Random) -> Documento:
    """Nomina a responsabile del trattamento: dati, luoghi, trasferimenti (scheda Cloud)."""
    blocchi: list[Blocco] = [
        Riga("ATTO DI NOMINA A RESPONSABILE DEL TRATTAMENTO"),
        Titolo("OGGETTO", "1."),
        Paragrafo(
            f"Con il presente atto la Banca, in qualità di Titolare, nomina {s.fornitore} "
            "Responsabile del trattamento dei dati personali connessi all'esecuzione del Contratto."
        ),
        Titolo("CATEGORIE DI DATI E INTERESSATI", "2."),
        Paragrafo("Il trattamento ha ad oggetto le seguenti categorie di dati:"),
        Elenco(
            s.categorie,
            tuple(v(CL, "categorie_dati", "; ".join(s.categorie), categoria) for categoria in s.categorie),
        ),
        Titolo("LUOGO DEL TRATTAMENTO", "3."),
        Paragrafo(
            f"Il Responsabile conserva e tratta i Dati Personali presso data center qualificati. Il "
            f"servizio è erogato in modalità {s.modello_servizio} su infrastruttura di {s.deployment}.",
            (
                v(CL, "modello_servizio", s.modello_servizio, f"erogato in modalità {s.modello_servizio}"),
                v(CL, "modello_deployment", s.deployment, f"su infrastruttura di {s.deployment}"),
            ),
        ),
        Paragrafo(
            f"La cloud region primaria è ubicata in {s.dati_primario}; il disaster recovery site è "
            f"ubicato in {s.dati_dr}, con replica asincrona dei dati e backup giornalieri.",
            (
                v(CL, "localizzazione_dati", f"Primario: {s.dati_primario}",
                  f"La cloud region primaria è ubicata in {s.dati_primario}"),
                v(CL, "localizzazione_dati", f"DR: {s.dati_dr}",
                  f"il disaster recovery site è ubicato in {s.dati_dr}"),
            ),
        ),
        Titolo("TRASFERIMENTI DI DATI", "4."),
        _trasferimenti(s),
        Titolo("MISURE DI SICUREZZA", "5."),
        Paragrafo(
            "Il Responsabile adotta misure tecniche e organizzative adeguate, tra cui cifratura dei "
            "dati (encryption at rest e in transit), gestione delle identità e degli accessi, "
            "segregazione dei tenant e logging degli accessi."
        ),
    ]
    blocchi += articoli(casuale, ("Obblighi del Responsabile", "Sub-responsabili", "Violazioni dei dati personali",
                                  "Diritti degli interessati", "Cancellazione e restituzione dei dati",
                                  "Verifiche del Titolare", "Registro dei trattamenti", "Durata della nomina"), 6)
    return Documento(_id(s, 8), _allegato(s, "H", "Nomina a responsabile del trattamento dei dati"), tuple(blocchi), INTESTAZIONE)


def _trasferimenti(s: Scenario) -> Paragrafo:
    """Trasferimento verso paesi terzi: no in due pratiche, sì nella terza."""
    if s.paese_trasferimento:
        estratto = f"È previsto il trasferimento di Dati Personali verso gli {s.paese_trasferimento}"
        testo = f"{estratto}, sulla base delle clausole contrattuali standard approvate dalla Commissione europea."
        return Paragrafo(testo, (v(CL, "trasferimento_internazionale", "sì", estratto),))
    estratto = "Non è previsto alcun trasferimento di Dati Personali verso paesi terzi"
    return Paragrafo(
        f"{estratto} (third country) al di fuori dello Spazio Economico Europeo.",
        (v(CL, "trasferimento_internazionale", "no", estratto),),
    )


def elenco_policy(s: Scenario, casuale: random.Random) -> Documento:
    """Elenco delle policy: cita le funzioni critiche o importanti senza classificare nulla."""
    blocchi: list[Blocco] = [
        Riga("ELENCO DELLE POLICY APPLICABILI AL FORNITORE"),
        Elenco(
            (
                "Policy di esternalizzazione delle funzioni critiche o importanti",
                "Policy sulla sicurezza delle informazioni",
                "Policy di continuità operativa",
                "Codice etico del Gruppo",
                "Policy antiriciclaggio",
            )
        ),
        paragrafo(casuale, 3),
    ]
    return Documento(_id(s, 9), _allegato(s, "I", "Elenco delle Policy Esempio applicabili al Fornitore"), tuple(blocchi))


def diritti_accesso(s: Scenario, casuale: random.Random) -> Documento:
    """Diritti di accesso, informazione e audit: secondo punto per gli obblighi regolamentari."""
    estratto = "consente alla Banca e alle autorità di vigilanza l'accesso ai locali, ai dati e ai sistemi"
    blocchi: list[Blocco] = [
        Riga("DIRITTI DI ACCESSO, DI INFORMAZIONE E DI AUDIT"),
        Titolo("ACCESSO E ISPEZIONI", "1."),
        Paragrafo(
            f"Il Fornitore {estratto}, anche per lo svolgimento di ispezioni e verifiche in loco.",
            (v(RC, "obblighi_regolamentari", "Sì", estratto),),
        ),
    ]
    blocchi += articoli(casuale, ("Informazioni periodiche", "Audit di terze parti", "Rimedi"), 2, (2, 3))
    return Documento(_id(s, 10), _allegato(s, "M", "Diritti di Accesso, di informazione e di audit"), tuple(blocchi))


def exit_plan(s: Scenario, casuale: random.Random) -> Documento:
    """Exit plan: strategia di uscita (Regulatory) e assistenza (contratto)."""
    estratto = "È presente un exit plan che prevede la reinternalizzazione"
    blocchi: list[Blocco] = [
        Riga("EXIT PLAN"),
        Caselle("Exit strategy", SI_NO, frozenset({0})),
        Paragrafo(
            f"{estratto} o il passaggio a un fornitore alternativo entro 12 mesi.",
            (v(RC, "sostituibilita_exit", "Sì", estratto),),
        ),
    ]
    blocchi += articoli(casuale, ("Fasi della migrazione", "Restituzione dei dati", "Ruoli e responsabilità"), 1, (2, 3))
    return Documento(_id(s, 16), _allegato(s, "L", "Exit Plan"), tuple(blocchi))


def governance(s: Scenario, casuale: random.Random) -> Documento:
    """Oversight governance: referente del fornitore in modulo o in tabella (scheda Contacts)."""
    blocchi: list[Blocco] = [Riga("OVERSIGHT GOVERNANCE"), *articoli(casuale, ("Comitato di governo",), 1, (2, 2))]
    if s.contatti is LayoutContatti.MODULO:
        tel1, tel2 = s.telefoni
        blocchi += [
            Titolo("Referente del Fornitore", None, False),
            Modulo("Nominativo", s.referente, (v(CO, "nome_cognome", s.referente),)),
            Modulo("Ruolo", s.ruolo, (v(CO, "ruolo", s.ruolo),)),
            Modulo("Recapito telefonico", f"{tel1} / cell. {tel2}",
                   (v(CO, "telefono", tel1), v(CO, "telefono", tel2))),
            Modulo("Casella e-mail", s.email, (v(CO, "email", s.email),)),
            Modulo("Sede del committente", s.sede_committente, (v(CO, "indirizzo", s.sede_committente),)),
        ]
    else:
        tel1, tel2 = s.telefoni
        blocchi += [
            Tabella(
                (
                    ("Funzione referente", "Nominativo", "Telefono", "E-mail"),
                    (s.ruolo, s.referente, tel1, s.email),
                    ("", "", tel2, ""),
                ),
                (v(CO, "ruolo", s.ruolo), v(CO, "nome_cognome", s.referente), v(CO, "telefono", tel1),
                 v(CO, "telefono", tel2), v(CO, "email", s.email)),
            ),
            Paragrafo(
                f"Sede del committente: {s.sede_committente}",
                (v(CO, "indirizzo", s.sede_committente),),
            ),
        ]
    blocchi += articoli(casuale, ("Riunioni periodiche", "Escalation"), 3, (2, 3))
    return Documento(_id(s, 17), _allegato(s, "N", "Oversight Governance"), tuple(blocchi))


# ---------------------------------------------------------------- documenti sul rischio (nomi inventati)


def inherent_risk(s: Scenario, casuale: random.Random) -> Documento:
    """Inherent Risk Questionnaire: classificazione, data e motivi della criticità."""
    stato = s.stati_fei[0]
    fei = (
        Caselle("Critical or Important Function (FEI)", SI_NO, frozenset({SI_NO.index(s.fei)}),
                (v(RC, "funzione_critica_importante", f"{s.fei} – {stato.lower()}",
                   "Critical or Important Function (FEI)"),)),
        Caselle("Stato della classificazione", ("Confermata", "Preliminare", "Proposta"),
                frozenset({("Confermata", "Preliminare", "Proposta").index(stato)})),
    )
    blocchi: list[Blocco] = [Riga("INHERENT RISK QUESTIONNAIRE"), Modulo("Fornitore", s.fornitore), *fei]
    if s.data_valutazione:
        blocchi.append(Modulo("Criticality assessment date", s.data_valutazione,
                              (v(RC, "data_valutazione_criticita", s.data_valutazione),)))
    primi = " ".join(s.motivi.split()[:8])
    blocchi.append(Modulo("Motivi della criticità", s.motivi, (v(RC, "motivi_criticita", s.motivi, primi),)))
    blocchi += articoli(casuale, ("Inherent risk assessment", "Concentration risk"), 1, (2, 3), maiuscolo=False)
    return Documento(_id(s, 11), "Inherent Risk Questionnaire.pdf", tuple(blocchi))


def control_assessment(s: Scenario, casuale: random.Random) -> Documento:
    """Control Assessment Questionnaire: risk rating e tabella dei controlli."""
    blocchi: list[Blocco] = [
        Riga("CONTROL ASSESSMENT QUESTIONNAIRE"),
        Tabella(
            (
                ("Controllo", "Esito", "Note"),
                ("Business continuity", "adeguato", "test annuale"),
                ("Access management", "adeguato", "revisione trimestrale"),
                ("Incident management", "da migliorare", "piano in corso"),
            )
        ),
        Modulo("Risk rating", s.risk_rating, (v(RC, "risk_rating", s.risk_rating),)),
    ]
    blocchi += articoli(casuale, ("Residual risk", "Remediation plan"), 1, (2, 3), maiuscolo=False)
    return Documento(_id(s, 12), "Control Assessment Questionnaire.pdf", tuple(blocchi))


def outsourcing_determination(s: Scenario, casuale: random.Random) -> Documento:
    """Outsourcing Determination: la classificazione può avere uno stato diverso dall'IRQ."""
    stato = s.stati_fei[1]
    testo = (
        f"Esito della determinazione: la funzione è classificata come critica o importante, con "
        f"classificazione {stato.lower()}."
        if s.fei == "Sì"
        else "Esito della determinazione: la funzione non è classificata come critica o importante."
    )
    estratto = "Esito della determinazione"
    blocchi: list[Blocco] = [
        Riga("OUTSOURCING DETERMINATION"),
        Paragrafo(testo, (v(RC, "funzione_critica_importante", f"{s.fei} – {stato.lower()}", estratto),)),
    ]
    blocchi += articoli(casuale, ("Scope of the arrangement", "Material outsourcing assessment"), 1, (2, 3),
                        maiuscolo=False)
    return Documento(_id(s, 13), "Outsourcing Determination.pdf", tuple(blocchi))


def compliance_determination(s: Scenario, casuale: random.Random) -> Documento:
    """Compliance Determination: non-core e time-critical; caselle vuote se non compilate."""
    domanda_core = (
        "La funzione rientra tra i non-core support service ai sensi dell'articolo 1(17) della "
        "Decisione BCE 2019/322?"
    )
    domanda_tc = "La funzione supporta operazioni time-critical o richiede permanent availability?"
    blocchi: list[Blocco] = [
        Riga("COMPLIANCE DETERMINATION"),
        Titolo("Non-core support service", "3."),
        _caselle_o_vuote(domanda_core, s.non_core, "servizio_non_core",
                         "non-core support service ai sensi dell'articolo 1(17)"),
        Titolo("Time-critical", "4."),
        _caselle_o_vuote(domanda_tc, s.time_critical, "time_critical", "supporta operazioni time-critical"),
    ]
    blocchi += articoli(casuale, ("Regulatory requirements", "Notification obligations"), 5, (2, 3),
                        maiuscolo=False)
    return Documento(_id(s, 14), "Compliance Determination.pdf", tuple(blocchi))


def _caselle_o_vuote(domanda: str, valore: str | None, campo: str, estratto: str) -> Caselle:
    """Caselle con la scelta marcata, o tutte vuote se la sezione non è compilata (ASSENTE)."""
    if valore is None:
        return Caselle(domanda, SI_NO, frozenset())
    return Caselle(domanda, SI_NO, frozenset({SI_NO.index(valore)}), (v(RC, campo, valore, estratto),))


def notifica_bce(s: Scenario, casuale: random.Random) -> Documento:
    """Bozza di notifica BCE: parti (Corporate) e tipo di notifica (Regulatory)."""
    intragruppo = v(CP, "relazione_intragruppo", "intra-group" if s.intragruppo else "esterno", "Accordo infragruppo")
    if s.notifica_in_modulo:
        blocchi: list[Blocco] = [Riga("NOTIFICA ALLA BCE - BOZZA"), Titolo("SEZIONE A - IDENTIFICAZIONE DELLE PARTI", None, False)]
        if s.tipo_notifica:
            blocchi.append(Modulo("Scope of outsourcing notification", s.tipo_notifica,
                                  (v(RC, "tipo_notifica_bce", s.tipo_notifica),)))
        blocchi += [
            Modulo("Istituzione notificante", s.banca, (v(CP, "istituzione_notificante", s.banca),)),
            Modulo("Legal entity receiving the service", "; ".join(s.entita_coperte),
                   (v(CP, "entita_coperte", "; ".join(s.entita_coperte)),)),
            Modulo("Service provider", s.fornitore, (v(CP, "fornitore_denominazione", s.fornitore),)),
        ]
        if s.lei:
            blocchi.append(Modulo("LEI del service provider", s.lei,
                                  (v(CP, "fornitore_identificativi", f"LEI {s.lei}", s.lei),)))
        if s.capogruppo:
            blocchi.append(Modulo("Capogruppo (ultimate parent)", s.capogruppo,
                                  (v(CP, "capogruppo_fornitore", s.capogruppo),)))
        blocchi.append(Caselle("Accordo infragruppo", SI_NO, frozenset({0 if s.intragruppo else 1}), (intragruppo,)))
    else:
        tipo = s.tipo_notifica or ""
        entita = " e ".join(s.entita_coperte)
        blocchi = [
            Riga("NOTIFICA ALLA BCE - BOZZA"),
            Paragrafo(
                f"La presente notifica è trasmessa da {s.banca} in qualità di istituzione notificante "
                f"e riguarda una {tipo.lower()} con il service provider {s.fornitore}.",
                (
                    v(CP, "istituzione_notificante", s.banca, f"trasmessa da {s.banca} in qualità di istituzione notificante"),
                    v(RC, "tipo_notifica_bce", tipo, tipo.lower()),
                    v(CP, "fornitore_denominazione", s.fornitore, f"con il service provider {s.fornitore}"),
                ),
            ),
            Paragrafo(
                f"Il servizio è ricevuto da {entita} (legal entity receiving the service).",
                (v(CP, "entita_coperte", "; ".join(s.entita_coperte), f"Il servizio è ricevuto da {entita}"),),
            ),
            Paragrafo(
                f"Il service provider appartiene al gruppo con capogruppo {s.capogruppo} ed è soggetto "
                f"alla vigilanza di {s.autorita}.",
                (
                    v(CP, "capogruppo_fornitore", s.capogruppo or "", f"capogruppo {s.capogruppo}"),
                    v(CP, "autorita_competente_fornitore", s.autorita or "", f"soggetto alla vigilanza di {s.autorita}"),
                ),
            ),
            Caselle("Accordo infragruppo", SI_NO, frozenset({0 if s.intragruppo else 1}), (intragruppo,)),
        ]
    blocchi += articoli(casuale, ("Description of the outsourced function", "Timeline"), 1, (2, 3), maiuscolo=False)
    return Documento(_id(s, 15), "Notifica BCE - bozza.pdf", tuple(blocchi))
