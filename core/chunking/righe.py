"""Classificazione delle righe: titoli, etichette, elenchi, caselle, tabelle."""

import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field, replace

from core.chunking.geometria import stessa_altezza
from core.chunking.paragrafi import calcola_norma, nuovo_paragrafo
from core.chunking.tipi import RigaClassificata, TipoRiga
from core.config import ConfigChunking
from core.schemi import RigaNormalizzata

RE_CASELLA = re.compile(r"^\[(?: |x|X)\]")
RE_NUMERO_SOLO = re.compile(r"^(\d{1,3}\.|\d{1,3}(?:\.\d{1,2})+\.?)$")
RE_NUMERO_TITOLO = re.compile(r"^(\d{1,3})\.\s+(\S.*)$")
RE_SOTTOSEZIONE = re.compile(r"^(\d{1,3}(?:\.\d{1,2})+)\.?\s+(\S.*)$")
RE_ARTICOLO = re.compile(r"^art(?:icolo)?\.?\s*(\d{1,3})(?:\s*[-–—:.]\s*(.*))?$", re.IGNORECASE)
RE_ELENCO = re.compile(r"^(?:[-–—•*▪]\s+|\(?[a-zA-Z]\)\s+|\d{1,3}\)\s+)")
PUNTEGGIATURA_FINALE = (".", ";", ",", ":", "?", "!")
APOSTROFI = ("’", "‘", "´", "`", "ʼ")
TIPI_APERTI = frozenset({TipoRiga.TESTO})
TIPI_APERTI_TITOLO = frozenset({TipoRiga.TESTO, TipoRiga.VALORE})
TIPI_APERTI_CITAZIONE = frozenset(
    {TipoRiga.TESTO, TipoRiga.ELENCO, TipoRiga.CASELLA, TipoRiga.VALORE}
)

Esito = tuple[list[RigaClassificata], int]


@dataclass
class _Contesto:
    """Righe del documento e memoria della numerazione durante la scansione."""

    righe: Sequence[RigaNormalizzata] = field(repr=False)
    tabelle: dict[int, int]
    norma: float
    cfg: ConfigChunking
    ultimo_titolo: int = 0
    ultimo_elenco: int | None = None
    titoli_numerati: bool = False
    ultimo_tipo: TipoRiga | None = None

    def riga(self, indice: int) -> RigaNormalizzata | None:
        """Restituisce la riga all'indice, se esiste."""
        return self.righe[indice] if 0 <= indice < len(self.righe) else None

    def registra_titolo(self, numero: str) -> None:
        """Aggiorna lo stato; una sottosezione senza padre non fissa il numero principale."""
        if "." not in numero or self.ultimo_titolo > 0:
            self.ultimo_titolo = int(numero.split(".")[0])
        self.ultimo_elenco = None
        self.titoli_numerati = True


Gestore = Callable[[_Contesto, int], Esito | None]


def classifica_righe(
    righe: Sequence[RigaNormalizzata], cfg: ConfigChunking
) -> list[RigaClassificata]:
    """Assegna un ruolo a ogni riga, unendo titoli ed etichette su più righe."""
    contesto = _Contesto(righe, trova_tabelle(righe, cfg), calcola_norma(righe), cfg)
    risultato: list[RigaClassificata] = []
    indice = 0
    while indice < len(righe):
        classificate, consumate = _classifica_da(contesto, indice)
        risultato.extend(classificate)
        contesto.ultimo_tipo = classificate[-1].tipo
        indice += consumate
    return risultato


