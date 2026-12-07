"""K1 — Dialogo: la chat del Guscio con Claude.

Claude Code resta acceso mentre la chat si usa (`claude -p` in stream-json, ~300 MB)
e si spegne da solo dopo un quarto d'ora di silenzio: la conversazione resta nella
sua sessione su disco, che riprendiamo con --resume. Il Motore è quello cloud
dell'abbonamento claude.ai di chi usa il PC.

Risorse: un solo processo; se la RAM disponibile è sotto MINIMO_MB non si parte
(meglio un avviso che una macchina bloccata).
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import threading
import time
import uuid
from collections.abc import Mapping

import agenti
import motori

HOME = os.path.expanduser("~")
# Claude Code: dove lo mette l'installatore ufficiale, se no dove lo trova il PATH.
CLAUDE = os.path.join(HOME, ".local", "bin", "claude")
if not os.path.exists(CLAUDE):
    CLAUDE = shutil.which("claude") or CLAUDE
IMPOSTAZIONI = os.path.join(HOME, ".local", "state", "k1", "impostazioni.json")
MODELLI = {"": "Predefinito", "fable": "Fable", "opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku"}
EFFORT = {"": "Predefinito", "low": "Basso", "medium": "Medio", "high": "Alto", "xhigh": "Molto alto", "max": "Massimo"}
MINIMO_MB = 450
STORIA_MAX = 300  # messaggi mostrati alla riapertura

# Chi risponde nella chat (fase 1 del lancio, 29/11): gli agenti non sono più scritti qui, li
# legge agenti.py dal file di impostazioni dell'utente (~/.config/k1/agenti.json). Scrivere il
# nome di un agente da solo passa la chat a lui; ognuno ha la sua sessione, che resta intatta.
VOCE = os.path.join(HOME, ".local", "state", "k1", "dialogo-voce.json")
EFFORT_CODEX = ("low", "medium", "high", "xhigh")


class _Voci(Mapping):
    """Gli agenti come dizionario sempre aggiornato: chiave → nome, cwd, stato, sessioni, istruzioni, motore."""

    def __getitem__(self, chiave):
        a = agenti.di(chiave)
        if a is None:
            raise KeyError(chiave)
        return a

    def __iter__(self):
        return iter(agenti.tutti())

    def __len__(self):
        return len(agenti.tutti())


VOCI = _Voci()
NESSUN_AGENTE = ("Su questo PC non c'è ancora nessun agente. Crealo dalla Squadra con «Nuovo agente»: "
                 "scegli il nome e il motore, poi scrivigli qui.")


def e_codex(voce):
    return voce in VOCI and VOCI[voce]["motore"] == "codex"


def programma_codex(voce):
    """Il lanciatore dell'agente, se ne ha uno, altrimenti il comando codex trovato sul PC."""
    v = VOCI.get(voce) or {}
    return v.get("lanciatore") or motori.percorso("codex") or "codex"


def cartella_codex():
    """Dove Codex scrive le trascrizioni (quella del primo agente Codex, o la sua di serie)."""
    for v in VOCI.values():
        if v["motore"] == "codex":
            return v["sessioni"]
    return os.path.join(HOME, ".codex", "sessions")


_percorsi = {}


def trascrizione(voce, sid):
    """Il file .jsonl della sessione di quella voce, o None se non c'è.
    Codex lo mette in sottocartelle per data: rollout-<data>-<sessione>.jsonl."""
    if not sid or voce not in VOCI:
        return None
    if not e_codex(voce):
        p = os.path.join(VOCI[voce]["sessioni"], sid + ".jsonl")
        return p if os.path.exists(p) else None
    p = _percorsi.get(sid)
    if p and os.path.exists(p):
        return p
    for cartella, _, file in os.walk(VOCI[voce]["sessioni"]):
        for nome in file:
            if nome.startswith("rollout-") and nome.endswith(sid + ".jsonl"):
                _percorsi[sid] = os.path.join(cartella, nome)
                return _percorsi[sid]
    return None


def chiamata(testo):
    """La chiave dell'agente se è stato scritto solo il suo nome, altrimenti None."""
    return agenti.chiamata(testo)


def e_risveglio(testo):
    """True se il nome scritto da solo va mandato anche all'agente (per svegliarlo)."""
    return agenti.e_risveglio(testo)


def leggi_voce():
    try:
        with open(VOCE, encoding="utf-8") as f:
            v = json.load(f).get("voce")
    except (OSError, ValueError):
        v = None
    return v if v in VOCI else agenti.predefinito()


def salva_voce(voce):
    os.makedirs(os.path.dirname(VOCE), exist_ok=True)
    with open(VOCE, "w", encoding="utf-8") as f:
        json.dump({"voce": voce if voce in VOCI else agenti.predefinito()}, f)


