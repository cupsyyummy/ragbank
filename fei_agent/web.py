"""Pagina web LOCALE della guida FEI (adattatore sottile: la logica sta in `guida.py` e `chat.py`).

Uso, con .venv attivo, HF_HUB_OFFLINE=1 e GOOGLE_API_KEY impostata:
    python -m fei_agent.web          # poi apri http://127.0.0.1:8765
Solo libreria standard (nessuna dipendenza nuova). Ascolta solo su questo computer, rifiuta richieste
con Host o Origin diversi (protezione da pagine di altri siti), nessun dato esce se non verso Gemini.
"""

import json
import re
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from core.embedding import Embedder
from fei_agent.anagrafica import RicercaFornitore
from fei_agent.campi import definizione_per_nome, etichetta_modulo
from fei_agent.chat import ChatCaso
from fei_agent.config import CONFIG_FEI, ConfigFEI
from fei_agent.gleif import RicercaGleif
from fei_agent.guida import ErroreGuida, Fase, Guida, RegistroCasi
from fei_agent.llm import ModelloLinguistico

PAGINA = Path(__file__).with_name("web_pagina.html")
RE_CASO = re.compile(r"/api/casi/(FEI-\d{4})(/.*)?", re.ASCII)
RE_CHAT = re.compile(r"/api/casi/(FEI-\d{4})/chat", re.ASCII)
RE_CAMPO = re.compile(r"/campi/(\w+)/(conferma|alternativa|correggi|non-trovato)", re.ASCII)


@dataclass
class Risposta:
    """Risposta HTTP già pronta."""

    stato: int
    tipo: str
    corpo: bytes
    intestazioni: dict[str, str] = field(default_factory=dict)


def _json(dati: Any, stato: int = 200) -> Risposta:
    return Risposta(stato, "application/json; charset=utf-8", json.dumps(dati, ensure_ascii=False).encode("utf-8"))


def _errore(messaggio: str, stato: int = 400) -> Risposta:
    return _json({"errore": messaggio}, stato)


