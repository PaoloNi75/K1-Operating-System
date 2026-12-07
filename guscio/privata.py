"""Chat privata con un agente, dentro la Squadra (18/11): resta nella sua finestra e non si
mischia con la chat del Guscio. Un processo per messaggio (come gli agenti Codex nel Guscio), sessione propria.

- Un agente con un suo lanciatore Codex (impostazioni in agenti.py): `<lanciatore> exec [resume SID] --json -`,
  testo da stdin, nella sua cartella.
- Tutti gli altri: il motore scelto alla creazione (motori.py: Claude Code, Codex o Pi), con le istruzioni della
  persona. Mai nella home: lì il terminale di Claude fa `--continue` e riprenderebbe la chat privata.
  Un agente può avere una «cartella_privata» sua (le regole della sua memoria valgono anche qui).
"""
import json
import os
import shutil
import re

import agenti
import motori

HOME = os.path.expanduser("~")
# Claude Code: dove lo mette l'installatore ufficiale, se no dove lo trova il PATH.
CLAUDE = os.path.join(HOME, ".local", "bin", "claude")
if not os.path.exists(CLAUDE):
    CLAUDE = shutil.which("claude") or CLAUDE
STATO = os.path.join(HOME, ".local", "state", "k1", "squadra-chat")
AGENTE = re.compile(r"[a-z0-9-]{1,30}")
MASSIMO = 200  # messaggi tenuti nella storia di ogni agente


def _file(agente, stato):
    if not AGENTE.fullmatch(str(agente)):
        raise ValueError("Nome di agente non valido.")
    return os.path.join(stato, agente + ".json")


def leggi(agente, stato=STATO):
    try:
        with open(_file(agente, stato), encoding="utf-8") as f:
            d = json.load(f)
        return {"sid": str(d.get("sid", "")), "storia": list(d.get("storia", []))[-MASSIMO:]}
    except (OSError, ValueError) as e:
        if isinstance(e, ValueError) and str(e).startswith("Nome"):
            raise
        return {"sid": "", "storia": []}


def _scrivi(agente, dati, stato):
    percorso = _file(agente, stato)
    os.makedirs(stato, exist_ok=True)
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False)
    os.replace(percorso + ".nuovo", percorso)


def aggiungi(agente, chi, testo, t=None, stato=STATO):
    import time
    d = leggi(agente, stato)
    d["storia"] = (d["storia"] + [{"chi": chi, "testo": str(testo), "t": int(t or time.time())}])[-MASSIMO:]
    _scrivi(agente, d, stato)
    return d


def salva_sid(agente, sid, stato=STATO):
    d = leggi(agente, stato)
    d["sid"] = str(sid)
    _scrivi(agente, d, stato)


def _programma(motore):
    if motore == "claude" and os.access(CLAUDE, os.X_OK):
        return CLAUDE
    return motori.percorso(motore) or motori.MOTORI[motore]["programma"]


def _lanciatore(agente):
    """Il lanciatore Codex dell'agente, dalle impostazioni, o "" se non ne ha."""
    a = agenti.di(agente) or {}
    return a.get("lanciatore", "") if a.get("motore") == "codex" else ""


def _cartella(agente, stato):
    a = agenti.di(agente) or {}
    cwd = a.get("cartella_privata") or os.path.join(stato, "cartelle", agente)
    os.makedirs(cwd, exist_ok=True)
    return cwd


def comando(agente, sid, persona, stato=STATO, motore=None):
    """Riga di comando e cartella per un messaggio. Il testo va sempre da stdin, mai sulla riga.
    Il motore viene dal profilo dell'agente; chi ha un lanciatore Codex usa quello, nella sua cartella."""
    motore = motore or motori.motore_di(agente, {})
    lanciatore = _lanciatore(agente)
    if lanciatore:
        cmd = [lanciatore, "exec"] + (["resume", sid] if sid else []) + ["--json", "--skip-git-repo-check", "-"]
        return cmd, agenti.di(agente)["cwd"]
    return motori.comando(motore, sid, persona, _programma(motore)), _cartella(agente, stato)


def entrata(agente, sid, persona, testo, motore=None):
    """Il testo da mandare al processo (con Codex la persona va davanti al primo messaggio)."""
    return motori.entrata(motore or motori.motore_di(agente, {}), sid, persona, testo)


def leggi_risposta(agente, uscita, motore=None):
    """(testo, sessione) dall'uscita del processo; ("", "") se non si capisce."""
    return motori.leggi_risposta(motore or motori.motore_di(agente, {}), uscita)


def comando_terminale(agente, sid, persona, stato=STATO, motore=None):
    """Il terminale vero dell'agente: la stessa sessione e la stessa cartella della chat privata."""
    motore = motore or motori.motore_di(agente, {})
    lanciatore = _lanciatore(agente)
    if lanciatore:
        return [lanciatore] + (["resume", sid] if sid else []), agenti.di(agente)["cwd"]
    return motori.comando_terminale(motore, sid, persona, _programma(motore)), _cartella(agente, stato)
