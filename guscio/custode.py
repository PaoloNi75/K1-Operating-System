"""Il Custode della Squadra (idea presa da Buzz/NIP-OA, 18/11).

- Ogni persona (chi usa il PC e ogni agente) ha una chiave Ed25519 (`ssh-keygen`, già nel sistema), in una
  cartella privata fuori dal vault: ~/.local/state/k1/chiavi (700, chiavi 600).
- Chi usa il PC firma l'autorizzazione di un agente su un progetto: cosa può fare (chat, terminale, strumenti)
  e fino a quando. Revoca = l'autorizzazione sparisce. Senza autorizzazione valida l'agente non lavora.
- Ogni messaggio della Squadra porta la firma di chi lo scrive (verificabile dopo).
Limite onesto: le chiavi non hanno passphrase (il Guscio deve firmare da solo), quindi proteggono da
altri programmi e utenti, non da chi entra nel suo account.
"""
import base64
import datetime
import os
import re
import subprocess

import agenti

HOME = os.path.expanduser("~")
CHIAVI = os.path.join(HOME, ".local", "state", "k1", "chiavi")
AUTORIZZAZIONI = os.path.join(HOME, "K1", "squadre", "autorizzazioni")
SPAZIO = "k1-squadra"
NOME = re.compile(r"[a-z0-9-]{1,30}")
PROGETTO = re.compile(r"[a-z0-9-]{1,60}")
PERMESSI = ("chat", "terminale", "strumenti")
_cache = {}  # (file, mtime) → esito della verifica: la pagina chiede ogni 3 s


def chiave(chi, chiavi=CHIAVI):
    """Percorso della chiave privata di `chi`, creata la prima volta."""
    if not NOME.fullmatch(str(chi)):
        raise ValueError("Nome non valido.")
    os.makedirs(chiavi, mode=0o700, exist_ok=True)
    os.chmod(chiavi, 0o700)
    f = os.path.join(chiavi, chi)
    if not os.path.exists(f):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"{chi}@k1-squadra", "-f", f],
                       check=True, capture_output=True)
    os.chmod(f, 0o600)
    return f


def _pubblica(chi, chiavi):
    with open(chiave(chi, chiavi) + ".pub", encoding="utf-8") as h:
        return " ".join(h.read().split()[:2])


def _firma_dati(chi, dati, chiavi):
    r = subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", chiave(chi, chiavi), "-n", SPAZIO],
                       input=dati, capture_output=True, check=True)
    return r.stdout


def _verifica_dati(chi, dati, firma, chiavi):
    permessi = os.path.join(chiavi, f"firmatari-{chi}")
    with open(permessi, "w", encoding="utf-8") as h:
        h.write(f"{chi} {_pubblica(chi, chiavi)}\n")
    with open(permessi + ".sig", "wb") as h:
        h.write(firma)
    r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", permessi, "-I", chi, "-n", SPAZIO, "-s", permessi + ".sig"],
                       input=dati, capture_output=True)
    return r.returncode == 0


def _file(progetto, agente, cartella):
    if not PROGETTO.fullmatch(str(progetto)) or not NOME.fullmatch(str(agente)):
        raise ValueError("Progetto o agente non valido.")
    return os.path.join(cartella, progetto, agente + ".txt")


def autorizza(progetto, agente, permessi, giorni, chiavi=CHIAVI, cartella=AUTORIZZAZIONI):
    """Chi usa il PC autorizza `agente` su `progetto`: firma con la sua chiave un foglio leggibile."""
    f = _file(progetto, agente, cartella)
    permessi = [p for p in PERMESSI if p in permessi]
    if not permessi or any(p not in PERMESSI for p in (permessi if isinstance(permessi, list) else [])):
        raise ValueError("Permessi non validi.")
    if not isinstance(giorni, int) or not 0 <= giorni <= 3660:
        raise ValueError("Durata non valida (da 0 a 3660 giorni).")
    scadenza = (datetime.date.today() + datetime.timedelta(days=giorni)).isoformat()
    testo = (f"agente: {agente}\nprogetto: {progetto}\npermessi: {','.join(permessi)}\nscadenza: {scadenza}\n"
             f"firmata da: {agenti.UTENTE_ID}\nquando: {datetime.datetime.now().isoformat(timespec='minutes')}\n").encode()
    os.makedirs(os.path.dirname(f), exist_ok=True)
    firma = _firma_dati(agenti.UTENTE_ID, testo, chiavi)
    for nome, dati in ((f + ".sig.nuovo", firma), (f + ".nuovo", testo)):
        with open(nome, "wb") as h:
            h.write(dati)
    os.replace(f + ".sig.nuovo", f + ".sig")
    os.replace(f + ".nuovo", f)
    _cache.clear()
    return scadenza


def revoca(progetto, agente, chiavi=CHIAVI, cartella=AUTORIZZAZIONI):
    f = _file(progetto, agente, cartella)
    for nome in (f, f + ".sig"):
        if os.path.exists(nome):
            os.remove(nome)
    _cache.clear()


def verifica(progetto, agente, chiavi=CHIAVI, cartella=AUTORIZZAZIONI, oggi=None):
    """{valida, permessi, scadenza, motivo}. Si fida solo della firma di chi usa il PC sul foglio intero."""
    no = lambda motivo: {"valida": False, "permessi": [], "scadenza": "", "motivo": motivo}
    try:
        f = _file(progetto, agente, cartella)
    except ValueError:
        return no("nome non valido")
    if not (os.path.exists(f) and os.path.exists(f + ".sig")):
        return no("non autorizzato su questo progetto")
    chiave_cache = (f, os.stat(f).st_mtime_ns, os.stat(f + ".sig").st_mtime_ns, oggi)
    if chiave_cache in _cache:
        return _cache[chiave_cache]
    with open(f, "rb") as h:
        testo = h.read()
    with open(f + ".sig", "rb") as h:
        firma = h.read()
    if not _verifica_dati(agenti.UTENTE_ID, testo, firma, chiavi):
        esito = no("la firma di chi usa il PC non torna: foglio modificato o non suo")
    else:
        campi = dict(r.split(": ", 1) for r in testo.decode().splitlines() if ": " in r)
        scadenza = campi.get("scadenza", "")
        if campi.get("agente") != agente or campi.get("progetto") != progetto:
            esito = no("il foglio è di un altro agente o progetto")
        elif scadenza < (oggi or datetime.date.today()).isoformat():
            esito = no(f"autorizzazione scaduta il {scadenza}")
        else:
            esito = {"valida": True, "permessi": [p for p in campi.get("permessi", "").split(",") if p in PERMESSI],
                     "scadenza": scadenza, "motivo": ""}
    _cache[chiave_cache] = esito
    return esito


def permesso(progetto, agente, cosa, **kw):
    v = verifica(progetto, agente, **kw)
    return v["valida"] and cosa in v["permessi"]


def firma(chi, testo, chiavi=CHIAVI):
    """Firma di un messaggio, compatta (base64), da mettere nel registro."""
    return base64.b64encode(_firma_dati(chi, str(testo).encode(), chiavi)).decode()


def verifica_firma(chi, testo, firma_b64, chiavi=CHIAVI):
    try:
        return _verifica_dati(chi, str(testo).encode(), base64.b64decode(firma_b64), chiavi)
    except (ValueError, OSError, subprocess.SubprocessError):
        return False
