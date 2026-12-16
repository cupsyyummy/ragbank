"""Test della chat per caso e della pagina web locale: percorsi, sicurezza, isolamento, memoria."""

import json
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from core.config import CONFIG, Modalita
from fei_agent.campi import definizione_per_nome
from fei_agent.chat import ChatCaso, costruisci_contenuto_chat
from fei_agent.config import CONFIG_FEI
from fei_agent.guida import ErroreGuida, RegistroCasi
from fei_agent.llm import RispostaLLM
from fei_agent.web import Applicazione, crea_server
from tests.embedder_finto import EmbedderFinto
from tests.fixtures.fei.contratti import genera
from tests.llm_finto import LlmRegole

CONFIG_PROVA = {
    **CONFIG,
    Modalita.FORM: replace(CONFIG[Modalita.FORM], tau=-1.0),
    Modalita.DOMANDA: replace(CONFIG[Modalita.DOMANDA], tau=-1.0),
}
DEF_VUOTA = type("DefVuota", (), {"dato_personale": False})()
PORTA = 8765
INTESTAZIONI = {"host": f"127.0.0.1:{PORTA}", "origin": f"http://127.0.0.1:{PORTA}"}


class LlmChatFinto:
    """Estrae come LlmRegole; alla chat risponde con una frase scelta dal test e ricorda i prompt."""

    nome_modello = "chat-finto"

    def __init__(self, risposta: str = "Il campo risulta trovato nei documenti.") -> None:
        self._regole = LlmRegole()
        self.risposta = risposta
        self.prompt_chat: list[str] = []

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        if "STATO DEL CASO:" in contenuto:
            self.prompt_chat.append(contenuto)
            return RispostaLLM(json.dumps({"risposta": self.risposta}), 10, 5)
        return self._regole.genera_json(istruzioni, contenuto)


@pytest.fixture()
def contratti(tmp_path: Path) -> dict[int, list[Path]]:
    return genera(tmp_path / "contratti")


def nuova_app(tmp_path: Path, llm: LlmChatFinto | None = None) -> tuple[Applicazione, RegistroCasi, LlmChatFinto]:
    registro = RegistroCasi(tmp_path / "casi")
    modello = llm or LlmChatFinto()
    app = Applicazione(registro, EmbedderFinto, lambda: modello, CONFIG_FEI, {"config_ricerca": CONFIG_PROVA}, sincrona=True)
    return app, registro, modello


def chiama(app: Applicazione, metodo: str, percorso: str, dati: Any = None, corpo: bytes | None = None, extra: dict[str, str] | None = None):
    grezzo = corpo if corpo is not None else (json.dumps(dati).encode() if dati is not None else b"")
    r = app.gestisci(metodo, percorso, {**INTESTAZIONI, **(extra or {})}, grezzo, PORTA)
    return r.stato, (json.loads(r.corpo) if r.tipo.startswith("application/json") else r.corpo)


def caso_analizzato(app: Applicazione, file: Path) -> str:
    stato, caso = chiama(app, "POST", "/api/casi", {"etichetta": "Cliente Prova", "analista": "Analista Uno"})
    assert stato == 201
    case_id = caso["case_id"]
    stato, _ = chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=file.read_bytes(), extra={"x-nome-file": file.name})
    assert stato == 200
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/analizza", {})
    assert stato == 202 and caso["fase"] == "revisione" and not caso["analisi_in_corso"]
    return case_id


