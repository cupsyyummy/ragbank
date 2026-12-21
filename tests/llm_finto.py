"""Modelli linguistici FINTI per i test: nessuna chiamata di rete.

`LlmRegole` legge i passaggi nel prompt con regole su parole chiave scritte per i contratti
sintetici: prova la catena (ricerca, prompt, revisione, esito), NON la qualità di Gemini.
`LlmScriptato` restituisce risposte decise dal test.
"""

import json
import re

from fei_agent.llm import RispostaLLM

PAESI = ("Italia", "Spagna", "Francia", "Germania", "Paesi Bassi", "Irlanda", "Portogallo", "India", "Stati Uniti")
RE_PASSAGGIO = re.compile(r'<passaggio documento="([^"]*)" posizione="[^"]*">\n(.*?)\n</passaggio>', re.S)
RE_MARCATORE = re.compile(r"\[pag\. \d+\]\s*")


def _frasi(testo: str) -> list[str]:
    pulito = RE_MARCATORE.sub("", testo)
    return [f.strip() for f in re.split(r"(?<=\.)\s+(?=[A-Z])|\n", pulito) if f.strip()]


def _paesi(frase: str) -> list[str]:
    return [p for p in PAESI if p in frase]


class LlmRegole:
    """Estrazione a parole chiave sui passaggi del prompt."""

    nome_modello = "regole-finto"

    def __init__(self) -> None:
        self.prompt: list[str] = []

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        self.prompt.append(contenuto)
        if "COMPITO: PROPONI_QUERY" in contenuto:
            descrizione = re.search(r"DESCRIZIONE: (.*)", contenuto).group(1)  # type: ignore[union-attr]
            n = len(json.loads(re.search(r"QUERY GIÀ USATE: (.*)", contenuto).group(1)))  # type: ignore[union-attr]
            testo = json.dumps({"query": f"{descrizione} (tentativo {n + 1})"}, ensure_ascii=False)
            return RispostaLLM(testo, token_ingresso=len(contenuto) // 4, token_uscita=len(testo) // 4)
        frasi = [(d, f) for d, t in RE_PASSAGGIO.findall(contenuto) for f in _frasi(t)]
        if "COMPITO: GRUPPO" in contenuto:  # più campi in una chiamata: la stessa regola per ciascun campo
            nomi = re.findall(r"^CAMPO: (\w+)$", contenuto.split("PASSAGGI:")[0], re.M)
            campi = {n: self._regola(n, frasi) for n in nomi}
            testo = json.dumps({"campi": campi}, ensure_ascii=False)
            return RispostaLLM(testo, token_ingresso=len(contenuto) // 4, token_uscita=len(testo) // 4)
        campo = re.search(r"CAMPO: (\w+)", contenuto).group(1)  # type: ignore[union-attr]
        testo = json.dumps(self._regola(campo, frasi), ensure_ascii=False)
        return RispostaLLM(testo, token_ingresso=len(contenuto) // 4, token_uscita=len(testo) // 4)

    def _regola(self, campo: str, frasi: list[tuple[str, str]]) -> dict[str, object]:
        metodo = getattr(self, f"_{campo.lower()}", None)
        return metodo(frasi) if metodo else self._etichettato(campo.lower(), frasi)

    @staticmethod
    def _assente() -> dict[str, object]:
        return {"stato": "non_trovato", "valore": None, "citazioni": [], "alternative": []}

    @staticmethod
    def _fatto(valori: list[str], citazioni: list[tuple[str, str]]) -> dict[str, object]:
        return {
            "stato": "fatto", "valore": "; ".join(valori),
            "citazioni": [{"documento": d, "estratto": f} for d, f in citazioni], "alternative": [],
            "confidenza": "alta",
        }

    def _etichettato(self, campo: str, frasi: list[tuple[str, str]]) -> dict[str, object]:
        """Campi "Etichetta: valore.": un valore per documento; valori diversi in documenti diversi = conflitto."""
        from tests.fixtures.fei.contratti import ETICHETTE_ALTRE, ETICHETTE_CLAUSOLE, ETICHETTE_CONTATTI, ETICHETTE_CRITICITA

        etichetta = {**ETICHETTE_CRITICITA, **ETICHETTE_CONTATTI, **ETICHETTE_ALTRE, **ETICHETTE_CLAUSOLE}[campo]
        trovati: dict[str, tuple[str, str]] = {}  # documento -> (valore, frase)
        for documento, frase in frasi:
            if frase.startswith(f"{etichetta}: "):
                trovati.setdefault(documento, (frase[len(etichetta) + 2 : -1], frase))
        if not trovati:
            return self._assente()
        if len({v for v, _ in trovati.values()}) > 1:
            return {"stato": "conflitto", "valore": None, "citazioni": [], "alternative": [
                {"valore": v, "citazioni": [{"documento": d, "estratto": f}]} for d, (v, f) in trovati.items()]}
        documento, (valore, frase) = next(iter(trovati.items()))
        return self._fatto([valore], [(documento, frase)])

    def _rinnovo_automatico(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        valide = [(d, f) for d, f in frasi if "si rinnova tacitamente" in f]
        return self._fatto(["sì"], valide[:1]) if valide else self._assente()

    def _durata_rinnovo(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        trovate = [(d, f, m.group(1)) for d, f in frasi if (m := re.search(r"si rinnova tacitamente per periodi di (\w+ mesi)", f))]
        return self._fatto([trovate[0][2]], [(trovate[0][0], trovate[0][1])]) if trovate else self._assente()

    def _valutazione_cloud(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        """Evidenza di cloud dal testo del servizio (nessuna etichetta): SaaS, PaaS, IaaS o "cloud"."""
        valide = [(d, f) for d, f in frasi if re.search(r"\b(SaaS|PaaS|IaaS)\b|cloud", f)]
        return self._fatto(["sì"], valide[:1]) if valide else self._assente()

    def _service_countries(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        valide = [(d, f) for d, f in frasi if re.search(r"erogat|prestat|svolt|assistenza", f) and not re.search(r"dati|data center", f) and _paesi(f)]
        valori = list(dict.fromkeys(p for _, f in valide for p in _paesi(f)))
        return self._fatto(valori, valide) if valori else self._assente()

    def _data_locations(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        valide = [(d, f) for d, f in frasi if re.search(r"conservat|data center|risiedon|backup|disaster", f) and _paesi(f)
                  and not re.search(r"accede|accedere", f)]
        per_doc: dict[str, list[str]] = {}
        for d, f in valide:
            per_doc.setdefault(d, []).extend(p for p in _paesi(f) if p not in per_doc.get(d, []))
        if len({tuple(sorted(v)) for v in per_doc.values()}) > 1:
            alternative = [
                {"valore": "; ".join(v), "citazioni": [{"documento": d, "estratto": f} for dd, f in valide if dd == d]}
                for d, v in per_doc.items()
            ]
            return {"stato": "conflitto", "valore": None, "citazioni": [], "alternative": alternative}
        valori = list(dict.fromkeys(p for v in per_doc.values() for p in v))
        return self._fatto(valori, valide) if valori else self._assente()

    def _cloud_service_models(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        regole = (("SaaS", r"SaaS|Software as a Service"), ("PaaS", r"PaaS|Platform as a Service"), ("IaaS", r"IaaS|Infrastructure as a Service"))
        valori, citazioni = [], []
        for nome, regola in regole:
            for d, f in frasi:
                if re.search(regola, f):
                    valori.append(nome)
                    citazioni.append((d, f))
                    break
        return self._fatto(valori, citazioni) if valori else self._assente()

    def _cloud_deployment_models(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        regole = (("public", r"cloud pubblico"), ("private", r"cloud privato"), ("hybrid", r"cloud ibrido"), ("community", r"cloud di comunità"))
        valori, citazioni = [], []
        for nome, regola in regole:
            for d, f in frasi:
                if re.search(regola, f):
                    valori.append(nome)
                    citazioni.append((d, f))
                    break
        return self._fatto(valori, citazioni) if valori else self._assente()

    def _sensitive_data_transfer(self, frasi: list[tuple[str, str]]) -> dict[str, object]:
        """Sì se i dati stanno presso il fornitore (fuori dai locali della banca); no solo se restano nei locali."""
        no = [(d, f) for d, f in frasi if re.search(r"presso i locali del Committente", f)]
        if no:
            return self._fatto(["no"], no)
        si = [(d, f) for d, f in frasi if re.search(r"\bdati\b", f)
              and re.search(r"data center|conservat|risiedon|accede|accedere|regione cloud", f)]
        return self._fatto(["sì"], si) if si else self._assente()


class LlmScriptato:
    """Restituisce le risposte decise dal test, nell'ordine, ripetendo l'ultima."""

    nome_modello = "scriptato"

    def __init__(self, *risposte: str | dict[str, object]) -> None:
        self._risposte = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in risposte]
        self.chiamate = 0

    def genera_json(self, istruzioni: str, contenuto: str) -> RispostaLLM:
        testo = self._risposte[min(self.chiamate, len(self._risposte) - 1)]
        self.chiamate += 1
        return RispostaLLM(testo, token_ingresso=100, token_uscita=20)
