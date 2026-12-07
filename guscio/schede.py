"""K1 — Guscio: le schede di Chrome, dal ponte dell'estensione K1 Schede.

Il Guscio apre un socket locale ($XDG_RUNTIME_DIR/k1-schede.sock, solo per
l'utente). Il ponte (schede/ponte.py, avviato da Chrome) ci scrive righe
JSON con l'elenco delle schede; il Guscio risponde solo {"attiva": numero}.
Se il ponte non c'è, `elenco` resta None e il navigatore usa le finestre.
"""
import json
import os

from gi.repository import Gio, GLib

SOCKET = os.path.join(GLib.get_user_runtime_dir(), "k1-schede.sock")


class Schede:
    def __init__(self, al_cambio):
        self.al_cambio = al_cambio
        self.elenco = None        # [{id, finestra, titolo, url, attiva, ridotta}] o None
        self.conn = None
        try:
            os.unlink(SOCKET)     # resto di un Guscio chiuso male
        except FileNotFoundError:
            pass
        self.servizio = Gio.SocketService()
        self.servizio.add_address(Gio.UnixSocketAddress.new(SOCKET), Gio.SocketType.STREAM,
                                  Gio.SocketProtocol.DEFAULT, None)
        os.chmod(SOCKET, 0o600)
        self.servizio.connect("incoming", self._entra)
        self.servizio.start()

    def _entra(self, servizio, conn, sorgente):
        if self.conn:             # un ponte alla volta: l'ultimo arrivato vince
            self.conn.close(None)
        self.conn = conn
        self._leggi(conn, Gio.DataInputStream.new(conn.get_input_stream()))
        return True

    def _leggi(self, conn, flusso):
        flusso.read_line_async(GLib.PRIORITY_DEFAULT, None, self._riga, conn)

    def _riga(self, flusso, esito, conn):
        try:
            riga, _ = flusso.read_line_finish_utf8(esito)
        except GLib.Error:
            riga = None
        if riga is None:          # il ponte se n'è andato
            if conn is self.conn:
                self.conn, self.elenco = None, None
                self.al_cambio()
            return
        try:
            msg = json.loads(riga)
        except ValueError:
            msg = {}
        if "schede" in msg:
            schede = msg["schede"]
            self.elenco = [s for s in schede if isinstance(s.get("id"), int)] \
                if isinstance(schede, list) else None
            self.al_cambio()
        self._leggi(conn, flusso)

    def attiva(self, scheda):
        if not self.conn:
            return False
        try:
            self.conn.get_output_stream().write_all(
                (json.dumps({"attiva": scheda}) + "\n").encode(), None)
            return True
        except GLib.Error:
            return False

    def chiudi(self):
        self.servizio.stop()
        try:
            os.unlink(SOCKET)
        except FileNotFoundError:
            pass