def test_flusso_completo_e_analista(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, _ = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    _, caso = chiama(app, "GET", f"/api/casi/{case_id}")
    assert caso["analista"] == "Analista Uno" and caso["stato_documento"] == "BOZZA"
    assert all(v["etichetta_modulo"] for v in caso["voci"])
    for v in caso["voci"]:
        azione = "non-trovato" if v["stato"] == "conflitto" else "conferma"
        assert chiama(app, "POST", f"/api/casi/{case_id}/campi/{v['campo']}/{azione}", {})[0] == 200
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/chiudi", {})
    assert stato == 200 and caso["fase"] == "bozza"
    stato, docx = chiama(app, "GET", f"/api/casi/{case_id}/bozza.docx")
    assert stato == 200 and docx[:2] == b"PK"
    assert registro.carica(case_id).analista == "Analista Uno"


def test_modifica_campo_e_errori_leggibili(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, _, _ = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/campi/SENSITIVE_DATA_TRANSFER/correggi", {"valore": "boh"})
    assert stato == 400 and "sì oppure no" in caso["errore"]
    assert chiama(app, "POST", f"/api/casi/{case_id}/campi/SENSITIVE_DATA_TRANSFER/correggi", {"valore": "no"})[0] == 200
    assert chiama(app, "POST", f"/api/casi/{case_id}/campi/NON_ESISTE/conferma", {})[1]["errore"] == "Campo sconosciuto."
    assert chiama(app, "POST", f"/api/casi/{case_id}/chiudi", {})[0] == 400  # mancano campi
    assert chiama(app, "POST", "/api/casi", {"etichetta": "  "})[0] == 400
    assert chiama(app, "POST", "/api/casi", corpo=b"non json")[1]["errore"] == "Richiesta non valida."


def test_sicurezza_host_origine_e_percorsi(tmp_path: Path) -> None:
    app, _, _ = nuova_app(tmp_path)
    assert app.gestisci("GET", "/api/casi", {"host": "evil.example"}, b"", PORTA).stato == 403
    assert app.gestisci("POST", "/api/casi", {"host": INTESTAZIONI["host"]}, b"{}", PORTA).stato == 403  # senza Origin
    assert app.gestisci("POST", "/api/casi", {**INTESTAZIONI, "origin": "http://evil.example"}, b"{}", PORTA).stato == 403
    assert chiama(app, "GET", "/api/casi/../../etc/passwd")[0] == 404
    assert chiama(app, "GET", "/api/casi/FEI-9999")[0] == 400  # caso inesistente
    assert chiama(app, "GET", "/")[0] == 200


def test_documento_non_valido_e_nomi_sicuri(tmp_path: Path) -> None:
    app, registro, _ = nuova_app(tmp_path)
    case_id = chiama(app, "POST", "/api/casi", {"etichetta": "C"})[1]["case_id"]
    stato, err = chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=b"x", extra={"x-nome-file": "a.txt"})
    assert stato == 400 and "PDF e Word" in err["errore"]
    assert chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=b"", extra={"x-nome-file": "a.pdf"})[0] == 400
    stato, caso = chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=b"%PDF", extra={"x-nome-file": "..%2F..%2Fx.pdf"})
    assert stato == 200
    assert [p.name for p in (registro.cartella(case_id) / "documenti").iterdir()] == ["x.pdf"]


def test_analisi_fallita_non_perde_il_caso(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    registro = RegistroCasi(tmp_path / "casi")

    def llm_rotto() -> LlmChatFinto:
        raise RuntimeError("chiave mancante")

    app = Applicazione(registro, EmbedderFinto, llm_rotto, CONFIG_FEI, {"config_ricerca": CONFIG_PROVA}, sincrona=True)
    case_id = chiama(app, "POST", "/api/casi", {"etichetta": "C"})[1]["case_id"]
    chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=contratti[1][0].read_bytes(), extra={"x-nome-file": "c.pdf"})
    _, caso = chiama(app, "POST", f"/api/casi/{case_id}/analizza", {})
    assert caso["fase"] == "documenti" and "RuntimeError" in caso["errore_analisi"] and "chiave" not in caso["errore_analisi"]
    assert chiama(app, "POST", f"/api/casi/{case_id}/chat", {"domanda": "ciao"})[0] == 400  # chat dopo l'analisi


