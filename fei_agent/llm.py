"""Interfaccia del modello linguistico, sostituibile e falsificabile nei test. Adattatore Gemini."""

import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from fei_agent.config import CONFIG_FEI, ConfigFEI


@dataclass(frozen=True)
class RispostaLLM:
    """Testo restituito e token consumati."""

    testo: str
    token_ingresso: int
    token_uscita: int


class ModelloLinguistico(Protocol):
    """Una chiamata: istruzioni di sistema e contenuto; risposta in JSON."""

    @property
    def nome_modello(self) -> str:
        """Nome del modello usato."""
        ...

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        """Risposta JSON del modello."""
        ...


class ModelloGemini:
    """Adattatore per Google Gemini (SDK `google-genai`, importato solo qui).

    La chiave arriva dalla variabile d'ambiente GOOGLE_API_KEY (mai nel codice o nei file).
    """

    def __init__(self, cfg: ConfigFEI = CONFIG_FEI) -> None:
        from google import genai
        from google.genai import types

        chiave = os.environ.get("GOOGLE_API_KEY")
        if not chiave:
            raise RuntimeError("manca la variabile d'ambiente GOOGLE_API_KEY")
        self._cfg = cfg
        self._client = genai.Client(api_key=chiave, http_options=types.HttpOptions(timeout=cfg.timeout_llm_ms))

    @property
    def nome_modello(self) -> str:
        """Nome del modello Gemini configurato."""
        return self._cfg.modello_llm

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        """Chiama Gemini chiedendo JSON, temperatura 0."""
        from google.genai import types

        risposta = self._client.models.generate_content(
            model=self._cfg.modello_llm,
            contents=contenuto,
            config=types.GenerateContentConfig(
                system_instruction=istruzioni,
                response_mime_type="application/json",
                temperature=self._cfg.temperatura,
            ),
        )
        uso = risposta.usage_metadata
        return RispostaLLM(
            testo=risposta.text or "",
            token_ingresso=int(getattr(uso, "prompt_token_count", 0) or 0),
            token_uscita=int(getattr(uso, "candidates_token_count", 0) or 0)
            + int(getattr(uso, "thoughts_token_count", 0) or 0),  # il ragionamento è fatturato come uscita
        )


class ModelloConPause:
    """Avvolge un modello: pausa minima tra le chiamate e nuovi tentativi con attesa sugli errori del servizio.

    Il piano gratuito di Gemini ha un limite di richieste al minuto e risponde spesso 503/504: senza pause
    il caso fallisce a metà. Gli errori non ritentabili (es. chiave non valida) passano subito.
    `dormi` e `orologio` sono iniettabili: i test non aspettano davvero.
    """

    def __init__(
        self,
        modello: ModelloLinguistico,
        cfg: ConfigFEI = CONFIG_FEI,
        dormi: Callable[[float], None] = time.sleep,
        orologio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._modello = modello
        self._cfg = cfg
        self._dormi = dormi
        self._orologio = orologio
        self._lock = threading.Lock()  # una chiamata alla volta può prenotare il proprio turno
        self._prossima_ammessa = 0.0
        self._stat_lock = threading.Lock()
        self._chiamate = 0
        self._riuscite = 0
        self._errori: dict[str, int] = {}
        self._ultimo_errore = ""

    @property
    def nome_modello(self) -> str:
        """Nome del modello avvolto."""
        return self._modello.nome_modello

    def statistiche(self) -> dict[str, object]:
        """Chiamate fatte, riuscite ed errori per codice: la pagina le mostra mentre l'analisi è in corso."""
        with self._stat_lock:
            return {"chiamate": self._chiamate, "riuscite": self._riuscite, "errori": dict(self._errori), "ultimo_errore": self._ultimo_errore}

    def _registra(self, errore: Exception | None) -> None:
        with self._stat_lock:
            self._chiamate += 1
            if errore is None:
                self._riuscite += 1
                return
            codice = str(getattr(errore, "code", None) or getattr(errore, "status_code", None) or type(errore).__name__)
            self._errori[codice] = self._errori.get(codice, 0) + 1
            self._ultimo_errore = f"{codice}: {' '.join(str(errore).split())[:160]}"  # corto: niente testi dei contratti

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        """Una chiamata, con pausa minima e nuovi tentativi sugli errori ritentabili."""
        attesa = self._cfg.attesa_iniziale_errori_s
        for tentativo in range(1, max(1, self._cfg.tentativi_errori_servizio) + 1):
            self._aspetta_il_proprio_turno()
            try:
                risposta = self._modello.genera_json(istruzioni, contenuto)
                self._registra(None)
                return risposta
            except Exception as errore:
                self._registra(errore)
                if tentativo >= self._cfg.tentativi_errori_servizio or not self._ritentabile(errore):
                    raise
                self._dormi(min(self._indicata_dal_servizio(errore) or attesa, self._cfg.attesa_massima_errori_s))
                attesa *= 2
        raise AssertionError("irraggiungibile")  # pragma: no cover

    def _aspetta_il_proprio_turno(self) -> None:
        with self._lock:
            adesso = self._orologio()
            pausa = self._prossima_ammessa - adesso
            if pausa > 0:
                self._dormi(pausa)
                adesso = self._orologio()
            self._prossima_ammessa = adesso + self._cfg.pausa_minima_chiamate_s

    def _ritentabile(self, errore: Exception) -> bool:
        codice = getattr(errore, "code", None) or getattr(errore, "status_code", None)
        if codice == 429 and re.search(r"per ?day|daily", str(errore), re.IGNORECASE):
            return False  # quota GIORNALIERA finita: aspettare qualche secondo non serve, si riprova domani
        if isinstance(codice, int):
            return codice in self._cfg.codici_errore_ritentabili
        return self._errore_di_rete(errore)

    def _errore_di_rete(self, errore: Exception) -> bool:
        """Timeout o connessione caduta, senza codice HTTP: riconosciuti dal nome della classe (o delle sue madri)."""
        nomi = [classe.__name__.casefold() for classe in type(errore).__mro__]
        return any(parte in nome for nome in nomi for parte in self._cfg.nomi_errori_rete_ritentabili)

    @staticmethod
    def _indicata_dal_servizio(errore: Exception) -> float | None:
        """Attesa suggerita dal servizio nel messaggio di errore (es. "retry in 12.3s" o retryDelay '12s')."""
        trovato = re.search(r"retry(?:\s+in\s+|Delay\W{1,4})(\d+(?:\.\d+)?)\s*s\b", str(errore), re.IGNORECASE)
        return float(trovato.group(1)) if trovato else None
