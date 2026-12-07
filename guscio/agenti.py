"""K1 — gli agenti di chi usa questo PC (fase 1 del lancio, 29/11).

Il codice del Guscio non conosce nessun agente per nome: li legge da un file di impostazioni
dell'utente, `~/.config/k1/agenti.json` (oppure dal file indicato in K1_AGENTI, per le prove).
Senza il file non c'è nessun agente: il Guscio propone di crearne uno. Il file sta fuori dal
codice e fuori da qualunque repository: i nostri agenti restano solo su questo PC.

Formato (tutti i campi tranne «nome» sono facoltativi):
{
  "utente": "Nome di chi usa il PC",
  "predefinito": "chiave",                  # chi risponde nella chat se non si è scelto altro
  "agenti": {
    "chiave": {                             # minuscole, cifre e trattini: si usa nei file
      "nome": "Nome mostrato",
      "motore": "claude" | "codex",         # chi lo fa funzionare (predefinito: claude)
      "cartella": "~/...",                  # dove lavora nella chat del Guscio (predefinito: ~)
      "lanciatore": "~/.../bin/x",          # facoltativo: un programma al posto di claude/codex
      "finestra": ["~/.../bin/x-finestra"], # facoltativo: cosa apre la sua icona nella barra
      "istruzioni": "...",                  # per la chat del Guscio
      "persona": "...",                     # aggiunta alle istruzioni della chat privata della Squadra
      "cartella_privata": "~/...",          # facoltativo: dove lavora nella chat privata
      "parole": ["..."],                    # altri nomi con cui lo si chiama
      "risveglio": true,                    # il nome scritto da solo arriva anche a lui
      "da_capo": true,                      # chiamato per nome, riparte da una chat nuova (e riceve il nome)
      "stato": "~/.local/state/k1/x.json",  # facoltativo: dove la chat ricorda la sua sessione
      "sessioni": "~/...",                  # facoltativo: dove il motore scrive le trascrizioni
      "colore": "#rrggbb",                  # il suo colore (Squadra, chat); lo sceglie chi usa il PC
      "colore_barra": "#rrggbb",            # facoltativo: un colore diverso per la sua icona nella barra
      "icona": "<path d='…'/>",             # facoltativo: il disegno della sua icona (SVG 24×24, solo forme)
      "icona_grande": true                  # facoltativo: icona un po' più grande nella barra
    }
  },
  "programmi_extra": {"pi": ["pi-gabbia"]}  # facoltativo: altri nomi di comando per un motore
}
"""
import json
import os
import re
import xml.etree.ElementTree as ET

HOME = os.path.expanduser("~")
FILE = os.path.join(HOME, ".config", "k1", "agenti.json")
CHIAVE = re.compile(r"[a-z0-9-]{1,30}")
MOTORI_CHAT = ("claude", "codex")  # i motori che la chat del Guscio sa far parlare
UTENTE_ID = "utente"  # il nome interno della persona che usa il PC (Squadra, registri, firme)

ISTRUZIONI = (
    "Stai parlando con {utente} nella chat del Guscio K1, non nel terminale. "
    "Scrivi in italiano semplice, frasi brevi, poco Markdown (grassetti, elenchi; "
    "niente tabelle larghe). Se un'azione ti viene negata per i permessi, dillo "
    "e suggerisci di premere il pulsante «Terminale» in alto: "
    "riprende questa stessa chat nel terminale."
)

COLORE = re.compile(r"#[0-9a-fA-F]{6}")
PROGRAMMA = re.compile(r"[a-zA-Z0-9._-]{1,40}")  # solo un nome di comando, mai un percorso o opzioni
# L'icona è un disegno: si tengono solo forme e attributi di disegno, mai script, link o stili.
FORME = {"path", "circle", "ellipse", "rect", "line", "polyline", "polygon", "g"}
ATTRIBUTI = {"d", "cx", "cy", "r", "rx", "ry", "x", "y", "width", "height", "x1", "y1", "x2", "y2", "points",
             "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "transform"}
VALORE = re.compile(r"[-0-9a-zA-Z.,# ()]{0,4000}")

_cache = {"chiave": None, "dati": None}


def percorso_file():
    return os.environ.get("K1_AGENTI") or FILE


def _espandi(p):
    return os.path.abspath(os.path.expanduser(str(p)))


def cartella_sessioni_claude(cartella):
    """Dove Claude Code scrive le trascrizioni di chi lavora in quella cartella."""
    return os.path.join(HOME, ".claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", cartella))


