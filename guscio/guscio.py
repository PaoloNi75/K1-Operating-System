#!/usr/bin/env python3
"""K1 — Guscio, prototipo del passo 1a.

Una finestra a schermo intero (dentro GNOME su Ubuntu, dentro labwc su K1) che mostra l'interfaccia HTML
(interfaccia/index.html) con GTK4 + WebKit. Nessuna installazione.

Sicurezza: la pagina non può eseguire comandi. Può solo chiedere azioni
per nome (es. "browser", "Documenti"); qui c'è l'elenco chiuso di quelle
permesse. Ogni azione finisce nel Registro.

Navigatore: ogni 2 secondi guarda le finestre aperte (finestre.py) e le
raggruppa per voce della colonna; la pagina mostra il pallino dorato e
può chiedere solo di riportare davanti una di quelle finestre.

Tasti: Ctrl+Q esce, F11 schermo intero sì/no, Esc torna a Claude.
"""
import base64
import agenti
import custode
import datetime
import glob
import json
import os
import pwd
import re
import subprocess
import threading
import time

import gi

import dialogo
import esplora
import finestre
import motori
import schede
import segreti
import privata
import ripristino
import squadra
import terminale
import sfondi

# Nota: su Ubuntu 24.04 la gabbia bwrap di WebKit ha bisogno di un profilo
# AppArmor che permetta i namespace utente (vedi K1-Guscio.md, passo 1a).
# Va avviato direttamente (./guscio.py), così il profilo si aggancia.

# Disegno semplice (cairo): sulla vecchia scheda AMD risparmia ~40 MB di RAM.
os.environ.setdefault("GSK_RENDERER", "cairo")
# Su K1 (Debian 13, WebKit 2.54, Radeon R2 con driver radeon) il disegno
# DMA-BUF di WebKit lascia la finestra tutta bianca: si usa quello semplice.
os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")

gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gio, GLib, Gtk, WebKit  # noqa: E402

VOCE_PY = os.path.expanduser("~/.local/share/k1/voce/venv/bin/python")

QUI = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
REGISTRO = os.path.join(HOME, ".local", "state", "k1", "registro.log")

# Su quale sistema gira: K1 (Debian + labwc) o Ubuntu (GNOME).
SU_K1 = os.path.exists("/etc/k1-versione")

# Le app della colonna: nome → comando. Provvisorio: molte sono pagine web
# (vedi domanda aperta 3 in K1-Guscio.md). Su Ubuntu Chrome (preferiti e
# account dell'utente, in X11 perché il navigatore lo veda); su K1 Firefox ESR,
# più leggero (decisione 2026-11-05), e il terminale foot.
if SU_K1:
    CHROME = ["firefox-esr"]
    TERMINALE = ["foot"]
else:
    CHROME = ["google-chrome-stable", "--ozone-platform=x11"]
    TERMINALE = ["gnome-terminal"]
APP = {
    # Le finestre degli agenti non sono qui: vengono dal loro campo «finestra» (agenti.py).
    "browser": CHROME,
    "youtube": CHROME + ["https://www.youtube.com"],
    "scacchi": CHROME + ["https://lichess.org"],
    "netflix": CHROME + ["https://www.netflix.com"],
    "testi": CHROME + ["https://docs.google.com/document/"],
    "fogli": CHROME + ["https://docs.google.com/spreadsheets/"],
    "presentazioni": CHROME + ["https://docs.google.com/presentation/"],
    "posta": CHROME + ["https://mail.google.com"],
    "calendario": CHROME + ["https://calendar.google.com"],
    "esperto": TERMINALE,
    # Programmi per lavorare in locale (20/11): pacchetti Debian, leggeri e compatibili.
    "scrivi": ["libreoffice", "--writer"],
    "calcola": ["libreoffice", "--calc"],
    "blocconote": ["mousepad"],
    "calcolatrice": ["galculator"],
    # Gestore delle cartelle (pcmanfm, scelto il 14/11), aperto sulla home (18/11).
    "cartelle": ["pcmanfm", HOME],
    # Sfondi gratuiti e liberi da usare; si salvano in Foto → Sfondi desktop (2026-11-09).
    "sfondi-web": CHROME + ["https://unsplash.com/wallpapers/desktop"],
}
# Navigatore: a quale voce della colonna appartiene una finestra.
# Per i browser decide il titolo della scheda attiva (primo che combacia).
# Le parole si cercano nel titolo (finestre) o in indirizzo + titolo (schede).
VOCI_WEB = [
    ("posta", ("mail.google.com", "gmail", "posta in arrivo")),
    ("calendario", ("calendar.google.com", "google calendar", "calendario")),
    ("testi", ("docs.google.com/document", "documenti google", "google docs")),
    ("fogli", ("docs.google.com/spreadsheets", "fogli google", "google sheets")),
    ("presentazioni", ("docs.google.com/presentation", "presentazioni google", "google slides")),
    ("youtube", ("youtube.com", "youtube")),
    ("netflix", ("netflix.com", "netflix")),
    ("scacchi", ("lichess.org", "chess.com", "lichess", "scacchi")),
]
VOCI_CLASSE = [
    ("testi", ("texteditor", "text-editor", "gedit", "evince", "papers", "zathura")),
    ("foto", ("eog", "loupe", "imv")),
    ("cartelle", ("pcmanfm",)),
    ("musica", ("totem", "rhythmbox", "celluloid", "mpv")),
    ("blocconote", ("mousepad",)),
    ("calcolatrice", ("galculator",)),
]
# Claude: lo stesso richiamo della scorciatoia Ctrl+Alt+K (app desktop,
# portata davanti se già aperta).
CLAUDE = [os.path.join(HOME, "K1", "50-Strumenti", "k1-claude.sh")]
if not os.path.exists(CLAUDE[0]):  # K1 installato con installa-k1.sh
    CLAUDE = ["/opt/k1/bin/k1-agente"]