def test_chat_memoria_e_prompt(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, llm = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    for n in range(CONFIG_FEI.chat_turni_nel_prompt + 3):
        stato, turni = chiama(app, "POST", f"/api/casi/{case_id}/chat", {"domanda": f"domanda numero {n}"})
        assert stato == 200
    assert len(turni) == 2 * (CONFIG_FEI.chat_turni_nel_prompt + 3)  # tutti salvati
    ultimo = llm.prompt_chat[-1]
    assert "domanda numero 10" in ultimo and "domanda numero 0" not in ultimo  # nel prompt solo gli ultimi turni
    assert "STATO DEL CASO" in ultimo and "BOZZA" in ultimo and "ANALISTA (dichiarazione)" in ultimo
    assert chiama(app, "GET", f"/api/casi/{case_id}/chat")[1] == turni  # la memoria sopravvive
    assert registro.carica(case_id).voci  # la chat non tocca i campi


def test_chat_isolata_per_caso_e_senza_dati_personali(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, llm = nuova_app(tmp_path)
    primo = caso_analizzato(app, contratti[1][0])
    secondo = caso_analizzato(app, contratti[2][0])
    chiama(app, "POST", f"/api/casi/{primo}/chat", {"domanda": "segreto-del-primo"})
    assert chiama(app, "GET", f"/api/casi/{secondo}/chat")[1] == []
    chiama(app, "POST", f"/api/casi/{secondo}/chat", {"domanda": "altra domanda"})
    assert "segreto-del-primo" not in llm.prompt_chat[-1]
    caso = registro.carica(primo)
    personale = next(v for v in caso.voci if (definizione_per_nome(v.campo) or DEF_VUOTA).dato_personale)
    personale.valore, personale.stato = "Mario Riservato", "fatto"
    assert "Mario Riservato" not in costruisci_contenuto_chat(caso, [], "x")  # contatti = dati personali


def test_chat_segnala_linguaggio_di_conformita_e_errori(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, llm = nuova_app(tmp_path, LlmChatFinto("L'esternalizzazione è conforme alla normativa."))
    case_id = caso_analizzato(app, contratti[1][0])
    turni = chiama(app, "POST", f"/api/casi/{case_id}/chat", {"domanda": "è conforme?"})[1]
    assert turni[-1]["segnalazioni"] == ["linguaggio_di_conformita_nella_risposta"]
    assert "conforme" not in turni[-1]["testo"] and "Non posso dare pareri" in turni[-1]["testo"]
    assert chiama(app, "POST", f"/api/casi/{case_id}/chat", {"domanda": "  "})[0] == 400
    assert chiama(app, "POST", f"/api/casi/{case_id}/chat", {"domanda": "x" * 5000})[0] == 400
    rotto = LlmChatFinto("")
    chat = ChatCaso(registro, registro.carica(case_id), rotto)
    with pytest.raises(ErroreGuida, match="risposta valida"):
        chat.rispondi("ancora")
    assert chat.turni()[-1].testo == "ancora"  # la domanda non si perde


def test_server_reale_su_porta_libera(tmp_path: Path) -> None:
    app, _, _ = nuova_app(tmp_path)
    server = crea_server(app, "127.0.0.1", 0, 1024 * 1024)
    porta = server.server_address[1]
    filo = threading.Thread(target=server.serve_forever, daemon=True)
    filo.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/casi") as r:
            assert json.loads(r.read()) == []
        richiesta = urllib.request.Request(
            f"http://127.0.0.1:{porta}/api/casi", data=b'{"etichetta":"Cliente"}', method="POST",
            headers={"Origin": f"http://127.0.0.1:{porta}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(richiesta) as r:
            assert r.status == 201 and json.loads(r.read())["case_id"] == "FEI-0001"
        cattiva = urllib.request.Request(f"http://127.0.0.1:{porta}/api/casi", data=b"{}", method="POST", headers={"Origin": "http://evil.example"})
        with pytest.raises(urllib.error.HTTPError) as errore:
            urllib.request.urlopen(cattiva)
        assert errore.value.code == 403
    finally:
        server.shutdown()
        server.server_close()


def test_riepilogo_chat_conflitto_personale_e_valore_dell_analista(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    from fei_agent.chat import riepilogo_caso

    app, registro, _ = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    caso = registro.carica(case_id)
    contatto = next(v for v in caso.voci if (definizione_per_nome(v.campo) or DEF_VUOTA).dato_personale)
    contatto.stato, contatto.valore = "conflitto", None
    contatto.alternative = [{"valore": "Mario Segreto", "citazioni": []}, {"valore": "Anna Riservata", "citazioni": []}]
    assert "Segreto" not in riepilogo_caso(caso) and "Riservata" not in riepilogo_caso(caso)
    chiama(app, "POST", f"/api/casi/{case_id}/campi/SENSITIVE_DATA_TRANSFER/correggi", {"valore": "no"})
    riga = next(r for r in riepilogo_caso(registro.carica(case_id)).splitlines() if "[SENSITIVE_DATA_TRANSFER]" in r)
    assert "dichiarato dall'analista, non documentato" in riga and "stato fatto" not in riga


def test_chat_config_zero_e_cronologia_rovinata(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, llm = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    cfg = replace(CONFIG_FEI, chat_turni_nel_prompt=0)
    chat = ChatCaso(registro, registro.carica(case_id), llm, cfg)
    chat.rispondi("prima")
    chat.rispondi("seconda")
    assert "prima" not in llm.prompt_chat[-1].split("CONVERSAZIONE RECENTE:")[1].split("DOMANDA")[0]
    (registro.cartella(case_id) / "chat.json").write_text("{rotto", encoding="utf-8")
    assert chat.turni() == [] and (registro.cartella(case_id) / "chat.json.rovinato").is_file()


def test_intestazioni_limiti_e_analista(tmp_path: Path) -> None:
    app, _, _ = nuova_app(tmp_path)
    server = crea_server(app, "127.0.0.1", 0, 1024)
    porta = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/") as r:
            assert r.headers["X-Frame-Options"] == "DENY" and "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
        import socket

        with socket.create_connection(("127.0.0.1", porta), timeout=5) as sock:  # Content-Length negativo
            sock.sendall(f"POST /api/casi HTTP/1.1\r\nHost: 127.0.0.1:{porta}\r\nContent-Length: -1\r\n\r\n".encode())
            assert b" 400 " in sock.recv(200)
        with socket.create_connection(("127.0.0.1", porta), timeout=5) as sock:  # non numerico
            sock.sendall(f"POST /api/casi HTTP/1.1\r\nHost: 127.0.0.1:{porta}\r\nContent-Length: abc\r\n\r\n".encode())
            assert b" 400 " in sock.recv(200)
    finally:
        server.shutdown()
        server.server_close()
    assert chiama(app, "POST", "/api/casi", {"etichetta": "C", "analista": "A" * 500})[0] == 400


def test_analisi_con_errori_del_modello_non_chiude_la_fase(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    class LlmQuotaFinita:
        nome_modello = "quota-finita"

        def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
            raise RuntimeError("429")

    app = Applicazione(RegistroCasi(tmp_path / "casi"), EmbedderFinto, LlmQuotaFinita, CONFIG_FEI, {"config_ricerca": CONFIG_PROVA}, sincrona=True)
    case_id = chiama(app, "POST", "/api/casi", {"etichetta": "C"})[1]["case_id"]
    chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=contratti[1][0].read_bytes(), extra={"x-nome-file": "c.pdf"})
    _, caso = chiama(app, "POST", f"/api/casi/{case_id}/analizza", {})
    assert caso["fase"] == "documenti" and "nessun campo" in caso["errore_analisi"] and not caso["voci"]


def _parti_estraibili() -> list[str]:
    from fei_agent.campi import DEFINIZIONI_TUTTE

    return [d.campo.value for d in DEFINIZIONI_TUTTE if d.famiglia == "corporate_parties" and not d.non_nei_contratti]


def test_analisi_di_una_sola_famiglia_e_rianalisi_dei_campi_aperti(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, llm = nuova_app(tmp_path)
    case_id = chiama(app, "POST", "/api/casi", {"etichetta": "C"})[1]["case_id"]
    chiama(app, "POST", f"/api/casi/{case_id}/documenti", corpo=contratti[1][0].read_bytes(), extra={"x-nome-file": "c.pdf"})
    chiama(app, "POST", f"/api/casi/{case_id}/analizza", {"famiglie": ["non_esiste"]})
    _, caso = chiama(app, "GET", f"/api/casi/{case_id}")
    assert caso["fase"] == "documenti" and "Famiglia" in caso["errore_analisi"]
    prima = chiama(app, "POST", f"/api/casi/{case_id}/analizza", {"famiglie": ["cloud_data_location"]})[1]
    assert prima["fase"] == "revisione" and prima["token"]["ingresso"] > 0
    parti = _parti_estraibili()
    assert all("non_analizzato" in v["segnalazioni"] for v in prima["voci"] if v["campo"] in parti)
    assert all(v["stato"] == "non_trovato" and not v["confermato"] for v in prima["voci"] if v["campo"] in parti)  # mai "no"
    interni = [v for v in prima["voci"] if v["campo"].startswith("int_")]
    assert interni and not any("non_analizzato" in v["segnalazioni"] for v in interni)  # i non-nei-contratti hanno il risultato standard
    assert chiama(app, "POST", f"/api/casi/{case_id}/campi/{parti[0]}/conferma", {})[0] == 400  # non analizzato: niente conferma a vuoto
    # decido due campi che la rianalisi riprenderebbe: uno scritto a mano, uno lasciato non trovato
    chiama(app, "POST", f"/api/casi/{case_id}/campi/{parti[0]}/correggi", {"valore": "Scelto dall'analista"})
    chiama(app, "POST", f"/api/casi/{case_id}/campi/{parti[1]}/non-trovato", {})
    prima_decisi = {v["campo"]: v for v in chiama(app, "GET", f"/api/casi/{case_id}")[1]["voci"] if v["campo"] in parti[:2]}
    chiama(app, "POST", f"/api/casi/{case_id}/rianalizza", {"famiglie": ["corporate_parties"]})
    _, dopo = chiama(app, "GET", f"/api/casi/{case_id}")
    assert not dopo["errore_analisi"] and dopo["token"]["ingresso"] > prima["token"]["ingresso"]  # i token si sommano
    per_nome = {v["campo"]: v for v in dopo["voci"]}
    assert all(per_nome[n] == prima_decisi[n] for n in parti[:2])  # i campi decisi sono identici
    riprese = [n for n in parti[2:] if "non_analizzato" not in per_nome[n]["segnalazioni"]]
    assert len(riprese) == len(parti) - 2  # gli altri campi della famiglia sono stati analizzati
    famiglie = {f["nome"]: f for f in dopo["famiglie"]}
    assert famiglie["corporate_parties"]["campi"] == len(parti) and "int_" not in " ".join(famiglie)
    assert dopo["riepilogo"]["decisi"] == 2 and dopo["riepilogo"]["scritti_dall_analista"] == 1
    # tutto deciso: niente da rianalizzare
    for v in dopo["voci"]:
        if not v["confermato"]:
            chiama(app, "POST", f"/api/casi/{case_id}/campi/{v['campo']}/non-trovato", {})
    chiama(app, "POST", f"/api/casi/{case_id}/rianalizza", {})
    _, fine = chiama(app, "GET", f"/api/casi/{case_id}")
    assert "rianalizzare" in fine["errore_analisi"] and fine["riepilogo"]["da_decidere"] == 0


def test_analisi_parziale_tiene_i_campi_riusciti_e_la_rianalisi_completa_gli_altri(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    class LlmFaltaUnGruppo(LlmChatFinto):
        """Gemini non risponde per il gruppo delle clausole, finché `guasto` è acceso."""

        guasto = True

        def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
            if self.guasto and "CAMPO: legge_applicabile" in contenuto:
                raise RuntimeError("503")
            return super().genera_json(istruzioni, contenuto)

    llm = LlmFaltaUnGruppo()
    app, registro, _ = nuova_app(tmp_path, llm)
    case_id = caso_analizzato(app, contratti[1][0])  # l'analisi riesce comunque
    _, caso = chiama(app, "GET", f"/api/casi/{case_id}")
    falliti = [v for v in caso["voci"] if "non_analizzato" in v["segnalazioni"] and any(s.startswith("errore_llm") for s in v["segnalazioni"])]
    assert falliti and caso["fase"] == "revisione"
    assert any(v["stato"] == "fatto" for v in caso["voci"])  # i campi riusciti restano
    assert all(not v["confermato"] and v["stato"] == "non_trovato" for v in falliti)
    assert chiama(app, "POST", f"/api/casi/{case_id}/campi/{falliti[0]['campo']}/conferma", {})[0] == 400  # mai un "non trovato" finto
    llm.guasto = False
    chiama(app, "POST", f"/api/casi/{case_id}/rianalizza", {})
    _, dopo = chiama(app, "GET", f"/api/casi/{case_id}")
    assert not dopo["errore_analisi"]
    assert not any("non_analizzato" in v["segnalazioni"] and v["campo"] in {f["campo"] for f in falliti} for v in dopo["voci"])


def test_chat_riprova_non_duplica_la_domanda_senza_risposta(tmp_path: Path, contratti: dict[int, list[Path]]) -> None:
    app, registro, llm = nuova_app(tmp_path)
    case_id = caso_analizzato(app, contratti[1][0])
    guasto = LlmChatFinto("")
    chat = ChatCaso(registro, registro.carica(case_id), guasto)
    with pytest.raises(ErroreGuida):
        chat.rispondi("quanti campi mancano?")
    assert [t.ruolo for t in chat.turni()] == ["analista"]  # la pagina mostra "Riprova"
    stato, turni = chiama(app, "POST", f"/api/casi/{case_id}/chat", {"domanda": "quanti campi mancano?"})
    assert stato == 200 and [t["ruolo"] for t in turni] == ["analista", "agente"]  # niente doppione


def test_vista_mostra_la_diagnostica_se_disponibile(tmp_path: Path) -> None:
    registro = RegistroCasi(tmp_path / "casi")
    app = Applicazione(registro, EmbedderFinto, LlmChatFinto, CONFIG_FEI, statistiche=lambda: {"chiamate": 3, "riuscite": 1, "errori": {"503": 2}})
    case_id = chiama(app, "POST", "/api/casi", {"etichetta": "C"})[1]["case_id"]
    assert chiama(app, "GET", f"/api/casi/{case_id}")[1]["diagnostica"]["errori"] == {"503": 2}
    senza, _, _ = nuova_app(tmp_path / "altro")
    altro = chiama(senza, "POST", "/api/casi", {"etichetta": "C"})[1]
    assert altro["diagnostica"] == {}