class Applicazione:
    """Routing e stato dell'app: una sola persona, un computer. Le operazioni sul registro sono serializzate."""

    def __init__(
        self,
        registro: RegistroCasi,
        crea_embedder: Callable[[], Embedder],
        crea_llm: Callable[[], ModelloLinguistico],
        cfg: ConfigFEI = CONFIG_FEI,
        opzioni_analisi: dict[str, Any] | None = None,
        sincrona: bool = False,
        statistiche: Callable[[], dict[str, Any]] | None = None,
        ricerca: RicercaFornitore | None = None,
    ) -> None:
        self._ricerca = ricerca
        self._registro = registro
        self._crea_embedder = crea_embedder
        self._crea_llm = crea_llm
        self._cfg = cfg
        self._opzioni = opzioni_analisi or {}
        self._statistiche = statistiche
        self._sincrona = sincrona  # nei test l'analisi gira nella stessa richiesta
        self._lock = threading.RLock()
        self._in_analisi: set[str] = set()
        self._errori: dict[str, str] = {}
        self._lock_chat: dict[str, threading.Lock] = {}

    # ---- controlli di sicurezza

    def _host_ammessi(self, porta: int) -> set[str]:
        return {f"127.0.0.1:{porta}", f"localhost:{porta}"}

    def gestisci(self, metodo: str, percorso: str, intestazioni: dict[str, str], corpo: bytes, porta: int) -> Risposta:
        """Un'unica porta d'ingresso: controlli, routing, errori leggibili senza traceback."""
        host = intestazioni.get("host", "")
        if host not in self._host_ammessi(porta):
            return _errore("Host non ammesso.", 403)
        origine = intestazioni.get("origin")
        if metodo == "POST" and (origine is None or origine.removeprefix("http://") not in self._host_ammessi(porta)):
            return _errore("Origine non ammessa.", 403)
        try:
            chat = RE_CHAT.fullmatch(percorso.split("?")[0])
            if metodo == "POST" and chat:  # la chiamata al modello non deve fermare le altre richieste
                with self._lock_del_caso(chat.group(1)):
                    return self._chat(chat.group(1), str(_dati(corpo).get("domanda", "")))
            with self._lock:
                return self._instrada(metodo, percorso.split("?")[0], intestazioni, corpo)
        except ErroreGuida as errore:
            return _errore(str(errore))
        except Exception as errore:  # niente traceback: potrebbe contenere percorsi o testi dei contratti
            return _errore(f"Errore interno ({type(errore).__name__}).", 500)

    def _lock_del_caso(self, case_id: str) -> threading.Lock:
        with self._lock:
            return self._lock_chat.setdefault(case_id, threading.Lock())

    # ---- routing

    def _instrada(self, metodo: str, percorso: str, intestazioni: dict[str, str], corpo: bytes) -> Risposta:
        if metodo == "GET" and percorso == "/":
            return Risposta(200, "text/html; charset=utf-8", PAGINA.read_bytes())
        if percorso == "/api/casi":
            if metodo == "GET":
                return _json([{"case_id": c, "etichetta": e, "fase": f} for c, e, f in self._registro.elenco()])
            if metodo == "POST":
                dati = _dati(corpo)
                caso = self._registro.nuovo(str(dati.get("etichetta", "")), str(dati.get("analista", "")))
                return _json(self._vista(caso.case_id), 201)
        trovato = RE_CASO.fullmatch(percorso)
        if trovato:
            return self._caso(metodo, trovato.group(1), trovato.group(2) or "", intestazioni, corpo)
        return _errore("Percorso inesistente.", 404)

    def _caso(self, metodo: str, case_id: str, resto: str, intestazioni: dict[str, str], corpo: bytes) -> Risposta:
        if metodo == "GET" and resto == "":
            return _json(self._vista(case_id))
        if metodo == "GET" and resto == "/bozza.docx":
            return self._scarica(case_id, "bozza.docx")
        if metodo == "GET" and resto == "/bozza_agente.docx":
            return self._scarica(case_id, "bozza_agente.docx")
        if metodo == "GET" and resto == "/chat":
            return _json(self._turni(case_id))
        if metodo != "POST":
            return _errore("Metodo non ammesso.", 405)
        if case_id in self._in_analisi:
            return _errore("Analisi in corso: attendi la fine.", 409)
        guida = Guida(self._registro, self._registro.carica(case_id), self._cfg, self._ricerca)
        if resto == "/documenti":
            return self._carica_documento(guida, intestazioni, corpo)
        if resto == "/elenco-gruppo":
            guida.carica_elenco_gruppo(corpo)
            return _json(self._vista(case_id))
        if resto in ("/analizza", "/rianalizza"):
            dati = _dati(corpo)
            return self._avvia_analisi(guida, bool(dati.get("agentico", False)), _famiglie(dati), resto == "/rianalizza")
        if resto == "/chiudi":
            guida.chiudi_bozza()
            return _json(self._vista(case_id))
        campo = RE_CAMPO.fullmatch(resto)
        if campo:
            return self._modifica_campo(guida, campo.group(1), campo.group(2), _dati(corpo))
        return _errore("Percorso inesistente.", 404)

    # ---- operazioni

    def _modifica_campo(self, guida: Guida, nome: str, azione: str, dati: dict[str, Any]) -> Risposta:
        if azione == "conferma":
            guida.conferma(nome)
        elif azione == "alternativa":
            numero = dati.get("numero")
            if not isinstance(numero, int):
                raise ErroreGuida("Alternativa non valida.")
            guida.scegli_alternativa(nome, numero)
        elif azione == "correggi":
            guida.correggi(nome, str(dati.get("valore", "")), str(dati.get("fonte", "")))
        else:
            guida.lascia_non_trovato(nome)
        return _json(self._vista(guida.caso.case_id))

    def _carica_documento(self, guida: Guida, intestazioni: dict[str, str], corpo: bytes) -> Risposta:
        guida.aggiungi_documento_da_byte(unquote(intestazioni.get("x-nome-file", "documento")), corpo)
        return _json(self._vista(guida.caso.case_id))

    def _avvia_analisi(self, guida: Guida, agentico: bool, famiglie: list[str] | None, rianalisi: bool) -> Risposta:
        case_id = guida.caso.case_id
        fase_attesa = Fase.REVISIONE if rianalisi else Fase.DOCUMENTI
        if guida.caso.fase != fase_attesa.value:
            raise ErroreGuida(f"Operazione non disponibile: il caso è nella fase '{guida.caso.fase}'.")
        if not rianalisi and not guida.caso.documenti:
            raise ErroreGuida("Aggiungi almeno un documento prima di analizzare il caso.")
        self._errori.pop(case_id, None)
        self._in_analisi.add(case_id)
        lavoro = threading.Thread(target=self._analizza, args=(guida, agentico, famiglie, rianalisi), daemon=True)
        lavoro.start()
        if self._sincrona:
            lavoro.join()
        return _json(self._vista(case_id), 202)

    def _analizza(self, guida: Guida, agentico: bool, famiglie: list[str] | None, rianalisi: bool) -> None:
        case_id = guida.caso.case_id
        try:
            if rianalisi:
                guida.rianalizza(self._crea_embedder(), self._crea_llm(), agentico, famiglie, **self._opzioni)
            else:
                guida.analizza(self._crea_embedder(), self._crea_llm(), agentico, famiglie=famiglie, **self._opzioni)
        except ErroreGuida as errore:
            self._errori[case_id] = str(errore)
        except Exception as errore:  # il caso resta salvato com'era: si può riprovare
            self._errori[case_id] = f"Analisi interrotta ({type(errore).__name__}). Il caso è salvato: riprova."
        finally:
            self._in_analisi.discard(case_id)

    def _chat(self, case_id: str, domanda: str) -> Risposta:
        caso = self._registro.carica(case_id)
        if caso.fase == Fase.DOCUMENTI.value:
            raise ErroreGuida("La chat è disponibile dopo l'analisi dei documenti.")
        ChatCaso(self._registro, caso, self._crea_llm(), self._cfg).rispondi(domanda)
        return _json(self._turni(case_id))

    def _turni(self, case_id: str) -> list[dict[str, Any]]:
        caso = self._registro.carica(case_id)
        return [asdict(t) for t in ChatCaso(self._registro, caso, _SenzaModello(), self._cfg).turni()]

    def _scarica(self, case_id: str, nome: str) -> Risposta:
        percorso = self._registro.cartella(case_id) / nome
        if not percorso.is_file():
            return _errore("La bozza non è ancora disponibile.", 404)
        tipo = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        return Risposta(200, tipo, percorso.read_bytes(), {"Content-Disposition": f'attachment; filename="{case_id}_{nome}"'})

    def _vista(self, case_id: str) -> dict[str, Any]:
        """Caso per la pagina: voci con il testo ufficiale del modulo; i documenti solo per numero."""
        caso = self._registro.carica(case_id)
        guida = Guida(self._registro, caso, self._cfg, self._ricerca)
        voci = []
        for v in caso.voci:
            voce = asdict(v)
            voce["etichetta_modulo"] = etichetta_modulo(v.campo)
            definita = definizione_per_nome(v.campo)
            voce["opzioni"] = list(definita.opzioni) if definita is not None and definita.opzioni else []
            voci.append(voce)
        return {
            "case_id": caso.case_id,
            "etichetta": caso.etichetta,
            "analista": caso.analista,
            "fase": caso.fase,
            "stato_documento": caso.stato_documento,
            "documenti": len(caso.documenti),
            "voci": voci,
            "token": caso.token,
            "riepilogo": guida.riepilogo(),
            "famiglie": guida.famiglie(),
            "diagnostica": self._statistiche() if self._statistiche else {},
            "attesa_ms": self._cfg.web_attesa_ms,
            "analisi_in_corso": case_id in self._in_analisi,
            "errore_analisi": self._errori.get(case_id, ""),
        }


