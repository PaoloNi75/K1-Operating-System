"""K1 — Guscio: gli sfondi del desktop.

Gli sfondi sono le tre sfumature disegnate nella pagina più le foto della
cartella ~/Immagini/Sfondi desktop (in "Foto"). Lì si salvano le immagini
dal browser (ogni immagine nuova in ~/Download ci arriva da sola: Vedetta);
la scelta resta salvata in ~/.local/state/k1/sfondo.json.

Memoria: una foto da 6000x4000 aperta come sfondo occupa ~100 MB di RAM.
Il Guscio non usa mai l'originale: ne fa una copia ridotta alla misura
dello schermo (e una miniatura per il pannello) in ~/.cache/k1/sfondi.
L'originale resta intatto.

Sicurezza: la pagina chiede solo "s0/s1/s2" o "f:<nome>"; il nome deve
essere uno dei file elencati qui (niente percorsi, file nascosti o
collegamenti). Nel Registro non si scrive il nome della foto.
"""
import hashlib
import json
import os
import pathlib
import time

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

HOME = os.path.expanduser("~")
CARTELLA = os.path.join(HOME, "Immagini", "Sfondi desktop")
CACHE = os.path.join(HOME, ".cache", "k1", "sfondi")
STATO = os.path.join(HOME, ".local", "state", "k1", "sfondo.json")
SFUMATURE = ("s0", "s1", "s2")
ESTENSIONI = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff")
MAX_FILE = 40 * 1024 ** 2   # oltre: non lo si usa (CPU e RAM deboli)
MAX_VOCI = 60
SCHERMO = (1920, 1080)      # la copia copre almeno questa misura, mai ingrandita
MINIATURA = (240, 135)
# Dove il browser salva da solo (Firefox su K1: ~/Download): le immagini nuove
# passano da sole in Sfondi desktop (Vedetta, 2026-11-09).
DOWNLOAD = [os.path.join(HOME, d) for d in ("Download", "Scaricati", "Downloads")]


def assicura_cartella():
    os.makedirs(CARTELLA, exist_ok=True)


def _immagini(cartella, giorni=None):
    """Nomi delle immagini utilizzabili in `cartella`, le più recenti prima."""
    try:
        voci = list(os.scandir(cartella))
    except OSError:
        return []
    limite = time.time() - giorni * 86400 if giorni else 0
    buone = []
    for v in voci:
        if v.name.startswith(".") or not v.name.lower().endswith(ESTENSIONI):
            continue
        try:
            if v.is_symlink() or not v.is_file(follow_symlinks=False):
                continue
            st = v.stat(follow_symlinks=False)
        except OSError:
            continue
        if 0 < st.st_size <= MAX_FILE and st.st_mtime >= limite:
            buone.append((st.st_mtime, v.name))
    return [n for _, n in sorted(buone, reverse=True)][:MAX_VOCI]


def _foto():
    return _immagini(CARTELLA)


def _copia(origine, misura, tipo):
    """Copia ridotta (che copre `misura`, senza ingrandire) in cache; ne restituisce il percorso."""
    st = os.stat(origine)
    chiave = hashlib.sha1(f"{origine}|{st.st_mtime_ns}|{st.st_size}|{tipo}".encode()).hexdigest()[:20]
    for est in (".jpg", ".png"):
        pronta = os.path.join(CACHE, chiave + est)
        if os.path.exists(pronta):
            return pronta
    info = GdkPixbuf.Pixbuf.get_file_info(origine)
    if not info or not info[0]:
        raise ValueError("formato non riconosciuto")
    _, w, h = info
    fattore = min(1.0, max(misura[0] / w, misura[1] / h))
    pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(origine, max(1, round(w * fattore)),
                                                  max(1, round(h * fattore)), False)
    pix = pix.apply_embedded_orientation() or pix  # foto del telefono girate
    os.makedirs(CACHE, exist_ok=True)
    if pix.get_has_alpha():
        pronta = os.path.join(CACHE, chiave + ".png")
        pix.savev(pronta, "png", [], [])
    else:
        pronta = os.path.join(CACHE, chiave + ".jpg")
        pix.savev(pronta, "jpeg", ["quality"], ["88"])
    return pronta


