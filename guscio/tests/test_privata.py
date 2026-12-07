"""Prove di privata.py (chat privata con un agente nella Squadra) e del profilo in squadra.py.

Lancio: python3 -m unittest discover -s ~/K1/60-Codice/guscio/tests -v
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agenti_prova  # noqa: E402,F401  (agenti finti, mai quelli veri)

import privata  # noqa: E402
import squadra  # noqa: E402


class TestProfilo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = os.path.join(self.tmp.name, "agenti")

    def tearDown(self):
        self.tmp.cleanup()

    def test_salvato_e_riletto_pulito(self):
        squadra.salva_profilo("scout", {"carattere": "curioso\\ne preciso", "tono": "diretto",
                                        "compiti": ["cercare fonti", "", "x" * 200], "skill": ["deep-research"],
                                        "mcp": ["gmail"], "subagent": True, "altro": "ignorato"}, cartella=self.c)
        p = squadra.leggi_profilo("scout", cartella=self.c)
        self.assertEqual(p["carattere"], "curioso\\ne preciso")
        self.assertEqual(p["tono"], "diretto")
        self.assertEqual(p["compiti"], ["cercare fonti", "x" * 80])
        self.assertEqual((p["skill"], p["mcp"], p["subagent"]), (["deep-research"], ["gmail"], True))
        self.assertNotIn("altro", p)

    def test_profilo_assente_vuoto(self):
        self.assertEqual(squadra.leggi_profilo("nessuno", cartella=self.c),
                         {"carattere": "", "tono": "", "compiti": [], "skill": [], "mcp": [], "subagent": False,
                          "motore": ""})

    def test_nome_non_valido(self):
        with self.assertRaises(ValueError):
            squadra.salva_profilo("../x", {}, cartella=self.c)

    def test_testo_persona(self):
        t = squadra.testo_persona("scout", "ricerca", {"carattere": "curioso", "tono": "diretto", "compiti": ["fonti"],
                                                      "skill": ["deep-research"], "mcp": ["gmail"], "subagent": True})
        for pezzo in ("Scout", "ricerca", "curioso", "diretto", "fonti", "deep-research", "gmail", "sub-agent", "Prova"):
            self.assertIn(pezzo, t)
        self.assertNotIn("sub-agent", squadra.testo_persona("scout", "ricerca", squadra.leggi_profilo("x", cartella=self.c)))

    def test_persona_dalle_impostazioni(self):
        t = squadra.testo_persona("guida", "guida", squadra.PROFILO_VUOTO)
        self.assertIn("Sei Guida", t)
        self.assertIn("Sei la guida di prova.", t)  # la persona viene dal file degli agenti
        self.assertNotIn("guida di prova", squadra.testo_persona("revisore", "controlla", squadra.PROFILO_VUOTO))
        self.assertEqual(squadra.nome_visibile("guida"), "Guida")
        self.assertEqual(squadra.nome_visibile("revisore"), "Revisore")
        self.assertEqual(squadra.nome_visibile("scout"), "Scout")  # senza impostazioni: la chiave


class TestChatPrivata(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stato = os.path.join(self.tmp.name, "chat")

    def tearDown(self):
        self.tmp.cleanup()

    def test_comando_col_lanciatore_da_stdin_e_ripresa(self):
        cmd, cwd = privata.comando("revisore", "abc-123", "persona", stato=self.stato)
        self.assertEqual(cmd[0], agenti_prova.LANCIATORE)
        self.assertEqual(cmd[1:], ["exec", "resume", "abc-123", "--json", "--skip-git-repo-check", "-"])
        self.assertEqual(cwd, os.path.join(agenti_prova.CARTELLA, "revisore"))
        cmd, _ = privata.comando("revisore", "", "persona", stato=self.stato)
        self.assertNotIn("resume", cmd)

    def test_comando_claude_in_cartella_sua(self):
        cmd, cwd = privata.comando("claude", "", "Sei Claude.", stato=self.stato)
        self.assertIn("-p", cmd)
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "json")
        self.assertIn("Sei Claude.", cmd[cmd.index("--append-system-prompt") + 1])
        self.assertNotEqual(cwd, os.path.expanduser("~"))  # mai nella home: il terminale fa --continue lì
        self.assertTrue(cwd.startswith(self.stato))
        cmd, _ = privata.comando("scout", "s1", "Sei Scout.", stato=self.stato)
        self.assertEqual(cmd[cmd.index("--resume") + 1], "s1")

    def test_comando_claude_leggero(self):
        # Avvio leggero (19/11): niente server MCP né skill, da 37.000 a 15.000 token all'avvio.
        cmd, _ = privata.comando("claude", "", "Sei Claude.", stato=self.stato)
        self.assertIn("--strict-mcp-config", cmd)
        self.assertIn("--disable-slash-commands", cmd)

    def test_leggi_risposta(self):
        self.assertEqual(privata.leggi_risposta("claude", json.dumps({"result": "ciao", "session_id": "s9"})), ("ciao", "s9"))
        righe = "\n".join([json.dumps({"type": "thread.started", "thread_id": "t1"}), "rumore",
                           json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "fatto"}})])
        self.assertEqual(privata.leggi_risposta("revisore", righe), ("fatto", "t1"))
        self.assertEqual(privata.leggi_risposta("claude", "non json"), ("", ""))

    def test_agente_nuovo_con_codex(self):
        # 29/11: il motore lo sceglie chi crea l'agente, non il suo nome
        cmd, cwd = privata.comando("scout", "", "Sei Scout.", stato=self.stato, motore="codex")
        self.assertEqual(os.path.basename(cmd[0]), "codex")
        self.assertEqual(cmd[1:], ["exec", "--json", "--skip-git-repo-check", "-"])
        self.assertTrue(cwd.startswith(self.stato))
        cmd, _ = privata.comando("scout", "t2", "Sei Scout.", stato=self.stato, motore="codex")
        self.assertEqual(cmd[1:4], ["exec", "resume", "t2"])
        righe = json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "ok"}})
        self.assertEqual(privata.leggi_risposta("scout", righe, motore="codex"), ("ok", ""))
        self.assertEqual(privata.entrata("scout", "", "Sei Scout.", "ciao", motore="codex"), "Sei Scout.\n\nciao")
        self.assertEqual(privata.entrata("scout", "", "Sei Scout.", "ciao"), "ciao")
        self.assertEqual(privata.entrata("revisore", "", "P", "ciao"), "P\n\nciao")

    def test_storia_separata_per_agente_e_limitata(self):
        for i in range(210):
            privata.aggiungi("scout", "utente", f"m{i}", stato=self.stato)
        privata.aggiungi("vega", "vega", "ciao", stato=self.stato)
        s = privata.leggi("scout", stato=self.stato)
        self.assertEqual(len(s["storia"]), 200)
        self.assertEqual(s["storia"][-1]["testo"], "m209")
        self.assertEqual([m["testo"] for m in privata.leggi("vega", stato=self.stato)["storia"]], ["ciao"])
        privata.salva_sid("scout", "s1", stato=self.stato)
        self.assertEqual(privata.leggi("scout", stato=self.stato)["sid"], "s1")

    def test_agente_non_valido(self):
        with self.assertRaises(ValueError):
            privata.leggi("../x", stato=self.stato)


if __name__ == "__main__":
    unittest.main()