class _SenzaModello:
    """Segnaposto per leggere i turni salvati senza creare il modello."""

    nome_modello = "nessuno"

    def genera_json(self, istruzioni: str, contenuto: str) -> Any:
        raise RuntimeError("modello non disponibile")


def _famiglie(dati: dict[str, Any]) -> list[str] | None:
    """Famiglie scelte dalla pagina; assente = tutte."""
    scelte = dati.get("famiglie")
    if scelte is None:
        return None
    if not isinstance(scelte, list) or not all(isinstance(f, str) for f in scelte):
        raise ErroreGuida("Famiglia di campi non valida.")
    return scelte


def _dati(corpo: bytes) -> dict[str, Any]:
    if not corpo:
        return {}
    try:
        dati = json.loads(corpo.decode("utf-8"))
    except ValueError:
        raise ErroreGuida("Richiesta non valida.") from None
    if not isinstance(dati, dict):
        raise ErroreGuida("Richiesta non valida.")
    return dati


def crea_server(app: Applicazione, indirizzo: str, porta: int, max_byte: int) -> ThreadingHTTPServer:
    """Server HTTP che passa ogni richiesta all'applicazione. `porta` 0 = scelta libera (test)."""

    class Gestore(BaseHTTPRequestHandler):
        timeout = CONFIG_FEI.web_timeout_socket_s  # un client lento non tiene occupato il thread all'infinito

        def _servi(self, metodo: str) -> None:
            try:
                lunghezza = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                lunghezza = -1
            es_documento = self.path.split("?")[0].endswith("/documenti")
            limite = max_byte if es_documento else CONFIG_FEI.web_max_byte_json
            if lunghezza < 0:
                risposta = _errore("Richiesta non valida.", 400)
            elif lunghezza > limite:
                risposta = _errore("Il file è troppo grande.", 413)
            else:
                corpo = self.rfile.read(lunghezza) if lunghezza else b""
                intestazioni = {k.lower(): v for k, v in self.headers.items()}
                risposta = app.gestisci(metodo, self.path, intestazioni, corpo, self.server.server_address[1])
            self.send_response(risposta.stato)
            self.send_header("Content-Type", risposta.tipo)
            self.send_header("Content-Length", str(len(risposta.corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            for chiave, valore in risposta.intestazioni.items():
                self.send_header(chiave, valore)
            self.end_headers()
            self.wfile.write(risposta.corpo)

        def do_GET(self) -> None:  # noqa: N802 (nome imposto dalla libreria)
            self._servi("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._servi("POST")

        def log_message(self, formato: str, *argomenti: Any) -> None:  # niente log con percorsi
            return

    return ThreadingHTTPServer((indirizzo, porta), Gestore)


def main() -> None:
    """Avvia la pagina locale. Il modello di embedding e Gemini si caricano solo quando servono."""

    condivisi: dict[str, Any] = {}  # un solo modello di embedding e un solo ModelloConPause: la pausa vale tra tutte le richieste
    blocco = threading.Lock()

    def embedder() -> Embedder:
        from core.config import ConfigEmbedding
        from core.embedding import EmbedderSentenceTransformers

        with blocco:
            if "embedder" not in condivisi:
                condivisi["embedder"] = EmbedderSentenceTransformers(ConfigEmbedding())
            return condivisi["embedder"]

    def llm() -> ModelloLinguistico:
        from fei_agent.llm import ModelloConPause, ModelloGemini

        with blocco:
            if "llm" not in condivisi:
                condivisi["llm"] = ModelloConPause(ModelloGemini())
            return condivisi["llm"]

    cfg = CONFIG_FEI
    def statistiche() -> dict[str, Any]:
        modello = condivisi.get("llm")
        return modello.statistiche() if modello is not None else {}

    app = Applicazione(RegistroCasi(cfg.radice_casi), embedder, llm, cfg, statistiche=statistiche, ricerca=RicercaGleif(cfg))
    server = crea_server(app, cfg.web_indirizzo, cfg.web_porta, cfg.web_max_byte_documento)
    print(f"Apri http://{cfg.web_indirizzo}:{cfg.web_porta} (Ctrl+C per fermare)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