def elenco():
    """Per il pannello: le foto con la loro miniatura."""
    assicura_cartella()
    foto, saltate = [], 0
    for nome in _foto():
        try:
            foto.append({"id": "f:" + nome, "mini": pathlib.Path(_copia(os.path.join(CARTELLA, nome), MINIATURA, "mini")).as_uri()})
        except (OSError, ValueError, GLib.Error):
            saltate += 1
    return {"foto": foto, "saltate": saltate, "scelta": _scelta()}


def _scelta():
    try:
        with open(STATO, encoding="utf-8") as f:
            return str(json.load(f).get("scelta", "s0"))
    except (OSError, ValueError, AttributeError):
        return "s0"


def _per_pagina(scelta):
    if scelta in SFUMATURE:
        return {"id": scelta, "tipo": "sfumatura", "numero": int(scelta[1])}
    nome = scelta[2:]
    if scelta.startswith("f:") and nome in _foto():
        try:
            uri = pathlib.Path(_copia(os.path.join(CARTELLA, nome), SCHERMO, "schermo")).as_uri()
            return {"id": scelta, "tipo": "foto", "uri": uri}
        except (OSError, ValueError, GLib.Error):
            pass
    return None


def leggi():
    """Lo sfondo salvato; se la foto non c'è più, la prima sfumatura."""
    return _per_pagina(_scelta()) or _per_pagina("s0")


def scegli(valore):
    """Valida e salva la scelta della pagina. None se non è permessa."""
    valore = str(valore)[:300]
    risultato = _per_pagina(valore)
    if risultato is None:
        return None
    os.makedirs(os.path.dirname(STATO), exist_ok=True)
    with open(STATO, "w", encoding="utf-8") as f:
        json.dump({"scelta": valore}, f)
    return risultato



def _impronta(percorso):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            h.update(pezzo)
    return h.hexdigest()


def accogli(origine):
    """Sposta un'immagine in Sfondi desktop, senza mai sovrascrivere.
    Se una foto identica c'è già, non la duplica: la lascia dov'è e restituisce None."""
    assicura_cartella()
    misura, impronta = os.path.getsize(origine), None
    for nome in _foto():
        gia = os.path.join(CARTELLA, nome)
        if os.path.getsize(gia) == misura:
            impronta = impronta or _impronta(origine)
            if _impronta(gia) == impronta:
                return None
    nome = os.path.basename(origine)
    base, est = os.path.splitext(nome)
    arrivo, n = nome, 2
    while os.path.lexists(os.path.join(CARTELLA, arrivo)):
        arrivo, n = f"{base} ({n}){est}", n + 1
    os.rename(origine, os.path.join(CARTELLA, arrivo))
    return arrivo


class Vedetta:
    """Guarda le cartelle dei download: ogni immagine NUOVA (arrivata dopo l'accensione
    del Guscio, download finito) passa in Sfondi desktop. Gli altri file non si toccano.
    `avvisa(nome)` riceve il nome con cui la foto è arrivata."""

    def __init__(self, avvisa):
        self.avvisa, self.dall, self.in_attesa, self.visti, self.monitor = avvisa, time.time(), False, set(), []
        for cartella in DOWNLOAD:
            if os.path.isdir(cartella):
                m = Gio.File.new_for_path(cartella).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
                m.connect("changed", self._evento)
                self.monitor.append(m)

    def _evento(self, *_):
        if not self.in_attesa:  # più eventi ravvicinati: un solo controllo, 2 s dopo
            self.in_attesa = True
            GLib.timeout_add_seconds(2, self._controlla)

    def _controlla(self):
        self.in_attesa = False
        for cartella in DOWNLOAD:
            for nome in _immagini(cartella):
                percorso = os.path.join(cartella, nome)
                try:
                    st = os.stat(percorso, follow_symlinks=False)
                except OSError:
                    continue
                chiave = (percorso, st.st_size, st.st_mtime_ns)
                if (chiave in self.visti or max(st.st_mtime, st.st_ctime) < self.dall
                        or os.path.exists(percorso + ".part")):  # Firefox sta ancora scaricando
                    continue
                self.visti.add(chiave)
                try:
                    arrivo = accogli(percorso)
                except OSError:
                    continue
                if arrivo:
                    self.avvisa(arrivo)
        return False
