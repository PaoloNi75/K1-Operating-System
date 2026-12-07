"""I «motori» degli agenti della Squadra (29/11): quando si crea un agente si sceglie con quale
programma pensa (Claude Code, Codex/GPT, …), fra quelli installati sul PC.

Ogni motore sa: come si riconosce, il comando per un messaggio (testo da stdin, mai sulla riga),
come si legge la risposta e il comando del terminale vero. Comandi verificati il 29/11 su
Claude Code e Codex CLI 0.169; Pi dalla sua documentazione ufficiale (1.5.2: docs/cli.md, json.md,
message-types.md) e dal vivo (in una gabbia, 29/11). Un motore nuovo si aggiunge qui solo dopo averne verificato i comandi.
Verificati il 29/11 e NON aggiunti: Gemini CLI (la
documentazione non dice dove sta l'id della sessione), OpenCode (le opzioni di `run` non sono documentate),
Aider (niente JSON né sessioni), Ollama (la riga di comando non ha sessioni).
"""
import json
import os
import shutil

import agenti

PREDEFINITO = "claude"

MOTORI = {
    "claude": {"nome": "Claude (Claude Code)", "programma": "claude"},
    "codex": {"nome": "GPT (Codex)", "programma": "codex"},
    # Pi: il comando «pi». Chi lo fa girare in una gabbia (un altro utente, bubblewrap…) aggiunge il nome del
    # suo lanciatore in «programmi_extra» delle impostazioni (agenti.py). Se gli strumenti di Pi chiedono
    # «Autorizzi?», in chat privata non c'è chi risponde e vengono bloccati: lì Pi può solo conversare.
    "pi": {"nome": "Pi (molti modelli)", "programma": "pi"},
}
PI_MESSAGGIO = "(il messaggio è qui sopra)"  # Pi antepone lo stdin al primo messaggio (docs/cli.md)


def _trova(programma):
    """Il programma nel PATH o in ~/.local/bin (il Guscio può partire con un PATH corto)."""
    trovato = shutil.which(programma)
    if trovato:
        return trovato
    locale = os.path.join(os.path.expanduser("~"), ".local", "bin", programma)
    return locale if os.access(locale, os.X_OK) else None


def valido(motore):
    return motore in MOTORI


def _programmi(motore):
    p = MOTORI[motore]["programma"]
    base = (p,) if isinstance(p, str) else tuple(p)
    return base + tuple(x for x in agenti.programmi_extra().get(motore, []) if x not in base)


def percorso(motore, trova=_trova):
    """Il primo programma del motore che c'è su questo PC (None se nessuno)."""
    if not valido(motore):
        return None
    for p in _programmi(motore):
        trovato = trova(p)
        if trovato:
            return trovato
    return None


def elenco(trova=_trova):
    """Per la pagina: i motori conosciuti, con «presente» e il programma trovato su questo PC."""
    out = []
    for k, v in MOTORI.items():
        trovato = percorso(k, trova)
        out.append({"id": k, "nome": v["nome"], "presente": bool(trovato),
                    "programma": os.path.basename(trovato) if trovato else ""})
    return out


def motore_di(agente, profilo):
    """Il motore dell'agente: quello del profilo; se manca, Claude."""
    a = agenti.di(agente)
    if a and a.get("lanciatore"):  # un agente col suo lanciatore resta sul motore delle impostazioni
        return a["motore"]
    scelto = (profilo or {}).get("motore", "")
    return scelto if valido(scelto) else PREDEFINITO


def comando(motore, sid, persona, programma):
    """Riga di comando per un messaggio della chat privata."""
    if motore == "codex":
        return [programma, "exec"] + (["resume", sid] if sid else []) + ["--json", "--skip-git-repo-check", "-"]
    if motore == "pi":
        return [programma, "--mode", "json", "--append-system-prompt", persona] + (["--session", sid] if sid else []) + ["--", PI_MESSAGGIO]
    # Avvio leggero (19/11): niente server MCP né skill (~37.000 → ~15.000 token all'avvio).
    cmd = [programma, "-p", "--output-format", "json", "--permission-mode", "auto",
           "--strict-mcp-config", "--disable-slash-commands", "--append-system-prompt", persona]
    return cmd + (["--resume", sid] if sid else [])


def entrata(motore, sid, persona, testo):
    """Il testo da mandare: Codex non ha un'opzione per le istruzioni, la persona va davanti al primo messaggio."""
    return persona + "\n\n" + testo if motore == "codex" and not sid else testo


def leggi_risposta(motore, uscita):
    """(testo, sessione) dall'uscita del processo; ("", "") se non si capisce."""
    if motore == "codex":
        testo, sid = "", ""
        for riga in uscita.splitlines():
            try:
                d = json.loads(riga)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            if d.get("type") == "thread.started" and d.get("thread_id"):
                sid = d["thread_id"]
            item = d.get("item") or {}
            if d.get("type") == "item.completed" and item.get("type") == "agent_message" and item.get("text"):
                testo = item["text"]
        return testo, sid
    if motore == "pi":
        testo, sid = "", ""
        for riga in uscita.split("\n"):  # JSONL diviso solo su LF (docs/json.md)
            try:
                d = json.loads(riga)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            if d.get("type") == "session" and d.get("id"):
                sid = str(d["id"])
            m = d.get("message") or {}
            if d.get("type") == "message_end" and m.get("role") == "assistant" and isinstance(m.get("content"), list):
                pezzi = "".join(c.get("text", "") for c in m["content"] if isinstance(c, dict) and c.get("type") == "text")
                if pezzi:
                    testo = pezzi
        return testo, sid
    try:
        d = json.loads(uscita)
    except ValueError:
        return "", ""
    if not isinstance(d, dict):
        return "", ""
    return str(d.get("result", "")), str(d.get("session_id", ""))


def comando_terminale(motore, sid, persona, programma):
    """Il terminale vero dell'agente, sulla stessa sessione della chat privata."""
    if motore == "codex":
        return [programma, "resume", sid] if sid else [programma, persona]
    if motore == "pi":
        return [programma, "--append-system-prompt", persona] + (["--session", sid] if sid else [])
    return [programma, "--append-system-prompt", persona] + (["--resume", sid] if sid else [])