def icona_sicura(testo):
    """Il disegno dell'icona ripulito (solo FORME e ATTRIBUTI di disegno), o "" se non va."""
    testo = str(testo or "").strip()
    if not testo or len(testo) > 20000:
        return ""
    try:
        radice = ET.fromstring("<svg>" + testo + "</svg>")
    except ET.ParseError:
        return ""

    def pulito(el):
        if el.tag not in FORME or el.text and el.text.strip():
            return None
        nuovo = ET.Element(el.tag)
        for k, v in el.attrib.items():
            if k in ATTRIBUTI and VALORE.fullmatch(v) and "url" not in v.lower():
                nuovo.set(k, v)
        for figlio in el:
            f = pulito(figlio)
            if f is None:
                return None
            nuovo.append(f)
        return nuovo

    pezzi = []
    for el in radice:
        e = pulito(el)
        if e is None:
            return ""
        pezzi.append(ET.tostring(e, encoding="unicode"))
    return "".join(pezzi)


def _colore(v):
    return v if isinstance(v, str) and COLORE.fullmatch(v) else ""


def _pulisci(chiave, d, utente):
    if not CHIAVE.fullmatch(chiave) or not isinstance(d, dict) or not str(d.get("nome", "")).strip():
        return None
    motore = d.get("motore", "claude")
    if motore not in MOTORI_CHAT:
        return None
    cartella = _espandi(d.get("cartella", "~"))
    a = {
        "nome": str(d["nome"]).strip()[:40],
        "motore": motore,
        "cwd": cartella,
        "lanciatore": _espandi(d["lanciatore"]) if d.get("lanciatore") else "",
        "finestra": [_espandi(x) if i == 0 else str(x) for i, x in enumerate(d.get("finestra") or [])],
        "istruzioni": str(d.get("istruzioni") or ISTRUZIONI.format(utente=utente)),
        "persona": str(d.get("persona", "")),
        "cartella_privata": _espandi(d["cartella_privata"]) if d.get("cartella_privata") else "",
        "parole": [str(p).strip().lower() for p in d.get("parole") or [] if str(p).strip()],
        "risveglio": bool(d.get("risveglio")),
        "da_capo": bool(d.get("da_capo")),
        "colore": _colore(d.get("colore")),
        "colore_barra": _colore(d.get("colore_barra")),
        "icona": icona_sicura(d.get("icona")),
        "icona_grande": bool(d.get("icona_grande")),
        "stato": _espandi(d["stato"]) if d.get("stato") else
        os.path.join(HOME, ".local", "state", "k1", f"dialogo-{chiave}.json"),
    }
    if d.get("sessioni"):
        a["sessioni"] = _espandi(d["sessioni"])
    elif motore == "codex":
        a["sessioni"] = os.path.join(HOME, ".codex", "sessions")
    else:
        a["sessioni"] = cartella_sessioni_claude(cartella)
    return a


def leggi():
    """{"utente", "predefinito", "agenti": {chiave: {...}}}; vuoto se il file non c'è o è rotto.
    Si rilegge da solo quando il file cambia."""
    p = percorso_file()
    try:
        firma = (p, os.path.getmtime(p), os.path.getsize(p))
    except OSError:
        firma = (p, None, None)
    if _cache["chiave"] == firma:
        return _cache["dati"]
    grezzo = {}
    if firma[1] is not None:
        try:
            with open(p, encoding="utf-8") as f:
                grezzo = json.load(f)
        except (OSError, ValueError):
            grezzo = {}
    if not isinstance(grezzo, dict):
        grezzo = {}
    utente = str(grezzo.get("utente") or "").strip()[:40]
    agenti = {}
    for chiave, d in (grezzo.get("agenti") or {}).items() if isinstance(grezzo.get("agenti"), dict) else []:
        a = _pulisci(str(chiave), d, utente or "te")
        if a:
            agenti[str(chiave)] = a
    predefinito = grezzo.get("predefinito")
    if predefinito not in agenti:
        predefinito = next(iter(agenti), None)
    extra = {}
    if isinstance(grezzo.get("programmi_extra"), dict):
        for motore, nomi in grezzo["programmi_extra"].items():
            if isinstance(nomi, list):
                extra[str(motore)] = [str(n) for n in nomi if PROGRAMMA.fullmatch(str(n))]
    dati = {"utente": utente, "predefinito": predefinito, "agenti": agenti, "programmi_extra": extra}
    _cache.update(chiave=firma, dati=dati)
    return dati


