"""Prove dei tre difetti trovati nel collaudo su macchina virtuale (07/12/2026), corretti il 09/12.

Lancio: python3 -m unittest discover -s ~/K1/60-Codice/guscio/tests -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import esplora  # noqa: E402
import ripristino  # noqa: E402


class CartelleMancanti(unittest.TestCase):
    """Su un K1 appena installato Documenti, Progetti… non esistono: il Guscio le crea quando si aprono."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.e = esplora.Esplora(self.tmp.name, {"Documenti": "Documenti", "Progetti": "Progetti"})

    def tearDown(self):
        self.tmp.cleanup()

    def test_la_cartella_grande_mancante_viene_creata(self):
        d = self.e.elenca("Documenti", [])
        self.assertNotIn("errore", d)
        self.assertEqual(d["voci"], [])
        self.assertTrue(os.path.isdir(os.path.join(self.tmp.name, "Documenti")))

    def test_una_sottocartella_mancante_non_si_crea(self):
        d = self.e.elenca("Progetti", ["non-esiste"])
        self.assertIn("errore", d)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "Progetti", "non-esiste")))

    def test_una_radice_non_permessa_non_si_crea(self):
        self.assertIn("errore", self.e.elenca("Segreti", []))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "Segreti")))


class FotoDiSicurezza(unittest.TestCase):
    """Le foto di sicurezza (k1-foto.sh) esistono solo sul PC di sviluppo: altrove niente indicatore."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_senza_strumento_delle_foto_niente_indicatore(self):
        os.makedirs(os.path.join(self.home, ripristino.CARTELLA_FOTO, "2026-12-07_2257"))
        self.assertIsNone(ripristino.ultima_foto(self.home))

    def test_con_lo_strumento_e_nessuna_foto(self):
        self._strumento()
        self.assertEqual(ripristino.ultima_foto(self.home), "Foto nessuna")

    def test_con_lo_strumento_l_ultima_foto(self):
        self._strumento()
        for n in ("2026-12-01_1000", "2026-12-07_2257"):
            os.makedirs(os.path.join(self.home, ripristino.CARTELLA_FOTO, n))
        self.assertEqual(ripristino.ultima_foto(self.home), "Foto 07/12 22:57")

    def _strumento(self):
        p = os.path.join(self.home, "K1", "50-Strumenti", "k1-foto.sh")
        os.makedirs(os.path.dirname(p))
        open(p, "w").close()


if __name__ == "__main__":
    unittest.main()
