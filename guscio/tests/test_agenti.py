"""Prove di agenti.py: gli agenti vengono dalle impostazioni dell'utente, mai dal codice (fase 1 del lancio).

Lancio: python3 -m unittest discover -s ~/K1/60-Codice/guscio/tests -v
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agenti_prova  # noqa: E402  (agenti finti, mai quelli veri)

import agenti  # noqa: E402
import dialogo  # noqa: E402


class ConFile(unittest.TestCase):
    """Ogni prova scrive il suo file degli agenti; alla fine si torna a quello di prova."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "agenti.json")

    def tearDown(self):
        agenti_prova.scrivi()
        self.tmp.cleanup()

    def usa(self, dati):
        if dati is None:
            os.environ["K1_AGENTI"] = self.file  # file che non esiste
        elif isinstance(dati, str):
            with open(self.file, "w", encoding="utf-8") as f:
                f.write(dati)
            os.environ["K1_AGENTI"] = self.file
        else:
            agenti_prova.scrivi(dati, self.file)


class TestSenzaAgenti(ConFile):
    def test_nessun_file_nessun_agente(self):
        self.usa(None)
        self.assertEqual(agenti.tutti(), {})
        self.assertIsNone(agenti.predefinito())
        self.assertEqual(agenti.utente(), "")
        self.assertIsNone(agenti.chiamata("Aurora"))
        self.assertIsNone(agenti.chiamata("claude"))
        self.assertEqual(list(dialogo.VOCI), [])

    def test_file_rotto_nessun_agente(self):
        for testo in ("non json", "[]", '{"agenti": []}', '{"agenti": {"x": "y"}}'):
            self.usa(testo)
            self.assertEqual(agenti.tutti(), {}, testo)

    def test_la_chat_non_si_rompe(self):
        self.usa(None)
        self.assertIsNone(dialogo.leggi_voce())
        self.assertIsNone(dialogo.leggi_sessione())
        self.assertEqual(dialogo.leggi_contesto()["voce"], None)
        dialogo.salva_sessione("s1")  # non scrive niente e non va in errore
        dialogo.salva_contesto(token=5)
        dialogo.nuova_sessione()
        self.assertEqual(dialogo.storia(None), [])
        self.assertEqual(dialogo.stato_agenti(), [])
        self.assertIsNone(dialogo.trascrizione(None, "s1"))
        d = dialogo.Dialogo.__new__(dialogo.Dialogo)  # senza thread: basta per chiedi/prepara
        d.processo, d.firma, d.turno, d.attesi = None, None, False, []
        self.assertEqual(d.chiedi("ciao"), dialogo.NESSUN_AGENTE)
        self.assertIsNone(d.prepara())


class TestImpostazioni(ConFile):
    def test_campi_e_valori_predefiniti(self):
        a = agenti.di("guida")
        self.assertEqual((a["nome"], a["motore"], a["cwd"]), ("Guida", "claude", os.path.expanduser("~")))
        self.assertIn("Prova", a["istruzioni"])  # le istruzioni di serie nominano l'utente
        self.assertTrue(a["stato"].endswith("dialogo-guida.json"))
        self.assertTrue(a["sessioni"].endswith(agenti.cartella_sessioni_claude(os.path.expanduser("~"))[-40:]))
        r = agenti.di("revisore")
        self.assertEqual((r["motore"], r["lanciatore"]), ("codex", agenti_prova.LANCIATORE))
        self.assertTrue(r["sessioni"].endswith(os.path.join(".codex", "sessions")))
        self.assertEqual(agenti.predefinito(), "guida")
        self.assertEqual(agenti.utente(), "Prova")

    def test_cartella_delle_sessioni_come_claude_code(self):
        self.assertTrue(agenti.cartella_sessioni_claude("/home/anna/K1/Lavoro").endswith("-home-anna-K1-Lavoro"))

    def test_scarta_agenti_non_validi(self):
        self.usa({"agenti": {"Con Spazi": {"nome": "X"}, "senza-nome": {}, "strano": {"nome": "S", "motore": "boh"},
                             "../fuga": {"nome": "F"}, "buono": {"nome": "Buono"}}, "predefinito": "inesistente"})
        self.assertEqual(list(agenti.tutti()), ["buono"])
        self.assertEqual(agenti.predefinito(), "buono")

    def test_si_rilegge_quando_il_file_cambia(self):
        self.usa({"agenti": {"uno": {"nome": "Uno"}}})
        self.assertEqual(list(agenti.tutti()), ["uno"])
        self.usa({"agenti": {"uno": {"nome": "Uno"}, "due": {"nome": "Due e mezzo"}}})
        self.assertEqual(list(agenti.tutti()), ["uno", "due"])