def _classifica_da(ctx: _Contesto, i: int) -> Esito:
    """Classifica la riga i e indica quante righe ha consumato."""
    riga = ctx.righe[i]
    if i in ctx.tabelle:
        return [RigaClassificata(riga, TipoRiga.TABELLA, gruppo_tabella=ctx.tabelle[i])], 1
    if RE_CASELLA.match(riga.testo):
        return [RigaClassificata(riga, TipoRiga.CASELLA)], 1
    affiancate = _coppie_affiancate(ctx, i)
    if affiancate is not None:
        return affiancate
    fine_etichetta = _fine_etichetta(ctx, i)
    if fine_etichetta is not None:
        return _coppia(ctx, i, fine_etichetta)
    gestori: tuple[Gestore, ...] = (_numero_solo, _numero_titolo, _sottosezione, _articolo)
    for gestore in gestori:
        esito = gestore(ctx, i)
        if esito is not None:
            return esito
    if RE_ELENCO.match(riga.testo):
        return [RigaClassificata(riga, TipoRiga.ELENCO)], 1
    if _e_titolo_maiuscolo(ctx, i):
        ctx.ultimo_titolo = 0
        ctx.ultimo_elenco = None
        return [RigaClassificata(riga, TipoRiga.TITOLO, livello=1)], 1
    return _testo(ctx, i)


def _testo(ctx: _Contesto, i: int) -> Esito:
    """Riga di testo; un nuovo paragrafo chiude l'eventuale elenco numerato."""
    riga = ctx.righe[i]
    precedente = ctx.riga(i - 1)
    if precedente is not None and nuovo_paragrafo(precedente, riga, ctx.norma, ctx.cfg):
        ctx.ultimo_elenco = None
    return [RigaClassificata(riga, TipoRiga.TESTO)], 1


def _coppia(ctx: _Contesto, i: int, fine: int) -> Esito:
    """Crea la coppia, unendo un'etichetta scritta su più righe."""
    testo = " ".join(riga.testo for riga in ctx.righe[i:fine])
    etichetta = replace(ctx.righe[i], testo=testo)
    coppia = [
        RigaClassificata(etichetta, TipoRiga.ETICHETTA),
        RigaClassificata(ctx.righe[fine], TipoRiga.VALORE),
    ]
    return coppia, fine - i + 1


def _coppie_affiancate(ctx: _Contesto, i: int) -> Esito | None:
    """Etichette sulla stessa riga, con i valori sulla riga sotto: accoppia per colonna."""
    etichette = _gruppo_stessa_altezza(ctx, i)
    numero = len(etichette)
    valori = _gruppo_stessa_altezza(ctx, i + numero)
    if numero < 2 or len(valori) != numero:
        return None
    if not all(_parte_di_etichetta(riga, ctx.cfg) for riga in etichette):
        return None
    if not all(riga.testo.startswith(":") for riga in valori):
        return None
    risultato: list[RigaClassificata] = []
    for etichetta, valore in zip(_per_colonna(etichette), _per_colonna(valori)):
        risultato.append(RigaClassificata(etichetta, TipoRiga.ETICHETTA))
        risultato.append(RigaClassificata(valore, TipoRiga.VALORE))
    return risultato, 2 * numero


def _gruppo_stessa_altezza(ctx: _Contesto, i: int) -> list[RigaNormalizzata]:
    """Righe consecutive da i che stanno alla stessa altezza."""
    prima = ctx.riga(i)
    if prima is None:
        return []
    gruppo = [prima]
    while (riga := ctx.riga(i + len(gruppo))) is not None and stessa_altezza(
        prima, riga, ctx.cfg.tolleranza_top_tabella
    ):
        gruppo.append(riga)
    return gruppo


def _per_colonna(righe: Sequence[RigaNormalizzata]) -> list[RigaNormalizzata]:
    """Ordina le righe da sinistra a destra."""
    return sorted(righe, key=lambda riga: riga.left or 0.0)


def _fine_etichetta(ctx: _Contesto, i: int) -> int | None:
    """Indice della riga di valore, se da i inizia un'etichetta."""
    if not _parte_di_etichetta(ctx.righe[i], ctx.cfg):
        return None
    limite = min(i + ctx.cfg.max_righe_etichetta + 1, len(ctx.righe))
    for fine in range(i + 1, limite):
        corrente = ctx.righe[fine]
        if corrente.testo.startswith(":"):
            return fine
        if not _continua_etichetta(ctx, fine):
            return None
    return None