def tutti():
    return leggi()["agenti"]


def predefinito():
    return leggi()["predefinito"]


def programmi_extra():
    """Altri nomi di programma per un motore (es. {"pi": ["pi-gabbia"]}): li sceglie chi usa il PC."""
    return leggi()["programmi_extra"]


def utente():
    """Il nome di chi usa il PC, o "" se non l'ha scritto."""
    return leggi()["utente"]


def di(chiave):
    return tutti().get(chiave)


def nome(chiave):
    """Il nome mostrato; per una chiave senza impostazioni, la chiave con l'iniziale maiuscola."""
    a = di(chiave)
    return a["nome"] if a else str(chiave).capitalize()


def chiamata(testo):
    """La chiave dell'agente se il messaggio è solo il suo nome (o una delle sue parole), altrimenti None."""
    t = testo.strip().rstrip(".!?").strip().lower()
    if not t:
        return None
    for chiave, a in tutti().items():
        if t == chiave or t == a["nome"].lower() or t in a["parole"]:
            return chiave
    return None


def e_risveglio(testo):
    """True se il messaggio è il nome da solo (o una delle parole) di un agente che va svegliato
    con il nome stesso. La chiave interna da sola cambia solo chi risponde."""
    chi = chiamata(testo)
    if not chi or not tutti()[chi]["risveglio"]:
        return False
    t = testo.strip().rstrip(".!?").strip().lower()
    return t == tutti()[chi]["nome"].lower() or t in tutti()[chi]["parole"]


def per_pagina():
    """Quello che la pagina del Guscio deve sapere degli agenti: nomi, colori, icone. Niente percorsi."""
    d = leggi()
    return {"utente": d["utente"], "predefinito": d["predefinito"],
            "agenti": [{"chiave": k, "nome": a["nome"], "colore": a["colore"], "colore_barra": a["colore_barra"],
                        "icona": a["icona"], "icona_grande": a["icona_grande"], "barra": bool(a["finestra"])}
                       for k, a in d["agenti"].items()]}


def aggiungi(chiave, nome, motore):
    """Aggiunge un agente creato dalla Squadra al file delle impostazioni (se non c'è già).
    Lavora in una cartella sua, così le sue chat non si mischiano con quelle degli altri.
    Restituisce True se l'ha aggiunto."""
    chiave = str(chiave).strip().lower()
    if not CHIAVE.fullmatch(chiave) or motore not in MOTORI_CHAT:
        return False
    p = percorso_file()
    try:
        with open(p, encoding="utf-8") as f:
            grezzo = json.load(f)
    except FileNotFoundError:
        grezzo = {}
    except (OSError, ValueError):
        return False  # un file rotto non si riscrive: lo sistema chi usa il PC
    if not isinstance(grezzo, dict):
        return False
    elenco = grezzo.setdefault("agenti", {})
    if not isinstance(elenco, dict) or chiave in elenco:
        return False
    cartella = os.path.join(HOME, ".local", "share", "k1", "agenti", chiave)
    os.makedirs(cartella, exist_ok=True)
    elenco[chiave] = {"nome": str(nome).strip()[:40] or chiave.capitalize(), "motore": motore,
                      "cartella": cartella}
    grezzo.setdefault("predefinito", chiave)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".nuovo", "w", encoding="utf-8") as f:
        json.dump(grezzo, f, ensure_ascii=False, indent=2)
    os.chmod(p + ".nuovo", 0o600)
    os.replace(p + ".nuovo", p)
    _cache["chiave"] = None
    return True