# Le cartelle grandi: nome mostrato → cartella vera nella home.
CARTELLE = {
    "Documenti": "Documenti",
    "Immagini": "Immagini",
    "Video": "Video",
    "Musica": "Musica",
    "Download": "Download",
    "Progetti": "Progetti",
    "Lavoro": "Lavoro",
    "Famiglia": "Famiglia",
}
# Voci della colonna che aprono una cartella.
APP_CARTELLA = {"foto": "Immagini", "musica": "Musica"}
# Spegni / Riavvia: logind lo permette all'utente seduto, senza sudo.
# La conferma (5 secondi per annullare) la fa la pagina.
ENERGIA = {
    "spegni": (["systemctl", "poweroff"], "Spegnimento"),
    "riavvia": (["systemctl", "reboot"], "Riavvio"),
}


# Nel fumetto basta il nome della scheda o del file, senza il programma.
CODA_TITOLO = re.compile(r"\s[-—–]\s(Google Chrome|Chromium|Mozilla Firefox|Editor di testo)$")


def e_browser(f):
    return any(n in f["classe"] for n in ("chrome", "chromium", "firefox"))


def voce_web(testo):
    testo = testo.lower()
    return next((v for v, parole in VOCI_WEB if any(p in testo for p in parole)), "browser")


def voce_di(f):
    """Voce della colonna per una finestra di finestre.elenco()."""
    classe, titolo = f["classe"], f["titolo"].lower()
    if e_browser(f):
        return voce_web(titolo)
    if "libreoffice" in classe or "soffice" in classe:
        # Writer e Calc sono lo stesso programma: li distingue il titolo (20/11).
        return "calcola" if "calc" in titolo else "scrivi"
    if "terminal" in classe or classe == "foot":
        return "claude" if "claude" in titolo else "esperto"
    for chiave, a in agenti.tutti().items():  # la finestra di un agente porta la sua chiave nella classe
        if a["finestra"] and chiave in classe:
            return chiave
    return next((v for v, nomi in VOCI_CLASSE if any(n in classe for n in nomi)), "altre")


COMANDI_LOCALI = [
    ("/help", "questo elenco"),
    ("/clear", "nuova chat, da zero"),
    ("/model", "cambia modello (fable, opus, sonnet, haiku)"),
    ("/effort", "cambia l'impegno (low, medium, high, xhigh, max)"),
    ("/ferma", "interrompe la risposta (anche Esc)"),
    ("/terminale", "continua questa chat nel terminale"),
]


def comandi_locali():
    """I comandi della chat: quelli fissi più «/nome» per ogni agente delle impostazioni."""
    elenco = list(COMANDI_LOCALI)
    for chiave, a in agenti.tutti().items():
        for parola in [chiave] + a["parole"]:
            if re.fullmatch(r"[a-z0-9-]{1,30}", parola):
                elenco.append(("/" + parola, "passa la chat a " + a["nome"]))
    return elenco


def registra(testo):
    testo = segreti.nascondi(testo)  # chiavi e token mai in chiaro (segreti.py)
    os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
    ora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(REGISTRO, "a", encoding="utf-8") as f:
        f.write(f"{ora}  {testo}\n")


def scambio(da, a, testo):
    """Un messaggio della chat nella pagina «Squadra». Un guasto qui non deve mai fermare la chat."""
    try:
        squadra.registra_scambio(da, a, testo)
    except Exception as e:
        registra(f"Errore negli scambi della Squadra: {e}")


def nome_utente():
    gecos = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    return (gecos or pwd.getpwuid(os.getuid()).pw_name).split()[0].capitalize()


def batteria():
    """Livello e stato della batteria da /sys, None se non c'è (fisso)."""
    for cartella in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        try:
            with open(os.path.join(cartella, "capacity")) as f:
                livello = int(f.read().strip())
            with open(os.path.join(cartella, "status")) as f:
                stato = f.read().strip()
        except (OSError, ValueError):
            continue
        return {"livello": livello, "carica": stato in ("Charging", "Full", "Not charging")}
    return None


CASSETTO = os.path.join(HOME, "K1", "cassetto")
BARRA = os.path.join(HOME, ".local", "state", "k1", "barra.json")


def biglietti():
    """I biglietti tra agenti (cassetto della Casa): solo lettura, più recenti prima."""
    elenco = []
    for f in sorted(glob.glob(os.path.join(CASSETTO, "*.md")), reverse=True):
        if os.path.basename(f) == "LEGGIMI.md":
            continue
        try:
            with open(f, encoding="utf-8") as h:
                testo = h.read(20000)
        except OSError:
            continue
        testa, _, corpo = testo.partition("\n\n")
        campi = {}
        for riga in testa.splitlines():
            k, sep, v = riga.partition(":")
            if sep:
                campi[k.strip().lower()] = v.strip()
        elenco.append({"da": campi.get("da", "?"), "a": campi.get("a", "?"),
                       "quando": campi.get("quando", ""), "su": campi.get("su", os.path.basename(f)),
                       "stato": campi.get("stato", "aperto"), "testo": corpo.strip()})
    return elenco


def leggi_ordine():
    try:
        with open(BARRA, encoding="utf-8") as f:
            d = json.load(f)
        return [str(x)[:30] for x in d.get("ordine", [])][:40]
    except (OSError, ValueError, AttributeError):
        return []