def _continua_etichetta(ctx: _Contesto, j: int) -> bool:
    """La riga j continua l'etichetta solo se quella sopra è chiaramente incompleta."""
    precedente, corrente = ctx.righe[j - 1], ctx.righe[j]
    if not _parte_di_etichetta(corrente, ctx.cfg) or _ha_stacco(ctx, j - 1, j):
        return False
    if stessa_altezza(precedente, corrente, ctx.cfg.tolleranza_top_tabella):
        return False
    ultima = precedente.testo.split()[-1].casefold()
    return ultima in ctx.cfg.parole_sospese or ultima in ctx.cfg.parole_etichetta_composta


def _parte_di_etichetta(riga: RigaNormalizzata, cfg: ConfigChunking) -> bool:
    """Riga maiuscola che non inizia con un numero o con i due punti."""
    return riga.testo[0].isalpha() and e_maiuscola(riga.testo, cfg.min_lettere_etichetta)


def _numero_solo(ctx: _Contesto, i: int) -> Esito | None:
    """Gestisce un numero su riga propria, seguito dal titolo o dal testo della voce."""
    riga = ctx.righe[i]
    corrispondenza = RE_NUMERO_SOLO.match(riga.testo)
    if corrispondenza is None:
        return None
    successiva = ctx.riga(i + 1)
    if successiva is None or not _unibile_al_numero(ctx, i + 1) or _riga_aperta(ctx, i, ""):
        return [RigaClassificata(riga, TipoRiga.TESTO)], 1
    numero = corrispondenza.group(1).rstrip(".")
    if not _in_elenco(ctx, i, numero, successiva.testo):
        esito = _titolo_da_numero_solo(ctx, i, numero, successiva)
        if esito is not None:
            return esito
    if "." not in numero:
        ctx.ultimo_elenco = int(numero)
    return [_voce_con_numero(riga, successiva)], 2


def _titolo_da_numero_solo(
    ctx: _Contesto, i: int, numero: str, successiva: RigaNormalizzata
) -> Esito | None:
    """Titolo su due righe, oppure numero con la clausola che prosegue sotto."""
    riga = ctx.righe[i]
    testo = successiva.testo
    if not _numero_coerente(numero, testo, ctx):
        return None
    livello = numero.count(".") + 2
    if sembra_titolo(testo, ctx.cfg) and _resta_titolo(ctx, testo, i + 1):
        esteso = _titolo_esteso(ctx, f"{riga.testo} {testo}", testo, i + 2)
        if esteso is not None:
            unito, extra = esteso
            ctx.registra_titolo(numero)
            titolo = RigaClassificata(replace(riga, testo=unito), TipoRiga.TITOLO, livello)
            return [titolo], 2 + extra
    if testo[0].isupper() and (sembra_titolo(testo, ctx.cfg) or _e_sillabato(testo)):
        ctx.registra_titolo(numero)
        titolo = RigaClassificata(riga, TipoRiga.TITOLO, livello)
        return [titolo, RigaClassificata(successiva, TipoRiga.TESTO)], 2
    return None


def _unibile_al_numero(ctx: _Contesto, j: int) -> bool:
    """La riga dopo un numero o un articolo non può essere etichetta, casella, voce,
    tabella o un'altra riga numerata."""
    testo = ctx.righe[j].testo
    return (
        j not in ctx.tabelle
        and _fine_etichetta(ctx, j) is None
        and not RE_CASELLA.match(testo)
        and not RE_ELENCO.match(testo)
        and not _e_numerazione(testo, ctx.cfg)
    )


def _e_numerazione(testo: str, cfg: ConfigChunking) -> bool:
    """Vero per un numero di titolo o di articolo; "12.50 euro" è una quantità."""
    if any(schema.match(testo) for schema in (RE_NUMERO_SOLO, RE_NUMERO_TITOLO, RE_ARTICOLO)):
        return True
    sottosezione = RE_SOTTOSEZIONE.match(testo)
    if sottosezione is None:
        return False
    resto = sottosezione.group(2)
    return resto[0].isupper() and not _inizia_con_unita(resto, cfg)


