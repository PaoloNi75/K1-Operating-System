"""K1 — Guscio: esplorare le cartelle dentro il Guscio, anche senza rete.

La pagina chiede solo "cartella X, percorso [a, b]": qui si controlla che
il risultato resti dentro una delle cartelle del desktop (mai fuori, mai
file nascosti, mai collegamenti che escono). Si legge il disco e basta:
niente rete. I file si aprono con il programma predefinito, in X11, così
il navigatore li vede.
"""
import datetime
import mimetypes
import os
import pathlib
import shlex

from gi.repository import Gio

MAX_VOCI = 500                  # oltre, la cartella si mostra a metà (e lo si dice)
MAX_MINIATURA = 15 * 1024 ** 2  # foto più grandi: icona, non miniatura (CPU debole)

TIPI = [  # (tipo, inizio del tipo MIME o estensioni)
    ("immagine", ("image/",)),
    ("video", ("video/",)),
    ("musica", ("audio/",)),
    ("pdf", ("application/pdf",)),
    ("foglio", ("application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheet",
                "application/vnd.oasis.opendocument.spreadsheet", "text/csv")),
    ("documento", ("application/msword", "application/vnd.openxmlformats-officedocument.wordprocessing",
                   "application/vnd.oasis.opendocument.text", "application/rtf")),
    ("testo", ("text/",)),
]


def tipo_di(nome):
    mime = mimetypes.guess_type(nome)[0] or ""
    if nome.lower().endswith(".md"):
        mime = "text/markdown"
    return next((t for t, inizi in TIPI if mime.startswith(inizi)), "altro"), mime


class Esplora:
    def __init__(self, home, cartelle):
        self.home = home
        self.cartelle = cartelle  # nome mostrato → sottocartella della home

    def risolvi(self, radice, percorso):
        """Percorso vero dentro la radice, oppure None se non è permesso."""
        if radice not in self.cartelle or not isinstance(percorso, list):
            return None
        if any(not isinstance(p, str) or not p or p.startswith(".") or "/" in p
               for p in percorso):
            return None
        base = os.path.realpath(os.path.join(self.home, self.cartelle[radice]))
        vero = os.path.realpath(os.path.join(base, *percorso))
        if vero != base and not vero.startswith(base + os.sep):
            return None
        return vero

    def elenca(self, radice, percorso):
        """Contenuto di una cartella per la pagina, o un messaggio d'errore."""
        cartella = self.risolvi(radice, percorso)
        if cartella is None:
            return {"errore": "Qui non si può entrare."}
        if not percorso and not os.path.exists(cartella):
            # K1 appena installato: le cartelle grandi (Documenti, Progetti…) nascono quando si aprono
            try:
                os.makedirs(cartella)
            except OSError:
                pass
        if not os.path.isdir(cartella):
            return {"errore": f"La cartella {radice} non esiste."}
        base = self.risolvi(radice, [])
        voci = []
        try:
            nomi = os.listdir(cartella)
        except OSError:
            return {"errore": "Non riesco a leggere questa cartella."}
        for nome in nomi:
            if nome.startswith("."):
                continue
            pieno = os.path.join(cartella, nome)
            vero = os.path.realpath(pieno)
            if vero != base and not vero.startswith(base + os.sep):
                continue  # collegamento che porta fuori: non si mostra
            try:
                info = os.stat(vero)
            except OSError:
                continue
            voce = {"nome": nome,
                    "data": datetime.datetime.fromtimestamp(info.st_mtime).strftime("%d/%m/%Y %H:%M")}
            if os.path.isdir(vero):
                voce["tipo"] = "cartella"
            else:
                voce["tipo"] = tipo_di(nome)[0]
                voce["dimensione"] = info.st_size
                if voce["tipo"] == "immagine" and info.st_size <= MAX_MINIATURA:
                    voce["miniatura"] = pathlib.Path(vero).as_uri()
            voci.append(voce)
        voci.sort(key=lambda v: (v["tipo"] != "cartella", v["nome"].casefold()))
        return {"radice": radice, "percorso": percorso, "voci": voci[:MAX_VOCI],
                "tagliate": max(0, len(voci) - MAX_VOCI)}

    def comando_per(self, radice, percorso):
        """(comando, descrizione) per aprire un file, oppure (None, motivo)."""
        vero = self.risolvi(radice, percorso)
        if vero is None or not os.path.isfile(vero):
            return None, "Quel file non c'è più."
        tipo, mime = tipo_di(vero)
        app = Gio.AppInfo.get_default_for_type(mime or "application/octet-stream", False)
        if app is None:
            spiegazione = {"video": "i video", "musica": "la musica",
                           "documento": "i documenti Word", "foglio": "i fogli di calcolo"}
            cosa = spiegazione.get(tipo, "questo tipo di file")
            return None, f"Sul computer manca ancora un programma per {cosa}."
        # Si lancia la riga di comando dell'app (non xdg-open): così parte
        # con l'ambiente X11 del Guscio e il navigatore la vede.
        parti = []
        for p in shlex.split(app.get_commandline() or app.get_executable()):
            if p in ("%f", "%F", "%u", "%U"):
                parti.append(vero)
            elif not (len(p) == 2 and p.startswith("%")):
                parti.append(p)
        if vero not in parti:
            parti.append(vero)
        return parti, os.path.basename(vero)
