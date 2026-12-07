#!/usr/bin/env python3
"""K1 Schede — ponte fra l'estensione di Chrome e il Guscio.

Chrome lo avvia da solo (native messaging, "it.k1.schede") e gli parla su
stdin/stdout: messaggi JSON preceduti da 4 byte di lunghezza. Il ponte li
gira al Guscio come righe JSON su un socket locale ($XDG_RUNTIME_DIR, solo
per l'utente), e viceversa. Se il Guscio è spento tiene l'ultimo elenco e
riprova ogni 3 secondi. Niente rete, niente file su disco.
"""
import json
import os
import socket
import struct
import sys
import threading
import time

SOCKET = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"),
                      "k1-schede.sock")

ultimo = None             # ultimo messaggio "schede", da rimandare a ogni nuova connessione
guscio = None             # socket verso il Guscio, None se spento
chiave = threading.Lock()


def da_chrome():
    """Un messaggio dall'estensione, None quando Chrome chiude il ponte."""
    testa = sys.stdin.buffer.read(4)
    if len(testa) < 4:
        return None
    lunghezza = struct.unpack("<I", testa)[0]
    return json.loads(sys.stdin.buffer.read(lunghezza))


def a_chrome(msg):
    dati = json.dumps(msg).encode()
    sys.stdout.buffer.write(struct.pack("<I", len(dati)) + dati)
    sys.stdout.buffer.flush()


def al_guscio(msg):
    global guscio
    with chiave:
        if guscio is None:
            return
        try:
            guscio.sendall(json.dumps(msg).encode() + b"\n")
        except OSError:
            guscio.close()
            guscio = None


def ascolta_guscio():
    """Si collega al Guscio e gira a Chrome i suoi comandi; riprova se cade."""
    global guscio
    while True:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(SOCKET)
        except OSError:
            time.sleep(3)
            continue
        with chiave:
            guscio = s
        if ultimo is not None:
            al_guscio(ultimo)
        for riga in s.makefile("rb"):
            try:
                comando = json.loads(riga)
            except ValueError:
                continue
            # Il Guscio può solo chiedere di attivare una scheda per numero.
            if isinstance(comando.get("attiva"), int):
                a_chrome({"attiva": comando["attiva"]})
        with chiave:
            if guscio is s:
                guscio = None
        s.close()
        time.sleep(3)


def main():
    global ultimo
    threading.Thread(target=ascolta_guscio, daemon=True).start()
    while True:
        msg = da_chrome()
        if msg is None:
            break
        if "schede" in msg:
            ultimo = msg
        al_guscio(msg)
    al_guscio({"schede": None})  # Chrome chiuso: il Guscio torna alle finestre


if __name__ == "__main__":
    main()