def _voce_con_numero(riga: RigaNormalizzata, successiva: RigaNormalizzata) -> RigaClassificata:
    """Voce di elenco: la seconda riga resta separata, così conserva posizione e pagina."""
    return RigaClassificata(riga, TipoRiga.ELENCO, seconda=successiva)


def _numero_titolo(ctx: _Contesto, i: int) -> Esito | None:
    """Distingue "N. TITOLO" da una clausola numerata o da una voce di elenco."""
    riga = ctx.righe[i]
    corrispondenza = RE_NUMERO_TITOLO.match(riga.testo)
    if corrispondenza is None:
        return None
    numero, resto = int(corrispondenza.group(1)), corrispondenza.group(2)
    if _riga_aperta(ctx, i, resto):
        return [RigaClassificata(riga, TipoRiga.TESTO)], 1
    titolabile = (
        (sembra_titolo(resto, ctx.cfg) or _e_sillabato(resto))
        and numero > ctx.ultimo_titolo
        and not _e_voce_di_lista(ctx, i, numero, resto)
    )
    esteso = None
    if titolabile and sembra_titolo(resto, ctx.cfg) and _resta_titolo(ctx, resto, i):
        esteso = _titolo_esteso(ctx, riga.testo, resto, i + 1)
    if esteso is not None:
        testo, extra = esteso
        ctx.registra_titolo(str(numero))
        return [RigaClassificata(replace(riga, testo=testo), TipoRiga.TITOLO, 2)], 1 + extra
    if titolabile and resto[0].isupper():
        ctx.registra_titolo(str(numero))
        return _numero_e_corpo(riga, f"{numero}.", resto, 2), 1
    ctx.ultimo_elenco = numero
    return [RigaClassificata(riga, TipoRiga.ELENCO)], 1


def _sottosezione(ctx: _Contesto, i: int) -> Esito | None:
    """Gestisce "4.2 Titolo" e la clausola numerata "4.2 Il testo della clausola."."""
    riga = ctx.righe[i]
    corrispondenza = RE_SOTTOSEZIONE.match(riga.testo)
    if corrispondenza is None:
        return None
    numero, resto = corrispondenza.group(1), corrispondenza.group(2)
    if (
        _riga_aperta(ctx, i, resto)
        or not _numero_coerente(numero, resto, ctx)
        or _inizia_con_unita(resto, ctx.cfg)
    ):
        return None
    livello = numero.count(".") + 2
    esteso = None
    if sembra_titolo(resto, ctx.cfg) and _resta_titolo(ctx, resto, i):
        esteso = _titolo_esteso(ctx, riga.testo, resto, i + 1)
    if esteso is not None:
        testo, extra = esteso
        ctx.registra_titolo(numero)
        return [RigaClassificata(replace(riga, testo=testo), TipoRiga.TITOLO, livello)], 1 + extra
    if not resto[0].isupper():
        return None
    ctx.registra_titolo(numero)
    return _numero_e_corpo(riga, numero, resto, livello), 1


def _inizia_con_unita(resto: str, cfg: ConfigChunking) -> bool:
    """Vero per "12.50 euro": il numero è una quantità, non una sottosezione."""
    return resto.split()[0].casefold().strip(".,;") in cfg.parole_unita


def _numero_e_corpo(
    riga: RigaNormalizzata, numero: str, resto: str, livello: int
) -> list[RigaClassificata]:
    """Clausola numerata: il numero fa da titolo e la frase resta intera nel testo."""
    titolo = RigaClassificata(replace(riga, testo=numero), TipoRiga.TITOLO, livello)
    return [titolo, RigaClassificata(replace(riga, testo=resto), TipoRiga.TESTO)]


