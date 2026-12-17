"""Interfaccia a terminale della guida (adattatore sottile: tutta la logica è in `guida.py`).

Uso, con .venv attivo, HF_HUB_OFFLINE=1 e GOOGLE_API_KEY impostata:
    python -m fei_agent.cli_guida nuovo "Nome cliente" file1.pdf file2.docx [--agentico]
    python -m fei_agent.cli_guida riprendi FEI-0001
    python -m fei_agent.cli_guida elenco
I casi stanno in data/fei_casi/ (ignorata da git).
"""

import argparse
from pathlib import Path

from fei_agent.config import CONFIG_FEI
from fei_agent.guida import ErroreGuida, Fase, Guida, RegistroCasi, VoceCampo
from fei_agent.schemi import NON_TROVATO, Stato


def mostra(voce: VoceCampo) -> None:
    """Stampa un campo con valore, stato e citazioni."""
    print(f"\n== {voce.campo}  [{voce.stato}]")
    if voce.stato == Stato.CONFLITTO.value:
        for n, a in enumerate(voce.alternative, start=1):
            print(f"  {n}) {a['valore']}")
            for c in a["citazioni"]:
                print(f"       {c['documento']}, {c['posizione']}: \"{c['estratto']}\"")
    else:
        print(f"  valore: {voce.valore or NON_TROVATO}")
        for c in voce.citazioni:
            print(f"  {c['documento']}, {c['posizione']}: \"{c['estratto']}\"")
    for s in voce.segnalazioni:
        print(f"  attenzione: {s}")


def rivedi(guida: Guida) -> None:
    """Passa i campi uno alla volta: conferma, correggi, lascia non trovato (o scegli la fonte)."""
    while (voce := guida.prossimo()) is not None:
        mostra(voce)
        scelte = "[numero = scegli fonte] " if voce.stato == Stato.CONFLITTO.value else "[c = conferma] "
        risposta = input(f"{scelte}[m = scrivi valore] [n = lascia non trovato] > ").strip().casefold()
        try:
            if risposta.isdigit():
                guida.scegli_alternativa(voce.campo, int(risposta))
            elif risposta == "c":
                guida.conferma(voce.campo)
            elif risposta == "m":
                guida.correggi(voce.campo, input("valore > "))
            elif risposta == "n":
                guida.lascia_non_trovato(voce.campo)
            else:
                print("Scelta non valida.")
        except ErroreGuida as errore:
            print(errore)
    print("\n" + guida.chiudi_bozza())
    print(f"Bozza salvata in {guida.cartella_caso() / 'bozza.docx'} (e bozza.md)")


def analizza_e_rivedi(guida: Guida, agentico: bool) -> None:
    """Analizza i documenti (se serve) e fa la revisione. Un errore non perde il caso: si riprende."""
    from core.config import ConfigEmbedding
    from core.embedding import EmbedderSentenceTransformers
    from fei_agent.llm import ModelloConPause, ModelloGemini

    if guida.caso.fase == Fase.DOCUMENTI.value:
        print(f"Caso {guida.caso.case_id}: analizzo i documenti...")
        try:
            esito = guida.analizza(EmbedderSentenceTransformers(ConfigEmbedding()), ModelloConPause(ModelloGemini()), agentico)
        except ErroreGuida:
            raise
        except Exception as errore:  # niente traceback: potrebbe contenere percorsi o testi
            raise SystemExit(
                f"Analisi interrotta ({type(errore).__name__}). Il caso {guida.caso.case_id} è salvato: "
                f"riprendi con 'riprendi {guida.caso.case_id}'."
            ) from None
        print(f"Fatto: {esito.costi.token_ingresso} token in ingresso, {esito.costi.token_uscita} in uscita.")
        print(f"Bozza dell'agente (prima della tua revisione): {guida.cartella_caso() / 'bozza_agente.docx'}")
    if guida.caso.fase == Fase.REVISIONE.value:
        rivedi(guida)
    elif guida.caso.fase == Fase.BOZZA.value:
        print(guida.testo_bozza())


def main() -> None:
    """Comandi: nuovo, riprendi, elenco."""
    parser = argparse.ArgumentParser(description="Guida alla creazione di un caso FEI")
    sotto = parser.add_subparsers(dest="comando", required=True)
    nuovo = sotto.add_parser("nuovo")
    nuovo.add_argument("etichetta")
    nuovo.add_argument("file", nargs="+", type=Path)
    nuovo.add_argument("--agentico", action="store_true")
    riprendi = sotto.add_parser("riprendi")
    riprendi.add_argument("case_id")
    riprendi.add_argument("file", nargs="*", type=Path, help="altri documenti (solo se il caso è ancora nella fase documenti)")
    riprendi.add_argument("--agentico", action="store_true")
    sotto.add_parser("elenco")
    args = parser.parse_args()
    registro = RegistroCasi(CONFIG_FEI.radice_casi)
    if args.comando == "elenco":
        for case_id, etichetta, fase in registro.elenco():
            print(f"{case_id}  {etichetta}  ({fase})")
        return
    try:
        guida = Guida(registro, registro.nuovo(args.etichetta) if args.comando == "nuovo" else registro.carica(args.case_id))
        if args.file:
            for messaggio in guida.aggiungi_documenti(args.file):
                print(messaggio)
        if guida.caso.fase == Fase.DOCUMENTI.value and not guida.caso.documenti:
            raise SystemExit(f"Il caso {guida.caso.case_id} non ha documenti validi: aggiungili con 'riprendi {guida.caso.case_id} file...'.")
        analizza_e_rivedi(guida, args.agentico)
    except ErroreGuida as errore:
        raise SystemExit(str(errore)) from None


if __name__ == "__main__":
    main()
