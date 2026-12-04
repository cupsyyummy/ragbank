# Taratura della ricerca (Fase 5, gold set sintetico)

Eseguita il 25/11/2026 con `python -m eval.taratura` (A24, A26). Modello Granite alla revisione
fissata (A23), float32, CPU. Dati: le 3 pratiche di `tests/fixtures/sintetico/` (522 chunk), 116
campi presenti in "form" e 105 casi "domanda" (le domande di esempio delle schede, con un nome di
gruppo neutro: nessuna preferenza per tipo, caso peggiore). Solo numeri aggregati.

## Distribuzione dei coseni (candidati senza filtro tau)

| Modalità | Chunk giusti: p10 / mediana / p90 | Chunk sbagliati: p10 / mediana / p90 |
| --- | --- | --- |
| form (k 3+3) | 0,870 / 0,893 / 0,915 (59) | 0,814 / 0,846 / 0,872 (1.602) |
| domanda (k 2+2) | 0,826 / 0,857 / 0,905 (117) | 0,783 / 0,821 / 0,855 (3.183) |

Il coseno separa, ma di poco: le distribuzioni si sovrappongono. Le query ufficiali, lunghe, hanno
coseni più alti delle query brevi delle domande: per questo tau è diversa per modalità.

## Griglia

k denso e k BM25 da 2 a 5; tau 0,80-0,89 (e nessun filtro); preferenza per tipo: k +0/+1/+2,
tau -0/-0,02/-0,04. 1.296 combinazioni.

| "form", per pratica | Recall | Chunk | Token stimati |
| --- | --- | --- | --- |
| k 2+2, nessun filtro | 100% | 153 | 15.500 |
| k 2+2, tau 0,86, nessuna preferenza | 96% (contacts 50%) | 84 | 9.200 |
| k 2+2, tau 0,87, tipo atteso tau -0,02 | 100% | 57 | 6.900 |
| **k 3+3, tau 0,87, tipo atteso k +1 e tau -0,02 (scelta)** | **100%** | **76** | **8.600** |
| k 2+2, tau 0,89, tipo atteso tau -0,04 | 100% | 35 | 4.800 |

| "domanda", per caso | Recall | Chunk | Token stimati |
| --- | --- | --- | --- |
| k 2+2, nessun filtro | 100% | 31 | 4.500 |
| **k 2+2, tau 0,80 (scelta)** | **99%** (contacts 92%) | **25** | **3.200** |
| k 2+2, tau 0,82 | 94% | 17 | 2.100 |
| k 2+2, tau 0,84 | 75% | 8 | 1.000 |

Varianti di canale (k 3+3, nessun filtro): solo denso, "form" 100% con 156 chunk e "domanda" 97%;
solo BM25, "form" 100% con 145 chunk e "domanda" 100% con 21 chunk.

Verifica dopo la revisione di fine fase (dati rigenerati, 111 casi "domanda" con le 3 domande di
Contacts aggiunte): "form" 100% (116/116), 76 chunk e 8.600 token per pratica; "domanda" 97,3%
(108/111; contacts 83%, cioè 3 casi persi su 18), 25 chunk e 3.300 token per caso.

Verifica del 25/11/2026, dopo aver rinominato i fornitori inventati con nomi palesemente fittizi
(dati rigenerati, stesso `CONFIG`): "form" 100% (116/116), 79 chunk e 8.800 token per pratica;
"domanda" 97,3% (108/111, contacts 83%), 25 chunk e 3.300 token per caso. Recall invariata. I casi
"domanda" usano un nome di gruppo neutro, quindi senza preferenza per l'allegato di governance.

## Scelta e limiti

- Scelta prudente: in "form" la recall resta al 100% con margine (cala da tau 0,88-0,89); la
  preferenza per tipo è decisiva per contacts. In "domanda" tau incide poco: il volume lo
  controlla k.
- Il gold sintetico è ottimista: documenti e query sono scritti dalla stessa mano con le stesse
  parole, i distrattori sono pochi e i campi stanno quasi sempre nei documenti del tipo atteso.
  Per questo BM25 da solo va così bene. I valori vanno ritarati in Fase 7 sul gold set reale.
- Con documenti reali i coseni possono spostarsi in blocco: una tau fissa a 0,87 è fragile. Se in
  Fase 7 la separazione resta così stretta, si valutano alternative (A24), per esempio una soglia
  relativa al coseno migliore del documento, da proporre prima di cambiare la decisione sul filtro.