def _articolo(ctx: _Contesto, i: int) -> Esito | None:
    """Gestisce "Articolo 4 – Titolo" e "Articolo 4" con il titolo sulla riga dopo."""
    riga = ctx.righe[i]
    corrispondenza = RE_ARTICOLO.match(riga.testo)
    if corrispondenza is None or _e_citazione(ctx, i):
        return None
    numero, resto = corrispondenza.group(1), corrispondenza.group(2)
    if int(numero) <= ctx.ultimo_titolo or (resto and not sembra_titolo(resto, ctx.cfg)):
        return None
    if not resto and _continua(ctx, i):  # "Art. 5" / "comma 2 si applica." è una citazione
        return None
    ctx.registra_titolo(numero)
    if resto:
        return _articolo_con_resto(ctx, i, corrispondenza.start(2), resto)
    successiva = ctx.riga(i + 1)
    if (
        successiva is not None
        and sembra_titolo(successiva.testo, ctx.cfg)
        and _unibile_al_numero(ctx, i + 1)
        and _resta_titolo(ctx, successiva.testo, i + 1)
    ):
        unito = f"{riga.testo} – {successiva.testo}"
        esteso = _titolo_esteso(ctx, unito, successiva.testo, i + 2)
        if esteso is not None:
            testo, extra = esteso
            return [RigaClassificata(replace(riga, testo=testo), TipoRiga.TITOLO, 2)], 2 + extra
    return [RigaClassificata(riga, TipoRiga.TITOLO, livello=2)], 1


def _articolo_con_resto(ctx: _Contesto, i: int, inizio_resto: int, resto: str) -> Esito:
    """"Articolo N – Titolo", esteso alle righe maiuscole; una parola spezzata va nel testo."""
    riga = ctx.righe[i]
    esteso = _titolo_esteso(ctx, riga.testo, resto, i + 1)
    if esteso is not None:
        testo, extra = esteso
        return [RigaClassificata(replace(riga, testo=testo), TipoRiga.TITOLO, 2)], 1 + extra
    intestazione = riga.testo[:inizio_resto].rstrip(" -–—:.")
    titolo = RigaClassificata(replace(riga, testo=intestazione), TipoRiga.TITOLO, 2)
    return [titolo, RigaClassificata(replace(riga, testo=resto), TipoRiga.TESTO)], 1


def _e_citazione(ctx: _Contesto, i: int) -> bool:
    """Vero per un riferimento ad articolo che prosegue una frase aperta."""
    riga = ctx.righe[i]
    if _riga_aperta(ctx, i, riga.testo):
        return True
    return riga.testo[0].islower() and _riga_aperta(ctx, i, "", TIPI_APERTI_CITAZIONE)


def _riga_aperta(
    ctx: _Contesto, i: int, resto: str, tipi: Collection[TipoRiga] = TIPI_APERTI
) -> bool:
    """Vero se la riga prosegue una frase rimasta aperta: non può essere un titolo."""
    precedente = ctx.riga(i - 1)
    if precedente is None or ctx.ultimo_tipo not in tipi:
        return False
    if resto and e_maiuscola(resto, ctx.cfg.min_lettere_maiuscole):
        return False
    return not nuovo_paragrafo(precedente, ctx.righe[i], ctx.norma, ctx.cfg)


def _resta_titolo(ctx: _Contesto, testo: str, j: int) -> bool:
    """Il testo della riga j resta titolo se è maiuscolo, breve o non prosegue sotto."""
    return (
        e_maiuscola(testo, ctx.cfg.min_lettere_maiuscole)
        or _e_titolo_breve(testo, ctx.cfg)
        or not _continua(ctx, j)
    )


def _e_titolo_breve(testo: str, cfg: ConfigChunking) -> bool:
    """Poche parole, con iniziale maiuscola, che non iniziano come una frase.

    "Definizioni" è un titolo breve; "Il contraente" e "bonifico" no.
    """
    parole = testo.split()
    if not parole or len(parole) > cfg.max_parole_titolo_breve:
        return False
    lettere = [carattere for carattere in parole[0] if carattere.isalnum()]
    if not lettere or not lettere[0].isupper():  # «Definizioni» e (Oggetto) contano
        return False
    prima = parole[0].casefold().strip("«»\"()[]")
    for apostrofo in APOSTROFI:
        prima = prima.replace(apostrofo, "'")
    if "'" in prima:
        prima = prima.split("'")[0] + "'"
    return prima not in cfg.parole_inizio_frase


