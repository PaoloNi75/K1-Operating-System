"""Il terminale vero dell'agente nella finestra CLI della Squadra (18/11).

Un processo in un terminale virtuale (pty): l'uscita va alla pagina (xterm.js), i tasti tornano qui.
Uno solo alla volta (per risparmiare RAM). Niente comandi liberi: il Guscio passa solo quelli dell'agente.
"""
import fcntl
import os
import signal
import struct
import subprocess
import termios
import threading


class Terminale:
    def __init__(self, su_uscita, su_fine):
        self.su_uscita, self.su_fine = su_uscita, su_fine
        self.processo, self.master = None, None

    @property
    def vivo(self):
        return self.processo is not None and self.processo.poll() is None

    def avvia(self, comando, cwd, cols=100, rows=24):
        self.ferma()
        master, slave = os.openpty()
        self._misura(master, cols, rows)
        env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor")

        def figlio():  # nuovo gruppo e terminale di controllo: Ctrl+C e simili arrivano giusti
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.processo = subprocess.Popen(comando, cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave,
                                         preexec_fn=figlio, close_fds=True)
        os.close(slave)
        self.master = master
        threading.Thread(target=self._leggi, args=(self.processo, master), daemon=True).start()

    def _leggi(self, processo, master):
        while True:
            try:
                dati = os.read(master, 65536)
            except OSError:
                break
            if not dati:
                break
            self.su_uscita(dati)
        codice = processo.wait()
        try:
            os.close(master)
        except OSError:
            pass
        if self.processo is processo:
            self.processo, self.master = None, None
        self.su_fine(codice)

    def scrivi(self, dati):
        if self.master is not None:
            try:
                os.write(self.master, dati)
            except OSError:
                pass

    @staticmethod
    def _misura(fd, cols, rows):
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", max(2, min(rows, 500)), max(2, min(cols, 500)), 0, 0))

    def misura(self, cols, rows):
        if self.master is not None:
            try:
                self._misura(self.master, int(cols), int(rows))
            except (OSError, ValueError):
                pass

    def ferma(self):
        p = self.processo
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGHUP)
            except OSError:
                pass
