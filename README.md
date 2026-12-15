# RAG pratiche: ricerca dei passaggi per compilare i form

Servizio che indicizza le pratiche di outsourcing bancario (documenti italiani, già passati da OCR) e restituisce, per ogni famiglia di campi, i chunk di testo più rilevanti. Non usa un modello linguistico generativo: l'estrazione dei valori è fatta da un agente esterno, che riceve solo i passaggi trovati.

Specifica completa in [`docs/specifica.md`](docs/specifica.md). Stato di avanzamento in [`docs/stato.md`](docs/stato.md).

## Come funziona in breve

1. **Chunking**: il testo viene pulito (intestazioni, piè di pagina, indici), diviso in righe, paragrafi e clausole, e raggruppato in chunk di dimensione controllata.
2. **Indice**: per ogni documento si costruiscono un indice BM25 (ricerca per parole) e gli embedding dei chunk (ricerca per significato).
3. **Ricerca**: per ogni famiglia di campi e per ogni documento si cercano i top-k chunk con entrambi i metodi; i risultati vengono uniti, filtrati con una soglia sul coseno e deduplicati.

Le soglie e i valori `k` sono in `core/config.py`, non nel codice.

## Struttura

- `core/`: logica pura (input, chunking, tokenizzazione, indice, ricerca). Non dipende da Azure.
- `eval/`: valutazione su gold set sintetico, metriche e taratura.
- `tests/`: test automatici. Usano un embedder finto e non scaricano modelli.
- `docs/`: specifica, piano, stato, documentazione tecnica.
- `config/`: definizione delle famiglie di campi.

L'adattatore HTTP (Azure Functions) è previsto nella Fase 6 e non è ancora presente.

## Installazione

Richiede Python 3.11 o successivo.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

Per il modello di embedding reale serve anche `sentence-transformers` (già in `requirements.txt`); scarica PyTorch e il modello alla prima esecuzione.

## Agente FEI: pagina locale

Con il venv attivo, dalla cartella del repo (serve `GOOGLE_API_KEY`):

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:GOOGLE_API_KEY = "la-tua-chiave"
python -m fei_agent.web
```

Poi apri http://127.0.0.1:8765. Dettagli in `docs/fei_agent.md`.

## Test

```powershell
pytest
```

## Dati

I dati delle pratiche reali non sono nel repository (`data/real/` e `data/indici/` sono esclusi dal `.gitignore`). I test e il gold set usano solo dati sintetici in `tests/fixtures/`, con nomi e identificativi inventati.

## Licenza

Distribuito con licenza MIT. Vedi [`LICENSE`](LICENSE).
