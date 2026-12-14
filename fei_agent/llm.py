"""Interfaccia del modello linguistico, sostituibile e falsificabile nei test. Adattatore Gemini."""

import os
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