def _continua(ctx: _Contesto, j: int) -> bool:
    """Vero se la riga dopo j prosegue la frase in minuscolo."""
    successiva = ctx.riga(j + 1)
    return (
        successiva is not None
        and successiva.testo[0].islower()
        and not _ha_stacco(ctx, j, j + 1)
    )


def _ha_stacco(ctx: _Contesto, a: int, b: int) -> bool:
    """Vero se tra due righe c'è uno spazio verticale oltre la norma."""
    prima, seconda = ctx.righe[a], ctx.righe[b]
    if prima.testo.endswith(PUNTEGGIATURA_FINALE):
        prima = replace(prima, testo="x")
    return nuovo_paragrafo(prima, seconda, ctx.norma, ctx.cfg)


def _estendi_titolo(ctx: _Contesto, testo: str, base: str, j: int) -> tuple[str, int]:
    """Unisce a un titolo maiuscolo le righe maiuscole che lo continuano."""
    if not e_maiuscola(base, ctx.cfg.min_lettere_maiuscole):
        return testo, 0
    extra = 0
    while extra < ctx.cfg.max_righe_titolo - 1 and _continua_titolo(ctx, j + extra):
        seguito = ctx.righe[j + extra].testo
        testo = testo[:-1] + seguito if _e_sillabato(testo) else f"{testo} {seguito}"
        extra += 1
    return testo, extra


def _titolo_esteso(ctx: _Contesto, testo: str, base: str, j: int) -> tuple[str, int] | None:
    """Titolo esteso; None se resta una parola spezzata, che deve finire nel testo."""
    esteso, extra = _estendi_titolo(ctx, testo, base, j)
    return None if _e_sillabato(esteso) else (esteso, extra)


def _continua_titolo(ctx: _Contesto, j: int) -> bool:
    """Vero se la riga j è la continuazione maiuscola del titolo appena aperto."""
    riga = ctx.riga(j)
    precedente = ctx.riga(j - 1)
    if riga is None or precedente is None or riga.pagina != precedente.pagina:
        return False
    # dopo una parola spezzata basta una lettera: "CONTRAT-" / "TO"
    minimo = 1 if _e_sillabato(precedente.testo) else ctx.cfg.min_lettere_maiuscole
    return (
        j not in ctx.tabelle
        and riga.testo[0].isalpha()
        and e_maiuscola(riga.testo, minimo)
        and sembra_titolo(riga.testo, ctx.cfg)
        and _fine_etichetta(ctx, j) is None
        and not _ha_stacco(ctx, j - 1, j)
        and not _apre_paragrafo_maiuscolo(ctx, j)
    )


def _apre_paragrafo_maiuscolo(ctx: _Contesto, j: int) -> bool:
    """Vero se dopo la riga j prosegue un testo maiuscolo che non è un titolo."""
    dopo = ctx.riga(j + 1)
    return (
        dopo is not None
        and dopo.testo[0].isalpha()
        and e_maiuscola(dopo.testo, ctx.cfg.min_lettere_maiuscole)
        and not sembra_titolo(dopo.testo, ctx.cfg)
    )


def _numero_coerente(numero: str, resto: str, ctx: _Contesto) -> bool:
    """Un numero principale deve crescere; una sottosezione deve seguire il principale."""
    parti = numero.split(".")
    principale = int(parti[0])
    if len(parti) == 1:
        return principale > ctx.ultimo_titolo
    if ctx.ultimo_titolo == 0:  # senza padre "7.50" è più probabilmente una quantità
        return resto[:1].isupper() and len(parti[-1]) == 1
    return principale in (ctx.ultimo_titolo, ctx.ultimo_titolo + 1)


def _in_elenco(ctx: _Contesto, i: int, numero: str, testo: str) -> bool:
    """Vero se il numero apre o prosegue un elenco; i testi maiuscoli restano titoli."""
    if "." in numero or e_maiuscola(testo, ctx.cfg.min_lettere_maiuscole):
        return False
    return _dopo_introduzione(ctx, i) or ctx.ultimo_elenco == int(numero) - 1