class Guscio(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="K1")
        self.set_default_size(1366, 768)

        self.web = WebKit.WebView()
        # I messaggi console.log della pagina finiscono in guscio.log (diagnosi).
        self.web.get_settings().set_enable_write_console_messages_to_stdout(True)
        ucm = self.web.get_user_content_manager()
        ucm.register_script_message_handler("k1", None)
        ucm.connect("script-message-received::k1", self.su_messaggio)
        self.web.connect("load-changed", self.su_caricata)
        self.web.connect("decide-policy", self.su_navigazione)
        # Gli agenti di chi usa il PC (nomi, colori, icone) arrivano alla pagina prima dei suoi script:
        # la pagina non ne conosce nessuno di suo (fase 1 del lancio).
        ucm.add_script(WebKit.UserScript.new(
            "window.K1_AGENTI = " + json.dumps(agenti.per_pagina()).replace("<", "\\u003c") + ";",
            WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserScriptInjectionTime.START, None, None))
        self.pagina = "file://" + os.path.join(QUI, "interfaccia", "index.html")
        self.web.load_uri(self.pagina)
        self.set_child(self.web)

        self.rete = Gio.NetworkMonitor.get_default()
        self.rete.connect("network-changed", lambda *a: self.invia_stato())
        GLib.timeout_add_seconds(30, self.invia_stato)
        self.esplora = esplora.Esplora(HOME, CARTELLE)
        sfondi.assicura_cartella()
        # Ogni immagine nuova scaricata dal browser passa in Foto › Sfondi desktop.
        self.vedetta = sfondi.Vedetta(self.immagine_arrivata)
        self.finestre = finestre.Finestre()
        self.aperte, self.gruppi = {}, None
        # Schede di Chrome dall'estensione K1 Schede (se c'è): aggiornate subito.
        self.schede = schede.Schede(lambda: self.guarda_finestre() and None)
        self.tab = {}
        GLib.timeout_add_seconds(2, self.guarda_finestre)
        self.dialogo = dialogo.Dialogo(
            lambda tipo, dati: GLib.idle_add(self.da_claude, tipo, dati))
        self._agenti_squadra = (float("-inf"), [])
        self._privata_occupati = set()  # agenti che stanno rispondendo nella chat privata della Squadra
        # Terminale vero dell'agente nella CLI della Squadra: uno alla volta, uscita a pacchetti verso la pagina.
        self._cli_agente, self._cli_buffer, self._cli_lock, self._cli_in_volo = "", [], threading.Lock(), False
        self.terminale = terminale.Terminale(self._cli_uscita, lambda c: GLib.idle_add(self._cli_fine, c))  # cache dello stato agenti per la pagina Squadra
        self.connect("close-request", lambda *a: self.dialogo.spegni() or self.schede.chiudi() or self.terminale.ferma() or False)
        self.fullscreen()
        registra("Guscio acceso")

    # --- verso la pagina -------------------------------------------------
    def js(self, funzione, dati):
        codice = f"window.K1 && K1.{funzione}({json.dumps(dati)});"
        self.web.evaluate_javascript(codice, -1, None, None, None, None, None)

    def invia_stato(self):
        self.js("stato", {
            "nome": nome_utente(),
            "motore": "Motore: cloud",
            "rete": "Rete: connessa" if self.rete.get_network_available() else "Rete: assente",
            "ripristino": ripristino.ultima_foto(HOME),
            "batteria": batteria(),
            "impostazioni": dialogo.leggi_impostazioni(),
            "biglietti_aperti": sum(1 for b in biglietti() if b["stato"] == "aperto"),
            "ordine": leggi_ordine(),
            "contesto": dialogo.leggi_contesto(),
            "sfondo": self.sfondo_salvato(),
            "voce": dialogo.leggi_voce(),
        })
        return True

    def immagine_arrivata(self, nome):
        registra("Sfondi: un'immagine scaricata spostata in Foto › Sfondi desktop")
        self.js("avviso", "Immagine salvata in Foto › Sfondi desktop: la trovi in «Cambia sfondo».")

    def sfondo_salvato(self):
        try:
            return sfondi.leggi()
        except Exception as e:  # uno sfondo rotto non deve fermare lo stato
            registra(f"Sfondo non leggibile: {type(e).__name__}")
            return {"id": "s0", "tipo": "sfumatura", "numero": 0}

    def guarda_finestre(self):
        elenco = self.finestre.elenco()
        self.aperte = {f["id"]: f for f in elenco}
        gruppi = {}
        con_schede = self.schede.elenco is not None
        if con_schede:
            # Con l'estensione: al posto delle finestre di Chrome, le sue schede.
            # L'indirizzo serve solo a scegliere la voce: alla pagina va il titolo.
            self.tab = {t["id"]: t for t in self.schede.elenco}
            numero = {}
            for t in self.schede.elenco:
                n = numero.setdefault(t.get("finestra"), len(numero) + 1)
                dati = {"id": f"s{t['id']}", "titolo": str(t.get("titolo", ""))[:160],
                        "ridotta": bool(t.get("ridotta")), "finestra": n,
                        "attiva": bool(t.get("attiva"))}
                voce = voce_web(str(t.get("url", "")) + " " + dati["titolo"])
                if voce != "browser":
                    gruppi.setdefault(voce, []).append(dati)
                gruppi.setdefault("browser", []).append(dati)
        for f in elenco:
            if con_schede and e_browser(f):
                continue
            dati = {"id": str(f["id"]), "titolo": CODA_TITOLO.sub("", f["titolo"]),
                    "ridotta": f["ridotta"]}
            voce = voce_di(f)
            gruppi.setdefault(voce, []).append(dati)
            # Una finestra del browser su Gmail accende Posta, ma anche Browser:
            # il browser resta aperto (voluto).
            if voce != "browser" and e_browser(f):
                gruppi.setdefault("browser", []).append(dati)
        if gruppi != self.gruppi:
            self.gruppi = gruppi
            self.js("finestre", gruppi)
        return True

    def su_navigazione(self, web, decisione, tipo):
        # La finestra del Guscio mostra solo la sua pagina, mai altro.
        if tipo in (WebKit.PolicyDecisionType.NAVIGATION_ACTION,
                    WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            uri = decisione.get_navigation_action().get_request().get_uri()
            if uri.split("#")[0] != self.pagina:
                registra("Rifiutato: navigazione verso " + uri[:100])
                decisione.ignore()
                return True
        return False

    def su_caricata(self, web, evento):
        if evento == WebKit.LoadEvent.FINISHED:
            self.invia_stato()
            self.gruppi = None  # la pagina è nuova: rimanda i pallini

    # --- dalla pagina ----------------------------------------------------
    def su_messaggio(self, ucm, valore):
        try:
            msg = json.loads(valore.to_json(0))
        except (ValueError, TypeError):
            return
        tipo, nome = msg.get("tipo"), msg.get("nome", "")
        if tipo == "app":
            self.apri_app(nome)
        elif tipo == "cartella":
            self.apri_cartella(nome)
        elif tipo == "registro":
            self.js("mostraRegistro", self.leggi_registro())
        elif tipo == "dialogo":
            self.a_claude(nome)
        elif tipo == "agenti":
            self.manda_agenti()
        elif tipo == "nuovo-progetto":
            # dalla pagina Squadra: {"nome", "obiettivo", "squadra": [{"agente", "ruolo"}]}
            try:
                d = json.loads(nome[:4000])
                membri = [m for m in list(d.get("squadra", []))[:12] if isinstance(m, dict)]
            except (ValueError, TypeError, AttributeError):
                d = None
            try:
                if d is None:
                    raise ValueError("dati non validi.")
                id_ = squadra.crea_progetto(d.get("nome", ""), d.get("obiettivo", ""), membri)
                for m in membri:  # chi crea il progetto con questi agenti li autorizza (chat e terminale, 90 giorni)
                    try:
                        custode.autorizza(id_, str(m.get("agente", "")).lower(), ["chat", "terminale"], 90)
                    except (ValueError, OSError, subprocess.SubprocessError) as e:
                        registra(f"Custode: autorizzazione non riuscita per {m.get('agente')}: {e}")
            except (ValueError, OSError) as e:
                self.js("avviso", f"Progetto non creato: {e}")
            else:
                registra("Squadra: nuovo progetto " + id_)
                self.js("progettoCreato", id_)
        elif tipo in ("squadra-profilo", "squadra-privata", "squadra-privata-storia"):
            try:
                d = json.loads(nome[:20000])
                agente = str(d.get("agente", "")).strip().lower()
                if not re.fullmatch(r"[a-z0-9-]{1,30}", agente):
                    raise ValueError("Agente non valido.")
                if tipo == "squadra-profilo":
                    squadra.salva_profilo(agente, d.get("profilo", {}))
                    registra(f"Squadra: profilo di {agente} aggiornato")
                    self.js("avviso", "Profilo salvato.")
                    self.manda_squadra(str(d.get("progetto", "")) if re.fullmatch(r"[a-z0-9-]{0,60}", str(d.get("progetto", ""))) else "")
                elif tipo == "squadra-privata-storia":
                    self.manda_privata(agente)
                else:
                    progetto = str(d.get("progetto", ""))
                    self.chat_privata(agente, str(d.get("testo", ""))[:8000], str(d.get("ruolo", ""))[:60],
                                      progetto if re.fullmatch(r"[a-z0-9-]{1,60}", progetto) else "")
            except (ValueError, TypeError, AttributeError, OSError) as e:
                self.js("avviso", f"Squadra: {e}" if isinstance(e, ValueError) and str(e)[:1].isupper() else "Squadra: richiesta non valida.")
        elif tipo in ("cli-apri", "cli-scrivi", "cli-misura", "cli-chiudi"):
            try:
                self.cli(tipo, json.loads(nome[:200_000]) if nome else {})
            except (ValueError, TypeError, AttributeError, OSError) as e:
                self.js("avviso", f"Terminale: {e}" if isinstance(e, ValueError) and str(e)[:1].isupper() else "Terminale: richiesta non valida.")
        elif tipo == "squadra-faccia":
            # La stellina ✦: faccina costruita (colore + occhi) o immagine fino a 300 KB.
            try:
                d = json.loads(nome[:500_000])
                agente = str(d.pop("agente", ""))
                squadra.salva_faccia(agente, d)
            except (ValueError, TypeError, AttributeError, OSError) as e:
                self.js("avviso", f"Faccina: {e}" if isinstance(e, ValueError) and str(e)[:1].isupper() else "Faccina: dati non validi.")
            else:
                registra(f"Squadra: nuova faccina per {agente}")
                self.js("avviso", "Faccina salvata.")
        elif tipo in ("squadra-autorizza", "squadra-revoca"):
            # Il Custode: chi usa il PC firma (o strappa) il foglio di un agente su un progetto.
            try:
                d = json.loads(nome[:4000])
                progetto, agente = str(d.get("progetto", "")), str(d.get("agente", "")).strip().lower()
                if tipo == "squadra-revoca":
                    custode.revoca(progetto, agente)
                    registra(f"Custode: revocata l'autorizzazione di {agente} su {progetto}")
                    self.js("avviso", f"Autorizzazione di {squadra.nome_visibile(agente)} revocata.")
                else:
                    permessi = [str(p) for p in list(d.get("permessi", []))[:5]]
                    scadenza = custode.autorizza(progetto, agente, permessi, int(d.get("giorni", 30)))
                    registra(f"Custode: {agente} autorizzato su {progetto} ({','.join(permessi)}) fino al {scadenza}")
                    self.js("avviso", f"{squadra.nome_visibile(agente)} autorizzato fino al {scadenza}.")
                self.manda_squadra(progetto)
            except (ValueError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as e:
                self.js("avviso", f"Custode: {e}" if isinstance(e, ValueError) and str(e)[:1].isupper() else "Custode: operazione non riuscita.")
        elif tipo in ("squadra-collega", "squadra-posizioni", "squadra-agente", "squadra-fili", "squadra-ruolo"):
            # Scheda Stato della Squadra: cambia a chi riporta un agente, o dove stanno i riquadri.
            try:
                d = json.loads(nome[:8000])
                progetto = str(d.get("progetto", ""))
                if not re.fullmatch(r"[a-z0-9-]{1,60}", progetto):
                    raise ValueError("progetto non valido.")
                if tipo == "squadra-fili":
                    squadra.salva_fili(progetto, list(d.get("fili", [])))
                elif tipo == "squadra-ruolo":
                    squadra.cambia_ruolo(progetto, str(d.get("agente", "")), str(d.get("ruolo", "")))
                    registra(f"Squadra: in {progetto} {d.get('agente')} ora ha il ruolo «{d.get('ruolo')}»")
                elif tipo == "squadra-agente":
                    motore = str(d.get("motore", "") or motori.PREDEFINITO)
                    if not motori.valido(motore):
                        raise ValueError("Motore sconosciuto.")
                    if not motori.percorso(motore):
                        raise ValueError(f"Il motore {motori.MOTORI[motore]['nome']} non è installato su questo PC.")
                    squadra.imposta_motore(str(d.get("agente", "")), motore)
                    if agenti.aggiungi(str(d.get("agente", "")), str(d.get("agente", "")).capitalize(), motore):
                        # nato nella Squadra, risponde anche nella chat principale scrivendo il suo nome
                        registra(f"Agenti: {d.get('agente')} aggiunto alle impostazioni")
                        self.js("impostati", agenti.per_pagina())
                        self.js("comandi", {"locali": comandi_locali(), "claude": dialogo.leggi_comandi()})
                    squadra.aggiungi_agente(progetto, str(d.get("agente", "")), str(d.get("ruolo", "")), str(d.get("riporta", "")))
                    custode.autorizza(progetto, str(d.get("agente", "")).strip().lower(), ["chat", "terminale"], 90)
                    registra(f"Squadra: nuovo agente {d.get('agente')} in {progetto}, motore {motore}")
                elif tipo == "squadra-collega":
                    squadra.cambia_riporta(progetto, str(d.get("agente", "")), str(d.get("riporta", "")))
                    registra(f"Squadra: in {progetto} {d.get('agente')} ora riporta a {d.get('riporta')}")
                else:
                    squadra.salva_posizioni(progetto, dict(d.get("posizioni", {})))
            except (ValueError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as e:
                self.js("avviso", f"Squadra: {e}" if isinstance(e, ValueError) and str(e)[:1].isupper() else "Squadra: richiesta non valida.")
            else:
                if tipo == "squadra-agente":
                    self.js("agenteCreato", str(d.get("agente", "")).strip().lower())
                if tipo in ("squadra-collega", "squadra-agente", "squadra-ruolo"):
                    self.manda_squadra(progetto)
        elif tipo == "squadra":
            # solo identità di progetto ben fatte; il resto vale «il primo progetto»
            self.manda_squadra(nome if re.fullmatch(r"[a-z0-9-]{0,60}", nome) else "")
        elif tipo == "storia":
            self.invia_stato()  # prima la voce attiva, così il saluto è di chi risponde davvero
            self.js("storia", dialogo.storia(dialogo.leggi_sessione()))
            self.js("limiti", dialogo.leggi_limiti())
            self.js("comandi", {"locali": comandi_locali(), "claude": dialogo.leggi_comandi()})
        elif tipo == "prepara":
            self.dialogo.prepara()
        elif tipo == "nuova-chat":
            if self.dialogo.occupato:
                self.js("avviso", "Aspetta la fine della risposta, poi riprova.")
            else:
                self.nuova_chat()
        elif tipo == "cassetto":
            self.js("mostraCassetto", biglietti())
        elif tipo == "ordine":
            voci = [v[:30] for v in nome.split(",") if re.fullmatch(r"[a-z:]+", v)][:40]
            os.makedirs(os.path.dirname(BARRA), exist_ok=True)
            with open(BARRA, "w", encoding="utf-8") as f:
                json.dump({"ordine": voci}, f)
            registra("Barra laterale: nuovo ordine delle icone")
        elif tipo == "impostazioni":
            modello, _, effort = nome.partition("|")
            self.imposta(modello, effort)
        elif tipo == "sfondi":
            self.js("sfondi", sfondi.elenco())
        elif tipo == "sfondo":
            scelto = sfondi.scegli(nome)
            if scelto is None:
                registra("Rifiutato: sfondo sconosciuto")
                self.js("avviso", "Quello sfondo non c'è più.")
            else:
                # Nel Registro niente nome della foto: potrebbe dire troppo.
                registra("Sfondo cambiato: " + ("una foto" if scelto["tipo"] == "foto" else "sfumatura"))
                self.js("sfondo", scelto)
        elif tipo == "terminale":
            self.continua_nel_terminale()
        elif tipo == "microfono":
            self.microfono()
        elif tipo == "ferma":
            self.dialogo.ferma()
        elif tipo == "claude":
            self.torna_a_claude(nome)
        elif tipo == "esplora":
            self.esplora_cartella(nome)
        elif tipo == "apri-file":
            self.apri_file(nome)
        elif tipo == "finestra":
            self.richiama(nome)
        elif tipo == "energia":
            self.energia(nome)
        elif tipo == "esci":
            registra("Guscio chiuso")
            self.dialogo.spegni()
            self.get_application().quit()
        elif tipo == "schermo":
            if self.is_fullscreen():
                self.unfullscreen()
            else:
                self.fullscreen()

    # --- la chat con Claude ----------------------------------------------
    def nuova_chat(self):
        self.dialogo.chiudi()
        dialogo.nuova_sessione()
        registra("Dialogo: nuova chat chiesta")
        self.js("nuovaChat", None)
        self.dialogo.prepara()

    def imposta(self, modello, effort):
        d = dialogo.salva_impostazioni(modello, effort)
        registra(f"Dialogo: modello={d['modello'] or 'predefinito'} effort={d['effort'] or 'predefinito'}")
        self.invia_stato()
        self.dialogo.prepara()  # se è fermo riparte subito con le impostazioni nuove
        return d

    def comando_locale(self, testo):
        """I comandi / che fa il Guscio (gli altri passano a Claude Code). True se gestito."""
        parole = testo.split()
        nome, arg = parole[0].lower(), (parole[1].lower() if len(parole) > 1 else None)
        if nome in ("/clear", "/nuova", "/new", "/reset"):
            if self.dialogo.occupato:
                self.js("rifiuto", "Aspetta la fine della risposta (o premi Ferma), poi riprova.")
            else:
                self.nuova_chat()
            return True
        if nome in ("/model", "/modello", "/effort", "/impegno"):
            imp = dialogo.leggi_impostazioni()
            elenco = dialogo.MODELLI if nome in ("/model", "/modello") else dialogo.EFFORT
            if arg is None:
                ora = imp["modello"] if elenco is dialogo.MODELLI else imp["effort"]
                scelte = ", ".join(k for k in elenco if k)
                self.js("nota", f"Ora: {elenco[ora]}. Scrivi {nome} seguito da uno tra: {scelte}, predefinito.")
                return True
            if arg in ("predefinito", "default"):
                arg = ""
            if arg not in elenco:
                self.js("rifiuto", f"Non conosco «{arg}». Scelte: {', '.join(k for k in elenco if k)}.")
                return True
            if elenco is dialogo.MODELLI:
                self.imposta(arg, imp["effort"])
            else:
                self.imposta(imp["modello"], arg)
            self.js("nota", f"Fatto: {elenco[arg]}. Vale dalla prossima risposta.")
            return True
        if nome in ("/ferma", "/stop"):
            self.dialogo.ferma()
            return True
        if nome in ("/terminale", "/terminal"):
            self.continua_nel_terminale()
            return True
        if nome in ("/help", "/aiuto", "/?"):
            righe = [f"`{c}` — {d}" for c, d in comandi_locali()]
            self.js("nota", "Comandi della chat:\n\n" + "\n".join("- " + r for r in righe)
                    + "\n\nGli altri comandi `/` (skill, /context, /compact, /usage…) li esegue Claude Code: "
                      "scrivi `/` per vederli.")
            return True
        if re.fullmatch(r"/[a-z0-9-]{1,30}", nome) and dialogo.chiamata(nome[1:]):
            self.a_claude(nome[1:])  # «/nome» vale come scrivere il nome da solo
            return True
        return False

    def a_claude(self, testo):
        testo = testo.strip()[:8000]
        if not testo:
            return
        if testo.startswith("/") and self.comando_locale(testo):
            return
        chi = dialogo.chiamata(testo)
        if chi and chi != dialogo.leggi_voce():
            # Il nome di un agente da solo: la chat passa a lui, qui dentro.
            if self.dialogo.occupato:
                self.js("rifiuto", "Sto ancora rispondendo: aspetta o premi Ferma.")
                return
            dialogo.salva_voce(chi)
            registra("Dialogo: la chat passa a " + dialogo.VOCI[chi]["nome"])
            self.manda_agenti()
            self.js("limiti", dialogo.leggi_limiti(chi))
            if not dialogo.VOCI[chi]["da_capo"]:
                self.js("voce", {"voce": chi, "storia": dialogo.storia(dialogo.leggi_sessione(chi), chi),
                                 "contesto": dialogo.leggi_contesto(chi)})
                if not dialogo.e_risveglio(testo):
                    return
                # un agente con «risveglio»: oltre a tornare a lui, il nome gli arriva (e lo sveglia).
            else:
                dialogo.nuova_sessione(chi)  # «da_capo»: riparte da una chat nuova, come dall'icona
                self.js("voce", {"voce": chi, "storia": [], "chiamata": testo,
                                 "contesto": dialogo.leggi_contesto(chi)})
        problema = self.dialogo.chiedi(testo)
        if problema:
            self.js("rifiuto", problema)
        else:
            registra(f"Dialogo → {dialogo.VOCI[dialogo.leggi_voce()]['nome']}: " + testo[:120])
            scambio(agenti.UTENTE_ID, dialogo.leggi_voce(), testo)
            self.js("pensa", dialogo.ram_disponibile_mb())

    def manda_agenti(self):
        """Lo stato degli agenti per l'elenco della chat: i controlli di rete fuori dal thread di GTK."""
        def lavora():
            try:
                elenco = dialogo.stato_agenti(self.dialogo)
            except Exception as e:  # l'elenco non deve mai far cadere il Guscio
                registra(f"Errore nello stato degli agenti: {e}")
                return
            GLib.idle_add(lambda: self.js("agenti", elenco) or False)
        threading.Thread(target=lavora, daemon=True).start()

    def cli(self, tipo, d):
        if tipo == "cli-scrivi":
            self.terminale.scrivi(base64.b64decode(str(d.get("b64", "")), validate=True)[:65536])
        elif tipo == "cli-misura":
            self.terminale.misura(int(d.get("cols", 100)), int(d.get("rows", 24)))
        elif tipo == "cli-chiudi":
            self.terminale.ferma()
        else:
            agente = str(d.get("agente", "")).strip().lower()
            if not re.fullmatch(r"[a-z0-9-]{1,30}", agente):
                raise ValueError("Agente non valido.")
            if agente in self._privata_occupati:
                raise ValueError(f"{squadra.nome_visibile(agente)} sta rispondendo nella chat privata: aspetta.")
            progetto = str(d.get("progetto", ""))
            if not re.fullmatch(r"[a-z0-9-]{1,60}", progetto) or not custode.permesso(progetto, agente, "terminale"):
                raise ValueError(f"{squadra.nome_visibile(agente)} non è autorizzato al terminale in questo progetto: autorizzalo nel suo profilo.")
            stato = privata.leggi(agente)
            profilo = squadra.leggi_profilo(agente)
            motore = motori.motore_di(agente, profilo)
            if not (agenti.di(agente) or {}).get("lanciatore") and not motori.percorso(motore):
                raise ValueError(f"Il motore di {squadra.nome_visibile(agente)} ({motori.MOTORI[motore]['nome']}) non è installato.")
            persona = squadra.testo_persona(agente, str(d.get("ruolo", ""))[:60], profilo,
                                            strumenti=custode.permesso(progetto, agente, "strumenti"))
            comando, cwd = privata.comando_terminale(agente, stato["sid"], persona, motore=motore)
            self._cli_agente = agente
            self.terminale.avvia(comando, cwd, int(d.get("cols", 100)), int(d.get("rows", 24)))
            registra(f"Squadra: terminale di {agente} aperto")
            self.js("cliStato", {"agente": agente, "vivo": True})

    def _cli_uscita(self, dati):
        # dal thread del terminale: si accumula e si manda alla pagina a pacchetti
        with self._cli_lock:
            self._cli_buffer.append(dati)
            if self._cli_in_volo:
                return
            self._cli_in_volo = True
        GLib.timeout_add(30, self._cli_svuota)

    def _cli_svuota(self):
        with self._cli_lock:
            dati, self._cli_buffer, self._cli_in_volo = b"".join(self._cli_buffer), [], False
        if dati:
            self.js("cliDati", {"b64": base64.b64encode(dati).decode()})
        return False

    def _cli_fine(self, codice):
        registra(f"Squadra: terminale di {self._cli_agente} chiuso ({codice})")
        self.js("cliStato", {"agente": self._cli_agente, "vivo": False, "codice": codice})
        return False

    @staticmethod
    def _stato_scambio(azione):
        """Scrive nel registro della Squadra; un guasto qui non deve mai fermare la chat."""
        try:
            return azione()
        except Exception as e:
            registra(f"Errore nel registro della Squadra: {e}")
            return None

    def manda_privata(self, agente):
        self.js("chatPrivata", {"agente": agente, "storia": privata.leggi(agente)["storia"],
                                "occupato": agente in self._privata_occupati})

    def chat_privata(self, agente, testo, ruolo, progetto=""):
        """Un messaggio nella chat privata della Squadra: un processo, una risposta, fuori dal thread di GTK.
        Ogni messaggio va nel registro del progetto con il suo stato (17/11)."""
        testo = testo.strip()
        if not testo:
            return
        nome = squadra.nome_visibile(agente)
        motivo = None
        if agente in self._privata_occupati:
            motivo = f"{nome} stava ancora rispondendo"
        elif self.terminale.vivo and self._cli_agente == agente:
            motivo = f"il terminale di {nome} era aperto"
        elif not progetto:
            motivo = "scegli prima un progetto"
        elif not custode.permesso(progetto, agente, "chat"):
            motivo = f"{nome} non è autorizzato alla chat in questo progetto ({custode.verifica(progetto, agente)['motivo']})"
        elif dialogo.ram_disponibile_mb() < dialogo.MINIMO_MB:
            motivo = f"memoria quasi piena ({dialogo.ram_disponibile_mb()} MB liberi)"
        if motivo:
            self._stato_scambio(lambda: squadra.registra_scambio(agenti.UTENTE_ID, agente, testo, progetto, invio="da inviare",
                                                                 lavoro="non eseguito", perche=motivo))
            self.js("avviso", f"Messaggio non inviato: {motivo}.")
            return
        self._privata_occupati.add(agente)
        privata.aggiungi(agente, agenti.UTENTE_ID, testo)
        id_scambio = self._stato_scambio(lambda: squadra.registra_scambio(
            agenti.UTENTE_ID, agente, testo, progetto, lavoro="in corso", perche=f"inviato alle {time.strftime('%H:%M')}, {nome} sta lavorando",
            firma_di=agenti.UTENTE_ID))
        self.manda_privata(agente)

        def lavora():
            try:
                stato = privata.leggi(agente)
                profilo = squadra.leggi_profilo(agente)
                motore = motori.motore_di(agente, profilo)
                persona = squadra.testo_persona(agente, ruolo, profilo,
                                                strumenti=custode.permesso(progetto, agente, "strumenti"))
                cmd, cwd = privata.comando(agente, stato["sid"], persona, motore=motore)
                entrata = privata.entrata(agente, stato["sid"], persona, testo, motore=motore)
                fatto = subprocess.run(cmd, cwd=cwd, input=entrata, capture_output=True, text=True,
                                       timeout=900, start_new_session=True)
                risposta, sid = privata.leggi_risposta(agente, fatto.stdout, motore=motore)
                if sid:
                    privata.salva_sid(agente, sid)
                privata.aggiungi(agente, agente, risposta or "(nessuna risposta: riprova)")
                self._stato_scambio(lambda: squadra.aggiorna_scambio(
                    id_scambio, progetto, "eseguito" if risposta else "non eseguito",
                    f"{nome} ha risposto alle {time.strftime('%H:%M')}" if risposta else f"{nome} non ha dato risposta (codice {fatto.returncode})"))
                self._stato_scambio(lambda: squadra.registra_scambio(agente, agenti.UTENTE_ID, "ha risposto" if risposta else "risposta non riuscita",
                                                                     progetto, firma_di=agente))
            except Exception as e:  # la chat privata non deve mai far cadere il Guscio
                privata.aggiungi(agente, agente, "(errore: non sono riuscito a rispondere)")
                self._stato_scambio(lambda: squadra.aggiorna_scambio(id_scambio, progetto, "non eseguito", "errore nel collegamento con l'agente"))
                registra(f"Errore nella chat privata con {agente}: {e}")
            finally:
                self._privata_occupati.discard(agente)
                GLib.idle_add(lambda: self.manda_privata(agente) or False)
        threading.Thread(target=lavora, daemon=True).start()

    def manda_squadra(self, id_progetto):
        """La pagina «Squadra»: progetti, albero, scambi e biglietti, preparati fuori dal thread di GTK.

        La pagina la chiede ogni 3 s quando è aperta: lo stato degli agenti (che guarda rete e file
        di Codex) si rinnova al massimo ogni 20 s, il resto (scambi, biglietti) ogni volta.
        """
        def lavora():
            try:
                quando, elenco = self._agenti_squadra
                if time.monotonic() - quando > 20:
                    elenco = dialogo.stato_agenti(self.dialogo)
                    self._agenti_squadra = (time.monotonic(), elenco)
                dati = squadra.vista(id_progetto, elenco, biglietti())
            except Exception as e:  # la pagina non deve mai far cadere il Guscio
                registra(f"Errore nella pagina Squadra: {e}")
                return
            GLib.idle_add(lambda: self.js("mostraSquadra", dati) or False)
        threading.Thread(target=lavora, daemon=True).start()

    def da_claude(self, tipo, dati):
        if tipo == "motore":
            registra("Dialogo: motore " + dati)
            self.manda_agenti()
            return False
        if tipo == "fine":
            registra("Dialogo: risposta finita " + json.dumps(dati))
            scambio(dialogo.leggi_voce(), agenti.UTENTE_ID, squadra.esito_risposta(dati))
            self.manda_agenti()
        self.js("claude", {"tipo": tipo, "dati": dati})
        return False

    def lancia(self, comando, descrizione, nel_registro=None):
        # nel_registro: cosa scrivere al posto del nome (i nomi dei file
        # possono dire troppo, e il Registro lo legge anche Claude).
        try:
            subprocess.Popen(comando, start_new_session=True,
                             env={**os.environ, **finestre.AMBIENTE_X11},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            registra("Aperto: " + (nel_registro or descrizione))
            self.js("avviso", f"Apro {descrizione}…")
        except OSError as e:
            registra(f"Errore aprendo {nel_registro or descrizione}: {e}")
            self.js("avviso", f"Non riesco ad aprire {descrizione}.")

    def richiama(self, nome):
        if nome.startswith("s"):
            return self.richiama_scheda(nome[1:])
        # Solo finestre viste davvero dall'ultimo controllo, niente altro.
        try:
            f = self.aperte.get(int(nome))
        except ValueError:
            f = None
        if not f:
            registra("Rifiutato: finestra sconosciuta " + repr(nome[:30]))
            self.js("avviso", "Quella finestra non c'è più.")
            return
        self.finestre.attiva(f["id"])
        # Nel Registro niente titoli: potrebbero dire troppo (banca, posta…).
        registra("Richiamata una finestra di " + voce_di(f))

    def richiama_scheda(self, numero):
        try:
            t = self.tab.get(int(numero))
        except ValueError:
            t = None
        if not t or not self.schede.attiva(t["id"]):
            registra("Rifiutato: scheda sconosciuta")
            self.js("avviso", "Quella scheda non c'è più.")
            return
        registra("Richiamata una scheda di Chrome")
        # Chrome attiva la scheda; poi il Guscio porta davanti la finestra
        # che ora ha quel titolo (GNOME non lascia farlo a Chrome da solo).
        GLib.timeout_add(300, self.davanti_scheda, t)

    def davanti_scheda(self, t):
        chrome = [f for f in self.finestre.elenco() if e_browser(f)]
        uguale = [f for f in chrome if CODA_TITOLO.sub("", f["titolo"]) == t.get("titolo")]
        for f in (uguale or chrome)[:1]:
            self.finestre.attiva(f["id"])
        return False

    def microfono(self):
        # Primo clic: registra. Secondo clic: ferma e trascrive con Vosk (sul portatile, senza internet).
        if getattr(self, "registrazione", None):
            proc, self.registrazione = self.registrazione, None
            proc.terminate()
            self.js("microfono", {"stato": "trascrive"})
            percorso = proc.args[-1]

            def lavora():
                try:
                    out = subprocess.run([VOCE_PY, os.path.join(QUI, "trascrivi.py"), percorso],
                                         capture_output=True, text=True, timeout=120)
                    testo = out.stdout.strip()
                except (OSError, subprocess.SubprocessError):
                    testo = ""
                GLib.idle_add(self.js, "microfono", {"stato": "fatto", "testo": testo})
            proc.wait(timeout=5)
            threading.Thread(target=lavora, daemon=True).start()
            return
        if not os.path.exists(VOCE_PY):
            self.js("avviso", "Il riconoscimento della voce non è installato.")
            return
        percorso = os.path.join(GLib.get_user_runtime_dir(), "k1-dettato.wav")
        try:
            self.registrazione = subprocess.Popen(
                ["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", percorso],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.js("avviso", "Non riesco ad accendere il microfono.")
            return
        registra("Microfono: dettato iniziato")
        self.js("microfono", {"stato": "ascolta"})

    def continua_nel_terminale(self):
        # Stessa chat del Guscio, ripresa nel terminale (foot) con claude --resume (2026-11-10).
        if self.dialogo.occupato:
            self.js("avviso", "Aspetta la fine della risposta, poi riprova.")
            return
        voce = dialogo.leggi_voce()
        v = dialogo.VOCI[voce]
        sid = dialogo.leggi_sessione(voce)
        if not dialogo.trascrizione(voce, sid):
            self.js("avviso", "Non c'è ancora una chat da continuare: scrivi prima un messaggio.")
            return
        self.dialogo.chiudi()  # la stessa sessione non va scritta da due processi insieme
        os.environ["CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN"] = "1"
        motore = [dialogo.programma_codex(voce), "resume", sid] if dialogo.e_codex(voce) else [dialogo.CLAUDE, "--resume", sid]
        self.lancia(["foot", "--working-directory", v["cwd"], *motore],
                    f"la chat di {v['nome']} nel terminale")

    def torna_a_claude(self, testo=""):
        # Se il terminale di Claude è aperto lo riporta davanti, se no lo apre.
        for f in self.aperte.values():
            if voce_di(f) == "claude":
                self.finestre.attiva(f["id"])
                return
        self.lancia(CLAUDE, "Claude")

    def apri_app(self, nome):
        a = agenti.di(nome)
        if a and not a["finestra"] and nome == agenti.predefinito() and a["motore"] == "claude":
            self.torna_a_claude()  # il primo pulsante: il terminale di Claude Code
        elif nome in APP_CARTELLA:
            self.apri_cartella(APP_CARTELLA[nome])
        elif nome in APP:
            self.lancia(APP[nome], nome.capitalize())
        elif (agenti.di(nome) or {}).get("finestra"):
            self.lancia(agenti.di(nome)["finestra"], agenti.nome(nome))
        else:
            registra("Rifiutato: app sconosciuta " + repr(nome[:50]))

    def apri_cartella(self, nome):
        # Le cartelle si esplorano dentro il Guscio (passo C), anche offline.
        self.esplora_cartella(json.dumps({"radice": nome, "percorso": []}))

    def _chiesta(self, nome):
        try:
            d = json.loads(nome)
            return d.get("radice"), d.get("percorso")
        except (ValueError, AttributeError):
            return None, None

    def esplora_cartella(self, nome):
        radice, percorso = self._chiesta(nome)
        dati = self.esplora.elenca(radice, percorso)
        if "errore" in dati:
            registra("Rifiutato: esplorazione fuori dalle cartelle permesse"
                     if self.esplora.risolvi(radice, percorso) is None else "Cartella non leggibile")
            self.js("avviso", dati["errore"])
        else:
            self.js("esplora", dati)

    def apri_file(self, nome):
        radice, percorso = self._chiesta(nome)
        comando, descrizione = self.esplora.comando_per(radice, percorso)
        if comando is None:
            self.js("avviso", descrizione)
            return
        tipo = esplora.tipo_di(descrizione)[0]
        self.lancia(comando, descrizione, f"un file ({tipo}) da {radice}")

    def energia(self, nome):
        if nome not in ENERGIA:
            registra("Rifiutato: energia sconosciuta " + repr(nome[:50]))
            return
        comando, descrizione = ENERGIA[nome]
        registra(descrizione + " chiesto dal Guscio")
        self.dialogo.ferma()
        try:
            subprocess.Popen(comando, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            registra(f"Errore {descrizione.lower()}: {e}")
            self.js("avviso", f"{descrizione} non riuscito.")

    def leggi_registro(self):
        try:
            with open(REGISTRO, encoding="utf-8") as f:
                return f.readlines()[-60:]
        except OSError:
            return []


def main():
    app = Gtk.Application(application_id="it.k1.guscio")
    # Un solo Guscio: un secondo avvio (doppio clic sull'icona) riporta
    # davanti quello già aperto invece di crearne un altro.
    app.connect("activate", lambda a: (a.get_active_window() or Guscio(a)).present())
    app.run(None)


if __name__ == "__main__":
    main()
