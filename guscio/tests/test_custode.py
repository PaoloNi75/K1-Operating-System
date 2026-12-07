"""Prove di custode.py: chiavi, autorizzazioni firmate da chi usa il PC, revoca, firma dei messaggi."""
import datetime
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import custode  # noqa: E402


class TestCustode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.k = os.path.join(self.tmp.name, "chiavi")
        self.a = os.path.join(self.tmp.name, "autorizzazioni")
        self.kw = {"chiavi": self.k, "cartella": self.a}

    def tearDown(self):
        self.tmp.cleanup()

    def test_chiavi_private(self):
        custode.chiave("utente", chiavi=self.k)
        self.assertEqual(stat.S_IMODE(os.stat(self.k).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.k, "utente")).st_mode), 0o600)

    def test_autorizza_e_verifica(self):
        custode.autorizza("lancio", "vega", ["chat", "terminale"], 30, **self.kw)
        v = custode.verifica("lancio", "vega", **self.kw)
        self.assertTrue(v["valida"], v)
        self.assertEqual(v["permessi"], ["chat", "terminale"])
        self.assertEqual(v["scadenza"], (datetime.date.today() + datetime.timedelta(days=30)).isoformat())
        self.assertTrue(custode.permesso("lancio", "vega", "chat", **self.kw))
        self.assertFalse(custode.permesso("lancio", "vega", "strumenti", **self.kw))

    def test_senza_autorizzazione(self):
        v = custode.verifica("lancio", "vega", **self.kw)
        self.assertFalse(v["valida"])
        self.assertIn("non autorizzato", v["motivo"])

    def test_file_manomesso(self):
        custode.autorizza("lancio", "vega", ["chat"], 30, **self.kw)
        f = os.path.join(self.a, "lancio", "vega.txt")
        with open(f, encoding="utf-8") as h:
            t = h.read()
        with open(f, "w", encoding="utf-8") as h:
            h.write(t.replace("permessi: chat", "permessi: chat,terminale,strumenti"))
        v = custode.verifica("lancio", "vega", **self.kw)
        self.assertFalse(v["valida"])
        self.assertIn("firma", v["motivo"])

    def test_scaduta(self):
        custode.autorizza("lancio", "vega", ["chat"], 0, **self.kw)
        self.assertTrue(custode.verifica("lancio", "vega", oggi=datetime.date.today(), **self.kw)["valida"])
        domani = datetime.date.today() + datetime.timedelta(days=1)
        v = custode.verifica("lancio", "vega", oggi=domani, **self.kw)
        self.assertFalse(v["valida"])
        self.assertIn("scaduta", v["motivo"])

    def test_copiata_su_un_altro_agente_non_vale(self):
        custode.autorizza("lancio", "vega", ["chat"], 30, **self.kw)
        d = os.path.join(self.a, "lancio")
        for est in (".txt", ".txt.sig"):
            with open(os.path.join(d, "vega" + est), "rb") as s, open(os.path.join(d, "scout" + est), "wb") as t:
                t.write(s.read())
        self.assertFalse(custode.verifica("lancio", "scout", **self.kw)["valida"])

    def test_revoca(self):
        custode.autorizza("lancio", "vega", ["chat"], 30, **self.kw)
        custode.revoca("lancio", "vega", **self.kw)
        self.assertFalse(custode.verifica("lancio", "vega", **self.kw)["valida"])

    def test_permessi_e_nomi_non_validi(self):
        for args in (("lancio", "vega", ["tutto"], 30), ("../x", "vega", ["chat"], 30), ("lancio", "../x", ["chat"], 30),
                     ("lancio", "vega", ["chat"], 4000)):
            with self.assertRaises(ValueError):
                custode.autorizza(*args, **self.kw)

    def test_firma_messaggi(self):
        f = custode.firma("vega", "ciao a tutti", chiavi=self.k)
        self.assertTrue(f)
        self.assertTrue(custode.verifica_firma("vega", "ciao a tutti", f, chiavi=self.k))
        self.assertFalse(custode.verifica_firma("vega", "ciao a tutti!", f, chiavi=self.k))
        self.assertFalse(custode.verifica_firma("scout", "ciao a tutti", f, chiavi=self.k))


if __name__ == "__main__":
    unittest.main()