def _dopo_introduzione(ctx: _Contesto, i: int) -> bool:
    """Vero se il testo precedente termina con due punti o punto di domanda."""
    precedente = ctx.riga(i - 1)
    return (
        precedente is not None
        and ctx.ultimo_tipo is TipoRiga.TESTO
        and precedente.testo.endswith((":", "?"))
    )


def _e_voce_di_lista(ctx: _Contesto, i: int, numero: int, resto: str) -> bool:
    """Vero se la riga fa parte di una sequenza numerata senza testo in mezzo."""
    if e_maiuscola(resto, ctx.cfg.min_lettere_maiuscole):
        return False
    if _in_elenco(ctx, i, str(numero), resto):
        return True
    successiva = ctx.riga(i + 1)
    if successiva is None:
        return False
    seguente = RE_NUMERO_TITOLO.match(successiva.testo)
    return seguente is not None and int(seguente.group(1)) == numero + 1


def _e_titolo_maiuscolo(ctx: _Contesto, i: int) -> bool:
    """Riga maiuscola breve e isolata; più righe maiuscole di seguito sono un paragrafo."""
    riga = ctx.righe[i]
    cfg = ctx.cfg
    if not e_maiuscola(riga.testo, cfg.min_lettere_maiuscole) or not sembra_titolo(riga.testo, cfg):
        return False
    parola_singola = len(riga.testo.split()) < cfg.min_parole_titolo_maiuscolo
    if parola_singola and (ctx.titoli_numerati or _precede_etichetta(ctx, i)):
        return False
    if _riga_aperta(ctx, i, "", TIPI_APERTI_TITOLO) or _continua(ctx, i):
        return False
    return not _maiuscole_vicine(ctx, i - 1, i) and not _maiuscole_vicine(ctx, i, i + 1)


def _precede_etichetta(ctx: _Contesto, i: int) -> bool:
    """Vero se la riga dopo i apre un'etichetta: i è un campo rimasto vuoto."""
    return ctx.riga(i + 1) is not None and _fine_etichetta(ctx, i + 1) is not None


def _maiuscole_vicine(ctx: _Contesto, a: int, b: int) -> bool:
    """Vero se due righe consecutive sono entrambe maiuscole e senza stacco."""
    prima, seconda = ctx.riga(a), ctx.riga(b)
    if prima is None or seconda is None:
        return False
    minimo = ctx.cfg.min_lettere_maiuscole
    return (
        prima.testo[0].isalpha()
        and seconda.testo[0].isalpha()
        and e_maiuscola(prima.testo, minimo)
        and e_maiuscola(seconda.testo, minimo)
        and _fine_etichetta(ctx, b) is None
        and not _ha_stacco(ctx, a, b)
    )


def e_maiuscola(testo: str, min_lettere: int) -> bool:
    """Vero se tutte le lettere sono maiuscole e sono abbastanza."""
    lettere = [carattere for carattere in testo if carattere.isalpha()]
    return len(lettere) >= min_lettere and all(c.isupper() for c in lettere)


def sembra_titolo(testo: str, cfg: ConfigChunking) -> bool:
    """Testo breve, con lettere, senza punteggiatura finale e che non è un valore.

    Una parola spezzata in fondo è ammessa solo nei titoli maiuscoli, che possono proseguire.
    """
    pulito = testo.strip()
    sillabato_minuscolo = _e_sillabato(pulito) and not e_maiuscola(
        pulito, cfg.min_lettere_maiuscole
    )
    return (
        0 < len(pulito) <= cfg.max_lunghezza_titolo
        and not pulito.startswith(":")
        and not pulito.endswith(PUNTEGGIATURA_FINALE)
        and not sillabato_minuscolo
        and any(carattere.isalpha() for carattere in pulito)
    )


def _e_sillabato(testo: str) -> bool:
    """Vero se il testo termina con una parola spezzata, come "Paga-"."""
    pulito = testo.strip()
    return len(pulito) >= 2 and pulito.endswith("-") and pulito[-2].isalpha()


