"""K1 — Guscio: vedere le finestre aperte e riportarle davanti.

Su Ubuntu, dentro GNOME (Wayland), il Guscio vede solo le finestre X11 (XWayland):
per questo le app aperte dal Guscio partono in X11 (vedi AMBIENTE_X11).
Parla con il gestore delle finestre come un "pager" (specifica EWMH),
con libX11 via ctypes: nessuna installazione. Su K1 (labwc) si usa invece
FinestreWlr, in fondo al file (protocollo wlr-foreign-toplevel).
"""
import ctypes
import ctypes.util
import os

# Da aggiungere all'ambiente delle app perché si aprano in X11.
AMBIENTE_X11 = {"GDK_BACKEND": "x11", "MOZ_ENABLE_WAYLAND": "0", "QT_QPA_PLATFORM": "xcb"}

_PROPRIETA_QUALSIASI = 0
_CLIENT_MESSAGE = 33
_MASCHERA_REDIRECT = (1 << 20) | (1 << 19)  # SubstructureRedirect | SubstructureNotify


class _Dati(ctypes.Union):
    _fields_ = [("l", ctypes.c_long * 5)]


class _ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong),
                ("message_type", ctypes.c_ulong), ("format", ctypes.c_int), ("data", _Dati)]


class _XEvent(ctypes.Union):
    _fields_ = [("c", _ClientMessage), ("pad", ctypes.c_long * 24)]


_ERRORE_X = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


class Finestre:
    """Elenco delle finestre normali e richiamo di una di esse."""

    def __init__(self):
        self.d = None
        nome = ctypes.util.find_library("X11")
        if not nome or not os.environ.get("DISPLAY"):
            return
        x = self.x = ctypes.cdll.LoadLibrary(nome)
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long,
            ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                                 ctypes.c_long, ctypes.POINTER(_XEvent)]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x.XSetErrorHandler.argtypes = [_ERRORE_X]
        # Una finestra può sparire mentre la leggiamo: senza questo, libX11
        # chiuderebbe tutto il Guscio. L'errore va solo ignorato.
        self._gestore = _ERRORE_X(lambda d, e: 0)
        x.XSetErrorHandler(self._gestore)
        self.d = x.XOpenDisplay(None)
        if self.d:
            self.radice = x.XDefaultRootWindow(self.d)

    def _atomo(self, nome):
        return self.x.XInternAtom(self.d, nome.encode(), 0)

    def _proprieta(self, finestra, nome, formato_atteso):
        """Valore grezzo di una proprietà: lista di numeri (32) o bytes (8)."""
        tipo, formato = ctypes.c_ulong(), ctypes.c_int()
        quanti, resto, dati = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        esito = self.x.XGetWindowProperty(
            self.d, finestra, self._atomo(nome), 0, 4096, 0, _PROPRIETA_QUALSIASI,
            ctypes.byref(tipo), ctypes.byref(formato), ctypes.byref(quanti),
            ctypes.byref(resto), ctypes.byref(dati))
        if esito != 0 or not dati.value:
            return None
        try:
            if formato.value != formato_atteso:
                return None
            if formato.value == 32:  # in Xlib i valori a 32 bit sono "long"
                return list(ctypes.cast(dati, ctypes.POINTER(ctypes.c_ulong))[:quanti.value])
            return ctypes.string_at(dati, quanti.value)
        finally:
            self.x.XFree(dati)

    def elenco(self):
        """[{id, classe, titolo, ridotta}] delle finestre normali, in ordine di apertura."""
        if not self.d:
            return []
        normale = self._atomo("_NET_WM_WINDOW_TYPE_NORMAL")
        nascosta = self._atomo("_NET_WM_STATE_HIDDEN")
        risultato = []
        for f in self._proprieta(self.radice, "_NET_CLIENT_LIST", 32) or []:
            tipi = self._proprieta(f, "_NET_WM_WINDOW_TYPE", 32)
            if tipi and normale not in tipi:
                continue
            classe = (self._proprieta(f, "WM_CLASS", 8) or b"").split(b"\0")
            titolo = (self._proprieta(f, "_NET_WM_NAME", 8)
                      or self._proprieta(f, "WM_NAME", 8) or b"")
            risultato.append({
                "id": f,
                "classe": classe[1 if len(classe) > 1 else 0].decode("utf-8", "replace").lower(),
                "titolo": titolo.decode("utf-8", "replace")[:160],
                "ridotta": nascosta in (self._proprieta(f, "_NET_WM_STATE", 32) or []),
            })
        self.x.XSync(self.d, 0)
        return risultato

    def attiva(self, finestra):
        """Riporta davanti la finestra (anche se ridotta a icona)."""
        if not self.d:
            return False
        e = _XEvent()
        e.c.type, e.c.send_event, e.c.display = _CLIENT_MESSAGE, 1, self.d
        e.c.window, e.c.format = finestra, 32
        e.c.message_type = self._atomo("_NET_ACTIVE_WINDOW")
        e.c.data.l[0] = 2  # richiesta da un "pager": GNOME la accetta
        self.x.XSendEvent(self.d, self.radice, 0, _MASCHERA_REDIRECT, ctypes.byref(e))
        self.x.XFlush(self.d)
        return True


# --- K1 (labwc): finestre via protocollo wlr-foreign-toplevel (wlrctl) -------
# Su K1 non c'è GNOME: labwc dice quali finestre ci sono (anche quelle Wayland)
# e le porta davanti su richiesta. wlrctl è un programmino di Debian (pochi KB).
import shutil  # noqa: E402
import subprocess  # noqa: E402
import zlib  # noqa: E402


def _wlr(*argomenti):
    try:
        r = subprocess.run(["wlrctl", "toplevel", *argomenti], capture_output=True,
                           text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else ""


class FinestreWlr:
    """Stessa interfaccia di Finestre, per labwc (e altri compositori wlroots)."""

    PROPRIO = "it.k1.guscio"

    def __init__(self):
        self.note = {}

    @staticmethod
    def _righe(testo):
        for riga in (testo or "").splitlines():
            app, sep, titolo = riga.partition(": ")
            if sep:
                yield app.strip(), titolo

    def elenco(self):
        tutte = _wlr("list")
        if tutte is None:
            return []
        ridotte = set(self._righe(_wlr("list", "state:minimized")))
        risultato, note, visti = [], {}, {}
        for app, titolo in self._righe(tutte):
            if app == self.PROPRIO:
                continue
            n = visti[(app, titolo)] = visti.get((app, titolo), 0) + 1
            fid = zlib.crc32(f"{app}\x1f{titolo}\x1f{n}".encode())
            note[fid] = (app, titolo)
            risultato.append({"id": fid, "classe": app.lower(), "titolo": titolo[:160],
                              "ridotta": (app, titolo) in ridotte})
        self.note = note
        return risultato

    def attiva(self, finestra):
        if finestra not in self.note:
            self.elenco()
        app, titolo = self.note.get(finestra, (None, None))
        if app is None:
            return False
        return _wlr("focus", f"app_id:{app}", f"title:{titolo}") is not None


if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wlrctl") and (
        os.path.exists("/etc/k1-versione")
        or "wlroots" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()):
    AMBIENTE_X11 = {}       # su K1 le app restano native Wayland
    Finestre = FinestreWlr  # noqa: F811