NOMI_ATTREZZI = {
    "Read": "leggo un file", "Write": "scrivo un file", "Edit": "modifico un file",
    "Bash": "uso il terminale", "Grep": "cerco nei file", "Glob": "cerco file",
    "WebSearch": "cerco sul web", "WebFetch": "leggo una pagina web",
    "Skill": "uso una skill", "Agent": "chiedo aiuto a un assistente",
}


def ram_disponibile_mb():
    try:
        with open("/proc/meminfo") as f:
            for riga in f:
                if riga.startswith("MemAvailable:"):
                    return int(riga.split()[1]) // 1024
    except OSError:
        pass
    return 0


def leggi_sessione(voce=None):
    try:
        with open(VOCI[voce or leggi_voce()]["stato"], encoding="utf-8") as f:
            return json.load(f).get("sessione")
    except (OSError, ValueError, KeyError):  # KeyError: nessun agente (o non più nelle impostazioni)
        return None


def leggi_impostazioni():
    try:
        with open(IMPOSTAZIONI, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    modello, effort = d.get("modello", ""), d.get("effort", "")
    return {"modello": modello if modello in MODELLI else "",
            "effort": effort if effort in EFFORT else ""}


def salva_impostazioni(modello, effort):
    """Accetta solo valori dell'elenco (niente testo libero sulla riga di comando)."""
    d = {"modello": modello if modello in MODELLI else "",
         "effort": effort if effort in EFFORT else ""}
    os.makedirs(os.path.dirname(IMPOSTAZIONI), exist_ok=True)
    with open(IMPOSTAZIONI, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return d


def salva_sessione(sid, voce=None):
    voce = voce or leggi_voce()
    if voce not in VOCI:
        return
    stato = VOCI[voce]["stato"]
    os.makedirs(os.path.dirname(stato), exist_ok=True)
    with open(stato, "w", encoding="utf-8") as f:
        json.dump({"sessione": sid}, f)


CONTESTO = os.path.join(HOME, ".local", "state", "k1", "contesto.json")  # vecchio, unico per tutti


def _file_contesto(voce):
    return os.path.join(HOME, ".local", "state", "k1", f"contesto-{voce}.json")


def _contesto_salvato(voce):
    for p in (_file_contesto(voce), CONTESTO):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return d if p != CONTESTO else {"finestra": d.get("finestra")} if d.get("finestra") else {}
        except (OSError, ValueError):
            continue
    return {}


_lette = {}  # percorso → (mtime, dimensione, uso): non rileggo una trascrizione che non è cambiata


def contesto_da_sessione(voce):
    """Quanto pesa davvero la conversazione di quella voce: l'uso dell'ultima risposta nella
    sua trascrizione (13/11: l'indicatore deve rispecchiare l'agente chiamato in causa)."""
    p = trascrizione(voce, leggi_sessione(voce))
    if not p:
        return None
    try:
        st = os.stat(p)
    except OSError:
        return None
    chiave = (st.st_mtime, st.st_size)
    if p in _lette and _lette[p][0] == chiave:
        return _lette[p][1]
    uso = None
    try:
        with open(p, "rb") as f:
            f.seek(max(0, st.st_size - 400_000))
            righe = f.read().decode("utf-8", "replace").splitlines()
        for riga in reversed(righe):
            if '"usage"' not in riga and '"token_count"' not in riga:
                continue
            try:
                d = json.loads(riga)
            except ValueError:
                continue
            if e_codex(voce):
                uso = _uso_codex(d)
                if uso:
                    break
                continue
            u = (d.get("message") or {}).get("usage") if d.get("type") == "assistant" else None
            if not u:
                continue
            letti = u.get("cache_read_input_tokens") or 0
            totale = (u.get("input_tokens") or 0) + letti + (u.get("cache_creation_input_tokens") or 0)
            if totale:
                uso = {"token": totale, "cache": letti}
                break
    except OSError:
        return None
    _lette[p] = (chiave, uso)
    return uso


def _uso_codex(d):
    """Dall'evento token_count di Codex: quanto pesa l'ultima richiesta e la finestra."""
    pl = d.get("payload") or {}
    if d.get("type") != "event_msg" or pl.get("type") != "token_count":
        return None
    info = pl.get("info") or {}
    u = info.get("last_token_usage") or {}
    if not u.get("input_tokens"):
        return None
    uso = {"token": u["input_tokens"], "cache": u.get("cached_input_tokens") or 0}
    if info.get("model_context_window"):
        uso["finestra"] = info["model_context_window"]
    return uso


def leggi_contesto(voce=None):
    voce = voce or leggi_voce()
    if voce not in VOCI:
        return {"voce": None, "token": 0, "cache": 0}
    d = dict(_contesto_salvato(voce))
    if not leggi_sessione(voce):
        d.update(token=0, cache=0)
    else:
        uso = contesto_da_sessione(voce)
        if uso:
            d.update(uso)
    d["voce"] = voce
    return d


def salva_contesto(voce=None, **valori):
    voce = voce or leggi_voce()
    if voce not in VOCI:
        return
    d = _contesto_salvato(voce)
    d.update(valori)
    p = _file_contesto(voce)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


def nuova_sessione(voce=None):
    """Su richiesta (pulsante "Nuova chat", o un agente «da_capo» chiamato per nome):
    la prossima risposta di quella voce parte da zero."""
    try:
        os.remove(VOCI[voce or leggi_voce()]["stato"])
    except (OSError, KeyError):
        pass
    salva_contesto(voce, token=0, cache=0)


def _testo(contenuto):
    if isinstance(contenuto, str):
        return contenuto
    if isinstance(contenuto, list):
        return "\n".join(b.get("text", "") for b in contenuto
                         if isinstance(b, dict) and b.get("type") == "text")
    return ""


def storia(sid, voce=None):
    """I messaggi di testo (tu / l'agente) della sessione, dal suo file su disco."""
    voce = voce or leggi_voce()
    p = trascrizione(voce, sid)
    if not p:
        return []
    messaggi = []
    try:
        with open(p, encoding="utf-8") as f:
            for riga in f:
                try:
                    d = json.loads(riga)
                except ValueError:
                    continue
                if e_codex(voce):
                    pl = d.get("payload") or {}
                    if d.get("type") != "response_item" or pl.get("type") != "message" \
                            or pl.get("role") not in ("user", "assistant"):
                        continue
                    ruolo = pl["role"]
                    testo = "\n".join(b.get("text", "") for b in pl.get("content") or []
                                      if isinstance(b, dict)).strip()
                    if testo.startswith("[Nota del Guscio]"):
                        testo = testo.split("\n\n", 1)[1].strip() if "\n\n" in testo else ""
                    if not testo or testo.startswith(("<", "# AGENTS.md")):
                        continue  # istruzioni caricate da Codex, non messaggi dell'utente
                else:
                    if d.get("type") not in ("user", "assistant") or d.get("isMeta"):
                        continue
                    ruolo = d["type"]
                    testo = _testo(d.get("message", {}).get("content")).strip()
                    if not testo or testo.startswith("<"):
                        continue  # risultati di attrezzi, avvisi di sistema
                chi = "tu" if ruolo == "user" else "claude"
                if messaggi and messaggi[-1]["chi"] == chi == "claude":
                    messaggi[-1]["testo"] += "\n\n" + testo
                else:
                    messaggi.append({"chi": chi, "testo": testo, "ora": d.get("timestamp", "")})
    except OSError:
        return []
    return messaggi[-STORIA_MAX:]


class Dialogo:
    """La chat con un Claude Code che resta acceso (13/11: «deve essere veloce»).

    Prima ogni messaggio avviava `claude -p` da capo: ~8 s di avvio per ~1 s di risposta.
    Ora il processo parte una volta (anche in anticipo, con `prepara`) e riceve i messaggi
    su stdin in stream-json: dal secondo messaggio la risposta comincia in ~1-2 s.
    I messaggi mandati mentre lavora entrano in coda (il motore li unisce nel turno
    successivo): li seguiamo per uuid grazie all'eco di --replay-user-messages.
    Risorse: un solo processo; si spegne da solo dopo INATTIVO_S di silenzio o se la RAM
    disponibile scende sotto MINIMO_MB mentre è fermo. Gli eventi arrivano ad
    `avvisa(tipo, dati)` dal thread di lettura (chi la usa li riporta nel thread di GTK).
    """

    INATTIVO_S = 3600  # 60 min (13/11: a 15 si spegneva troppo spesso)

    def __init__(self, avvisa):
        self.avvisa = avvisa
        self.processo = None
        self.firma = None          # (voce, modello, effort) del processo acceso
        self.attesi = []           # uuid mandati e non ancora presi dal motore
        self.turno = False         # il motore sta lavorando a un turno
        self.fermando = False
        self.scritto = False       # nel messaggio corrente è arrivato testo in streaming
        self.ultimo = time.time()
        self.lock = threading.Lock()
        self.anomalie = {}         # voce → ultima cosa andata storta (sparisce alla prima risposta buona)
        threading.Thread(target=self._sentinella, daemon=True).start()

    @property
    def vivo(self):
        return self.processo is not None and self.processo.poll() is None

    @property
    def occupato(self):
        return self.vivo and (self.turno or bool(self.attesi))

    def _firma(self):
        imp = leggi_impostazioni()
        return (leggi_voce(), imp["modello"], imp["effort"])

    def _avvia(self, firma):
        voce, modello, effort = firma
        v = VOCI[voce]
        comando = [CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json",
                   "--verbose", "--include-partial-messages", "--replay-user-messages",
                   "--permission-mode", "auto", "--append-system-prompt", v["istruzioni"]]
        if modello:
            comando += ["--model", modello]
        if effort:
            comando += ["--effort", effort]
        sid = leggi_sessione(voce)
        if trascrizione(voce, sid):
            comando += ["--resume", sid]
        errori = self._errori()
        try:
            processo = subprocess.Popen(
                comando, cwd=v["cwd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=errori, text=True, start_new_session=True)
        finally:
            if errori is not subprocess.DEVNULL:
                errori.close()
        self.processo, self.firma = processo, firma
        self.avvisa("motore", f"acceso ({'ripresa' if '--resume' in comando else 'chat nuova'}, "
                              f"{ram_disponibile_mb()} MB liberi)")
        self.attesi, self.turno, self.fermando = [], False, False
        self.ultimo = time.time()
        threading.Thread(target=self._leggi, args=(processo, voce), daemon=True).start()

    @staticmethod
    def _errori():
        """Gli errori del motore in un file (riscritto a ogni accensione), non nel nulla."""
        try:
            os.makedirs(os.path.dirname(ERRORI), exist_ok=True)
            return open(ERRORI, "w", encoding="utf-8")
        except OSError:
            return subprocess.DEVNULL

    def chiudi(self, motivo=None):
        """Spegne il processo acceso (se c'è): stdin chiuso, poi terminate se non esce."""
        p, self.processo, self.firma = self.processo, None, None
        self.attesi, self.turno = [], False
        if p is None or p.poll() is not None:
            return
        if motivo:
            self.avvisa("motore", "spento: " + motivo)

        def via():
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.terminate()
        threading.Thread(target=via, daemon=True).start()

    def prepara(self):
        """Accende il motore in anticipo (si apre la chat o si comincia a scrivere)."""
        firma = self._firma()
        if firma[0] not in VOCI:
            return None  # nessun agente: non c'è niente da accendere
        if self.vivo and self.firma == firma:
            return None
        if self.occupato:
            return None
        if e_codex(firma[0]):
            self.chiudi("la chat passa a " + VOCI[firma[0]]["nome"])
            return None  # Codex parte a ogni messaggio: non c'è niente da accendere prima
        if ram_disponibile_mb() < MINIMO_MB:
            return None
        self.chiudi("impostazioni o voce cambiate")
        try:
            self._avvia(firma)
        except OSError:
            return None
        return None

    def _scrivi(self, oggetto):
        self.processo.stdin.write(json.dumps(oggetto) + "\n")
        self.processo.stdin.flush()

    def chiedi(self, testo):
        firma = self._firma()
        if firma[0] not in VOCI:
            return NESSUN_AGENTE
        if e_codex(firma[0]):
            return self._chiedi_codex(testo, firma)
        if not (self.vivo and self.firma == firma):
            if self.occupato:
                return "Sto ancora rispondendo con le impostazioni di prima: aspetta o premi Ferma."
            libera = ram_disponibile_mb()
            if libera < MINIMO_MB:
                return f"Memoria quasi piena ({libera} MB liberi): chiudi qualcosa e riprova."
            self.chiudi("impostazioni o voce cambiate")
            try:
                self._avvia(firma)
            except OSError as e:
                return f"Non riesco ad avviare Claude: {e}"
        uid = str(uuid.uuid4())
        with self.lock:
            self.attesi.append(uid)
            self.ultimo = time.time()
        try:
            self._scrivi({"type": "user", "uuid": uid,
                          "message": {"role": "user", "content": testo}})
        except (OSError, ValueError) as e:
            with self.lock:
                self.attesi = [u for u in self.attesi if u != uid]
            self.chiudi(f"scrittura fallita ({e})")
            return f"Il collegamento con Claude si è chiuso ({e}): riprova."
        return None

    def _chiedi_codex(self, testo, firma):
        """Un messaggio a un agente Codex: un `codex exec` (o il suo lanciatore) che risponde e si chiude."""
        voce, _, effort = firma
        if self.occupato:
            return f"{VOCI[voce]['nome']} sta ancora rispondendo: aspetta o premi Ferma."
        libera = ram_disponibile_mb()
        if libera < MINIMO_MB:
            return f"Memoria quasi piena ({libera} MB liberi): chiudi qualcosa e riprova."
        self.chiudi("la chat passa a " + VOCI[voce]["nome"])
        sid = leggi_sessione(voce)
        comando = [programma_codex(voce), "exec"]
        if trascrizione(voce, sid):
            comando += ["resume", sid]
        else:
            testo = VOCI[voce]["istruzioni"] + "\n\n" + testo  # solo al primo messaggio
        comando += ["--json", "--skip-git-repo-check"]
        if effort in EFFORT_CODEX:
            comando += ["-c", f'model_reasoning_effort="{effort}"']
        comando.append("-")  # il testo arriva da stdin, mai sulla riga di comando
        errori = self._errori()
        try:
            processo = subprocess.Popen(
                comando, cwd=VOCI[voce]["cwd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=errori, text=True, start_new_session=True)
        except OSError as e:
            return f"Non riesco ad avviare {VOCI[voce]['nome']}: {e}"
        finally:
            if errori is not subprocess.DEVNULL:
                errori.close()
        self.processo, self.firma = processo, firma
        self.attesi, self.turno, self.fermando = [], True, False
        self.ultimo = time.time()
        try:
            processo.stdin.write(testo)
            processo.stdin.close()
        except OSError as e:
            self.chiudi(f"scrittura fallita ({e})")
            return f"Il collegamento con {VOCI[voce]['nome']} si è chiuso ({e}): riprova."
        self.avvisa("preso", "")
        threading.Thread(target=self._leggi_codex, args=(processo, voce), daemon=True).start()
        return None

    NOMI_CODEX = {"command_execution": "uso il terminale", "file_change": "modifico un file",
                  "web_search": "cerco sul web", "mcp_tool_call": "uso uno strumento"}

    def _leggi_codex(self, processo, voce):
        inizio, esito_errore, finito = time.time(), False, False
        for riga in processo.stdout:
            try:
                d = json.loads(riga)
            except ValueError:
                continue
            if processo is not self.processo:
                continue
            self.ultimo = time.time()
            tipo = d.get("type")
            item = d.get("item") or {}
            if tipo == "thread.started" and d.get("thread_id"):
                salva_sessione(d["thread_id"], voce)
            elif tipo == "item.started" and item.get("type") in self.NOMI_CODEX:
                self.avvisa("attrezzo", self.NOMI_CODEX[item["type"]])
            elif tipo == "item.completed" and item.get("type") == "agent_message" and item.get("text"):
                self.avvisa("nuovo", "")
                self.avvisa("pezzo", item["text"])
            elif tipo == "turn.completed":
                finito = True
                lim = limiti_da_codex()
                if lim:
                    self.avvisa("limiti", lim)
                uso = contesto_da_sessione(voce)
                if uso:
                    salva_contesto(voce, **uso)
                    self.avvisa("contesto", {"token": uso["token"], "cache": uso["cache"], "voce": voce})
                    if uso.get("finestra"):
                        self.avvisa("finestra", uso["finestra"])
            elif tipo in ("turn.failed", "error"):
                esito_errore = True
                msg = (d.get("error") or {}).get("message") or d.get("message") or ""
                if msg:
                    self.avvisa("pezzo", "⚠ " + str(msg)[:300])
        codice = processo.wait()
        if processo is not self.processo:
            return
        fermato = self.fermando
        if codice and not fermato:
            self.avvisa("motore", f"{VOCI[voce]['nome']}: uscito con codice {codice}" + ultimo_errore())
        self.processo, self.firma, self.attesi, self.turno, self.fermando = None, None, [], False, False
        self._segna(voce, esito_errore or not finito, fermato,
                    f"l'ultima risposta è fallita (codice {codice})" + ultimo_errore())
        self.avvisa("fine", {"errore": (esito_errore or not finito) and not fermato, "fermato": fermato,
                             "negati": 0, "secondi": round(time.time() - inizio), "ancora": False})

    def ferma(self):
        """Interrompe la risposta in corso senza spegnere il motore; se non risponde, lo spegne."""
        if not self.occupato:
            return
        self.fermando = True
        if self.firma and e_codex(self.firma[0]):
            # Codex: un processo per messaggio. Si chiude tutto il gruppo (lanciatore + codex).
            try:
                os.killpg(self.processo.pid, signal.SIGTERM)
            except OSError:
                pass
            return
        try:
            self._scrivi({"type": "control_request", "request_id": "ferma-" + uuid.uuid4().hex[:8],
                          "request": {"subtype": "interrupt"}})
        except (OSError, ValueError):
            self.processo.terminate()
            return
        p = self.processo

        def controlla():
            time.sleep(8)
            if p is self.processo and self.fermando and self.occupato:
                p.terminate()
        threading.Thread(target=controlla, daemon=True).start()

    def spegni(self):
        """Alla chiusura del Guscio."""
        p = self.processo
        self.chiudi("chiusura del Guscio")
        if p is not None and p.poll() is None:
            p.terminate()

    def _sentinella(self):
        while True:
            time.sleep(30)
            if self.vivo and not self.occupato:
                fermo = time.time() - self.ultimo
                libera = ram_disponibile_mb()
                if fermo > self.INATTIVO_S:
                    self.chiudi(f"{round(fermo / 60)} min senza messaggi")
                elif libera < MINIMO_MB:
                    self.chiudi(f"RAM bassa ({libera} MB liberi)")

    def _segna(self, voce, errore, fermato, testo):
        if errore and not fermato:
            self.anomalie[voce] = testo
        elif not errore and not fermato:
            self.anomalie.pop(voce, None)

    def _leggi(self, processo, voce):
        inizio = time.time()
        comandi_mandati = False
        for riga in processo.stdout:
            try:
                d = json.loads(riga)
            except ValueError:
                continue
            if processo is not self.processo:
                continue
            self.ultimo = time.time()
            tipo = d.get("type")
            if tipo == "system":
                st = d.get("subtype")
                if st == "init":
                    if d.get("session_id"):
                        salva_sessione(d["session_id"], voce)
                    if d.get("slash_commands") and not comandi_mandati:
                        comandi_mandati = True
                        salva_comandi(d["slash_commands"])
                        self.avvisa("comandi", d["slash_commands"])
                elif st == "compact_boundary":
                    self.avvisa("attrezzo", "conversazione compattata")
            elif tipo == "user":
                u = d.get("uuid")
                with self.lock:
                    if u in self.attesi:
                        self.attesi.remove(u)
                        if not self.turno:
                            inizio = time.time()
                        self.turno = True
                        self.avvisa("preso", u)
            elif tipo == "stream_event":
                ev = d.get("event", {})
                delta = ev.get("delta", {})
                if ev.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                    self.scritto = True
                    self.avvisa("pezzo", delta.get("text", ""))
                elif ev.get("type") == "message_start":
                    self.scritto = False
                    self.avvisa("nuovo", "")
                    u = ev.get("message", {}).get("usage") or {}
                    letti = u.get("cache_read_input_tokens") or 0
                    scritti = u.get("cache_creation_input_tokens") or 0
                    totale = (u.get("input_tokens") or 0) + letti + scritti
                    if totale:
                        salva_contesto(voce, token=totale, cache=letti)
                        self.avvisa("contesto", {"token": totale, "cache": letti, "voce": voce})
            elif tipo == "assistant":
                for b in d.get("message", {}).get("content", []):
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        nome = b.get("name", "")
                        self.avvisa("attrezzo", NOMI_ATTREZZI.get(nome, "uso " + nome))
                    elif b.get("type") == "text" and not self.scritto and b.get("text"):
                        # Risposte senza streaming (es. i comandi /context, /usage).
                        self.avvisa("pezzo", b["text"])
                self.scritto = False
            elif tipo == "rate_limit_event":
                lim = limiti_da_claude(d.get("rate_limit_info") or {})
                if lim:
                    self.avvisa("limiti", lim)
            elif tipo == "control_response":
                coda = (d.get("response", {}).get("response") or {}).get("still_queued")
                if isinstance(coda, list):
                    with self.lock:
                        self.attesi = [u for u in self.attesi if u in coda]
            elif tipo == "result":
                finestre = [m.get("contextWindow") for m in (d.get("modelUsage") or {}).values()
                            if isinstance(m, dict) and m.get("contextWindow")]
                if finestre:
                    salva_contesto(voce, finestra=max(finestre))
                    self.avvisa("finestra", max(finestre))
                with self.lock:
                    self.turno = False
                    ancora = bool(self.attesi)
                esito = {
                    "errore": bool(d.get("is_error")) and not self.fermando,
                    "negati": len(d.get("permission_denials") or []),
                    "secondi": round(time.time() - inizio),
                    "ancora": ancora,
                }
                if self.fermando:
                    esito["fermato"] = True
                    if not ancora:
                        self.fermando = False
                inizio = time.time()
                self._segna(voce, esito["errore"], self.fermando or esito.get("fermato"),
                            "l'ultima risposta è finita con un errore")
                self.avvisa("fine", esito)
        codice = processo.wait()
        if processo is self.processo:
            self.avvisa("motore", ("fermato con Ferma" if self.fermando else
                                   f"crollato da solo (codice {codice})") + ultimo_errore())
            if not self.fermando:
                self.anomalie[voce] = f"il motore si è chiuso da solo (codice {codice})" + ultimo_errore()
            # Il motore si è chiuso da solo (errore, terminate): niente resta in sospeso.
            pendenti = self.turno or bool(self.attesi)
            self.processo, self.firma, self.attesi, self.turno = None, None, [], False
            if pendenti:
                self.avvisa("fine", {"errore": not self.fermando, "fermato": self.fermando,
                                     "negati": 0, "secondi": 0, "ancora": False})
            self.fermando = False


COMANDI = os.path.join(HOME, ".local", "state", "k1", "dialogo-comandi.json")
ERRORI = os.path.join(HOME, ".local", "state", "k1", "dialogo-errori.log")


def ultimo_errore():
    """L'ultima riga non vuota degli errori del motore, breve, per il Registro."""
    try:
        with open(ERRORI, encoding="utf-8", errors="replace") as f:
            righe = [r.strip() for r in f if r.strip()]
        return (": " + righe[-1][:200]) if righe else ""
    except OSError:
        return ""


def salva_comandi(elenco):
    """I comandi / che Claude Code accetta in questa modalità: servono ai suggerimenti della chat."""
    try:
        os.makedirs(os.path.dirname(COMANDI), exist_ok=True)
        with open(COMANDI, "w", encoding="utf-8") as f:
            json.dump([str(c)[:80] for c in elenco][:400], f)
    except OSError:
        pass


def leggi_comandi():
    try:
        with open(COMANDI, encoding="utf-8") as f:
            return [c for c in json.load(f) if isinstance(c, str)]
    except (OSError, ValueError):
        return []


# --- Stato degli agenti, per l'elenco in alto a sinistra nella chat (13/11) ---------
# verde = installato, account collegato, servizio raggiungibile; rosso = manca una di queste;
# giallo = funziona ma c'è un'anomalia (ultima risposta fallita, RAM bassa, limite quasi finito).
SERVIZI = {"claude": ("api.anthropic.com", 443), "codex": ("chatgpt.com", 443)}
_rete = {}  # servizio → (quando, raggiungibile): non ricontrollo più di una volta al minuto


def _raggiungibile(servizio):
    quando, ok = _rete.get(servizio, (0, False))
    if time.time() - quando < 60:
        return ok
    try:
        socket.create_connection(SERVIZI[servizio], timeout=3).close()
        ok = True
    except OSError:
        ok = False
    _rete[servizio] = (time.time(), ok)
    return ok


def limite_codex():
    """Percentuale del limite d'uso di Codex, dall'ultimo token_count registrato (o None)."""
    ultimo = None
    for cartella, _, file in os.walk(cartella_codex()):
        for nome in file:
            if nome.startswith("rollout-") and nome.endswith(".jsonl"):
                p = os.path.join(cartella, nome)
                if ultimo is None or os.path.getmtime(p) > os.path.getmtime(ultimo):
                    ultimo = p
    if not ultimo:
        return None
    try:
        with open(ultimo, "rb") as f:
            f.seek(max(0, os.path.getsize(ultimo) - 200_000))
            righe = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for riga in reversed(righe):
        if '"rate_limits"' in riga:
            try:
                rl = (json.loads(riga).get("payload") or {}).get("rate_limits") or {}
                return (rl.get("primary") or {}).get("used_percent")
            except ValueError:
                continue
    return None


def stato_agenti(dl=None):
    """Elenco degli agenti con colore e nota. Fa controlli di rete: chiamarlo fuori dal thread di GTK."""
    attiva = leggi_voce()
    ram = ram_disponibile_mb()
    elenco = []
    for voce, v in VOCI.items():
        rossi, gialli = [], []
        if e_codex(voce):
            servizio = "codex"
            lanciatore = v.get("lanciatore")
            if lanciatore and not os.access(lanciatore, os.X_OK):
                rossi.append("lanciatore mancante")
            elif not lanciatore and not motori.percorso("codex"):
                rossi.append("Codex non installato")
            if not os.path.exists(os.path.join(HOME, ".codex", "auth.json")):
                rossi.append("Codex non collegato all'account")
            uso = limite_codex()
            if uso is not None and uso >= 80:
                gialli.append(f"limite d'uso al {round(uso)}%")
        else:
            servizio = "claude"
            if not os.access(CLAUDE, os.X_OK):
                rossi.append("Claude Code non installato")
            if not os.path.exists(os.path.join(HOME, ".claude", ".credentials.json")):
                rossi.append("Claude Code non collegato all'account")
            if not os.path.isdir(v["cwd"]):
                rossi.append("stanza mancante")
        if not rossi and not _raggiungibile(servizio):
            rossi.append("servizio non raggiungibile (rete?)")
        if dl is not None and dl.anomalie.get(voce):
            gialli.append(dl.anomalie[voce])
        if ram < MINIMO_MB:
            gialli.append(f"RAM bassa ({ram} MB liberi)")
        colore = "rosso" if rossi else "giallo" if gialli else "verde"
        acceso = dl is not None and dl.vivo and dl.firma and dl.firma[0] == voce
        nota = "; ".join(rossi or gialli) or ("sta rispondendo" if acceso and dl.occupato else
                                              "in linea" + (" · motore acceso" if acceso else ""))
        elenco.append({"voce": voce, "nome": v["nome"], "colore": colore, "nota": nota[:160],
                       "attiva": voce == attiva})
    return elenco


# --- Limiti dell'abbonamento, per le barre della chat (13/11) ------------------------
# Gli agenti Claude usano l'abbonamento Claude: il motore li manda a ogni risposta
# (rate_limit_event, finestre di 5 ore e di 7 giorni). Quelli Codex usano ChatGPT: Codex li
# scrive nelle sue trascrizioni (token_count → rate_limits). Salvati su disco, così le barre
# ci sono anche appena si riapre il Guscio, con l'ora dell'ultimo aggiornamento.
def _file_limiti(servizio):
    return os.path.join(HOME, ".local", "state", "k1", f"limiti-{servizio}.json")


def _salva_limiti(servizio, finestre):
    dati = {"servizio": servizio, "finestre": finestre, "aggiornato": int(time.time())}
    try:
        os.makedirs(os.path.dirname(_file_limiti(servizio)), exist_ok=True)
        with open(_file_limiti(servizio), "w", encoding="utf-8") as f:
            json.dump(dati, f)
    except OSError:
        pass
    return dati


NOMI_FINESTRE = {"five_hour": ("5 ore", 5 * 3600), "seven_day": ("Settimana", 7 * 86400)}


def limiti_da_claude(info):
    finestre = []
    for chiave, (nome, durata) in NOMI_FINESTRE.items():
        w = (info.get("unifiedWindows") or {}).get(chiave)
        if not isinstance(w, dict) or w.get("utilization") is None:
            continue
        finestre.append({"tipo": chiave, "nome": nome, "durata": durata,
                         "uso": round(float(w["utilization"]) * 100, 1),
                         "reset": int(w.get("resetsAt") or 0), "stato": w.get("status", "")})
    return _salva_limiti("claude", finestre) if finestre else None


def _nome_minuti(minuti):
    return {300: "5 ore", 10080: "Settimana", 43200: "30 giorni"}.get(minuti) or (
        f"{round(minuti / 1440)} giorni" if minuti >= 1440 else f"{round(minuti / 60)} ore")


def limiti_da_codex():
    """Le finestre di Codex dall'ultimo rate_limits registrato nelle trascrizioni."""
    ultimo = None
    for cartella, _, file in os.walk(cartella_codex()):
        for nome in file:
            if nome.startswith("rollout-") and nome.endswith(".jsonl"):
                p = os.path.join(cartella, nome)
                if ultimo is None or os.path.getmtime(p) > os.path.getmtime(ultimo):
                    ultimo = p
    if not ultimo:
        return None
    try:
        with open(ultimo, "rb") as f:
            f.seek(max(0, os.path.getsize(ultimo) - 200_000))
            righe = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for riga in reversed(righe):
        if '"rate_limits"' not in riga:
            continue
        try:
            rl = (json.loads(riga).get("payload") or {}).get("rate_limits") or {}
        except ValueError:
            continue
        finestre = []
        for chiave in ("primary", "secondary"):
            w = rl.get(chiave)
            if isinstance(w, dict) and w.get("used_percent") is not None:
                minuti = int(w.get("window_minutes") or 0)
                finestre.append({"tipo": chiave, "nome": _nome_minuti(minuti), "durata": minuti * 60,
                                 "uso": float(w["used_percent"]), "reset": int(w.get("resets_at") or 0)})
        return _salva_limiti("codex", finestre) if finestre else None
    return None


def leggi_limiti(voce=None):
    """Gli ultimi limiti noti per il servizio della voce (claude o codex), o un vuoto."""
    servizio = "codex" if e_codex(voce or leggi_voce()) else "claude"
    try:
        with open(_file_limiti(servizio), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d.get("finestre"), list):
            return d
    except (OSError, ValueError):
        pass
    if servizio == "codex":
        return limiti_da_codex() or {"servizio": servizio, "finestre": []}
    return {"servizio": servizio, "finestre": []}