def trova_tabelle(righe: Sequence[RigaNormalizzata], cfg: ConfigChunking) -> dict[int, int]:
    """Associa alle righe di tabella il numero del loro gruppo."""
    visive = _righe_visive(righe, cfg)
    risultato: dict[int, int] = {}
    gruppo = 0
    inizio = 0
    while inizio < len(visive):
        fine = _fine_tabella(righe, visive, inizio, cfg)
        if fine - inizio >= cfg.min_righe_tabella:
            for visiva in visive[inizio:fine]:
                risultato.update({indice: gruppo for indice in visiva})
            gruppo += 1
        inizio = max(fine, inizio + 1)
    return risultato


def _fine_tabella(
    righe: Sequence[RigaNormalizzata],
    visive: Sequence[list[int]],
    inizio: int,
    cfg: ConfigChunking,
) -> int:
    """Indice dopo l'ultima riga compatibile; le colonne crescono con il gruppo."""
    if not _ha_celle(righe, visive[inizio], cfg):
        return inizio
    colonne = [righe[i].left or 0.0 for i in visive[inizio]]
    fine = inizio + 1
    while fine < len(visive):
        if _ha_celle(righe, visive[fine], cfg) and _allineata(righe, visive[fine], colonne, cfg):
            _aggiungi_colonne(righe, visive[fine], colonne, cfg)
        elif not _cella_singola_interna(righe, visive, fine, colonne, cfg):
            break
        fine += 1
    return fine


def _cella_singola_interna(
    righe: Sequence[RigaNormalizzata],
    visive: Sequence[list[int]],
    posizione: int,
    colonne: Sequence[float],
    cfg: ConfigChunking,
) -> bool:
    """Riga con una sola cella allineata, compresa tra due righe di tabella."""
    voce = visive[posizione]
    if len(voce) != 1 or posizione + 1 >= len(visive):
        return False
    riga = righe[voce[0]]
    return (
        riga.left is not None
        and not riga.testo.startswith(":")
        and len(riga.testo.split()) <= cfg.max_parole_cella
        and _in_colonna(riga.left, colonne, cfg)
        and _ha_celle(righe, visive[posizione + 1], cfg)
        and _allineata(righe, visive[posizione + 1], colonne, cfg)
    )


def _righe_visive(righe: Sequence[RigaNormalizzata], cfg: ConfigChunking) -> list[list[int]]:
    """Raggruppa le righe consecutive alla stessa altezza."""
    visive: list[list[int]] = []
    for i, riga in enumerate(righe):
        if visive and stessa_altezza(righe[visive[-1][0]], riga, cfg.tolleranza_top_tabella):
            visive[-1].append(i)
        else:
            visive.append([i])
    return visive


def _ha_celle(righe: Sequence[RigaNormalizzata], indici: list[int], cfg: ConfigChunking) -> bool:
    """Almeno due celle brevi; le righe lunghe affiancate e le coppie non sono tabelle."""
    return len(indici) >= 2 and all(
        len(righe[i].testo.split()) <= cfg.max_parole_cella
        and not righe[i].testo.startswith(":")
        for i in indici
    )


def _allineata(
    righe: Sequence[RigaNormalizzata],
    indici: list[int],
    colonne: Sequence[float],
    cfg: ConfigChunking,
) -> bool:
    """Tutte le celle in colonne note, oppure almeno due se la riga ne aggiunge una."""
    allineate = sum(1 for i in indici if _in_colonna(righe[i].left or 0.0, colonne, cfg))
    return allineate == len(indici) or allineate >= 2


def _aggiungi_colonne(
    righe: Sequence[RigaNormalizzata],
    indici: list[int],
    colonne: list[float],
    cfg: ConfigChunking,
) -> None:
    """Registra le colonne nuove, per intestazioni con la prima cella vuota."""
    for i in indici:
        sinistra = righe[i].left or 0.0
        if not _in_colonna(sinistra, colonne, cfg):
            colonne.append(sinistra)


def _in_colonna(sinistra: float, colonne: Sequence[float], cfg: ConfigChunking) -> bool:
    """Vero se la posizione coincide con una colonna nota."""
    return any(abs(sinistra - colonna) <= cfg.tolleranza_colonna_tabella for colonna in colonne)
