"""Prove di terminale.py (il terminale vero dell'agente nella CLI della Squadra) e del suo comando."""
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agenti_prova  # noqa: E402,F401  (agenti finti, mai quelli veri)

import privata  # noqa: E402
import terminale  # noqa: E402


class TestTerminale(unittest.TestCase):
    def aspetta(self, cond, secondi=5):
        fine = time.monotonic() + secondi
        while time.monotonic() < fine and not cond():
            time.sleep(0.05)
        return cond()

    def test_esegue_e_riceve_uscita_e_fine(self):
        uscita, fine = [], []
        t = terminale.Terminale(lambda b: uscita.append(b), lambda c: fine.append(c))
        t.avvia(["bash", "-c", "echo ciao-terminale; exit 3"], tempfile.gettempdir())
        self.assertTrue(self.aspetta(lambda: fine))
        self.assertIn(b"ciao-terminale", b"".join(uscita))
        self.assertEqual(fine, [3])
        self.assertFalse(t.vivo)

    def test_scrive_e_ridimensiona_e_ferma(self):
        uscita, fine = [], []
        t = terminale.Terminale(lambda b: uscita.append(b), lambda c: fine.append(c))
        t.avvia(["bash", "--norc", "--noprofile", "-i"], tempfile.gettempdir())
        t.misura(100, 30)
        t.scrivi(b"stty size; echo fatto-$((2+3))\n")
        self.assertTrue(self.aspetta(lambda: b"fatto-5" in b"".join(uscita)))
        self.assertIn(b"30 100", b"".join(uscita))
        t.ferma()
        self.assertTrue(self.aspetta(lambda: fine))
        self.assertFalse(t.vivo)

    def test_comando_terminale_dell_agente(self):
        with tempfile.TemporaryDirectory() as stato:
            cmd, cwd = privata.comando_terminale("revisore", "t1", "persona", stato=stato)
            self.assertEqual(cmd, [agenti_prova.LANCIATORE, "resume", "t1"])
            cmd, cwd = privata.comando_terminale("scout", "", "Sei Scout.", stato=stato)
            self.assertNotIn("-p", cmd)
            self.assertIn("Sei Scout.", cmd[cmd.index("--append-system-prompt") + 1])
            self.assertTrue(cwd.startswith(stato))
            cmd, _ = privata.comando_terminale("scout", "s1", "Sei Scout.", stato=stato)
            self.assertEqual(cmd[cmd.index("--resume") + 1], "s1")
            cmd, cwd = privata.comando_terminale("scout", "", "Sei Scout.", stato=stato, motore="codex")
            self.assertEqual((os.path.basename(cmd[0]), cmd[1:]), ("codex", ["Sei Scout."]))
            self.assertTrue(cwd.startswith(stato))


if __name__ == "__main__":
    unittest.main()