class TestAspetto(ConFile):
    def test_icona_solo_forme(self):
        self.assertEqual(agenti.icona_sicura('<path d="M1 2L3 4" onclick="x()" class="c"/>'), '<path d="M1 2L3 4" />')
        self.assertEqual(agenti.icona_sicura('<g stroke="none"><circle cx="1" cy="1" r="2"/></g>'),
                         '<g stroke="none"><circle cx="1" cy="1" r="2" /></g>')
        for cattiva in ('<script>alert(1)</script>', '<image href="http://x"/>', '<path d="M1">testo</path>',
                        '<circle r="1" fill="url(#x)"/><foreignObject/>', '<path d="M1"', "x" * 30000):
            self.assertEqual(agenti.icona_sicura(cattiva), "", cattiva[:30])
        self.assertNotIn("fill", agenti.icona_sicura('<circle r="1" fill="url(#x)"/>'))

    def test_colori_solo_esadecimali(self):
        self.usa({"agenti": {"a": {"nome": "A", "colore": "#12abEF", "colore_barra": "red; background:x"}}})
        self.assertEqual((agenti.di("a")["colore"], agenti.di("a")["colore_barra"]), ("#12abEF", ""))

    def test_per_pagina_senza_percorsi(self):
        d = agenti.per_pagina()
        self.assertEqual((d["utente"], d["predefinito"]), ("Prova", "guida"))
        self.assertEqual([a["chiave"] for a in d["agenti"]], ["guida", "revisore"])
        testo = json.dumps(d)
        for segreto in (agenti_prova.CARTELLA, "lanciatore", "istruzioni", "persona", os.path.expanduser("~")):
            self.assertNotIn(segreto, testo)

    def test_aggiungi_dalla_squadra(self):
        self.usa(None)  # nessun file: lo crea, e il primo agente diventa il predefinito
        self.assertTrue(agenti.aggiungi("scout", "Scout", "codex"))
        self.assertEqual(agenti.predefinito(), "scout")
        self.assertEqual(agenti.di("scout")["motore"], "codex")
        self.assertTrue(agenti.di("scout")["cwd"].endswith(os.path.join("k1", "agenti", "scout")))
        self.assertEqual(oct(os.stat(self.file).st_mode & 0o777), "0o600")
        self.assertFalse(agenti.aggiungi("scout", "Altro", "claude"))  # esiste già: non si tocca
        self.assertTrue(agenti.aggiungi("bravo", "Bravo", "claude"))
        self.assertEqual(agenti.predefinito(), "scout")
        for chiave, motore in (("Con Spazi", "claude"), ("pi-agente", "pi"), ("../x", "claude")):
            self.assertFalse(agenti.aggiungi(chiave, "X", motore))

    def test_aggiungi_non_riscrive_un_file_rotto(self):
        self.usa("non json")
        self.assertFalse(agenti.aggiungi("scout", "Scout", "claude"))
        with open(self.file, encoding="utf-8") as f:
            self.assertEqual(f.read(), "non json")


class TestChiamata(ConFile):
    def test_nome_chiave_e_parole(self):
        for testo, chi in (("Guida", "guida"), ("guida!", "guida"), ("gui", "guida"), (" Revisore. ", "revisore"),
                           ("ciao", None), ("Guida, ciao", None), ("", None)):
            self.assertEqual(agenti.chiamata(testo), chi, testo)

    def test_risveglio_solo_col_nome_o_le_parole(self):
        self.usa({"agenti": {"capo": {"nome": "Aurora", "parole": ["auri"], "risveglio": True},
                             "aiuto": {"nome": "Aiuto"}}})
        self.assertTrue(agenti.e_risveglio("Aurora"))
        self.assertTrue(agenti.e_risveglio("auri"))
        self.assertFalse(agenti.e_risveglio("capo"))  # la chiave interna cambia solo chi risponde
        self.assertEqual(agenti.chiamata("capo"), "capo")
        self.assertFalse(agenti.e_risveglio("Aiuto"))  # senza «risveglio» il nome non arriva all'agente

    def test_da_capo_solo_se_chiesto(self):
        self.usa({"agenti": {"ospite": {"nome": "Ospite", "da_capo": True}, "casa": {"nome": "Casa"}}})
        self.assertTrue(agenti.di("ospite")["da_capo"])
        self.assertFalse(agenti.di("casa")["da_capo"])  # di serie l'agente riprende la sua chat


if __name__ == "__main__":
    unittest.main()
