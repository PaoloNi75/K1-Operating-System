"""Prove di motori.py: il «motore» di un agente della Squadra (29/11).

Lancio: python3 -m unittest discover -s ~/K1/60-Codice/guscio/tests -v
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agenti_prova  # noqa: E402,F401  (agenti finti, mai quelli veri)

import motori  # noqa: E402


def trova_finto(presenti):
    return lambda nome: "/finto/" + nome if nome in presenti else None


class TestElenco(unittest.TestCase):
    def test_conosciuti(self):
        self.assertEqual([m["id"] for m in motori.elenco(trova_finto(set()))], ["claude", "codex", "pi"])

    def test_presenza(self):
        e = {m["id"]: m for m in motori.elenco(trova_finto({"codex"}))}
        self.assertFalse(e["claude"]["presente"])
        self.assertTrue(e["codex"]["presente"])
        self.assertIn("GPT", e["codex"]["nome"])
        self.assertIn("Claude", e["claude"]["nome"])

    def test_pi_nella_gabbia(self):
        # Pi in una gabbia: il nome del lanciatore viene da «programmi_extra» delle impostazioni
        e = {m["id"]: m for m in motori.elenco(trova_finto({"pi-gabbia"}))}
        self.assertTrue(e["pi"]["presente"])
        self.assertEqual(e["pi"]["programma"], "pi-gabbia")
        self.assertEqual(motori.percorso("pi", trova_finto({"pi", "pi-gabbia"})), "/finto/pi")
        self.assertFalse({m["id"]: m for m in motori.elenco(trova_finto({"pi-altro"}))}["pi"]["presente"])

    def test_valido(self):
        self.assertTrue(motori.valido("claude"))
        self.assertTrue(motori.valido("codex"))
        self.assertFalse(motori.valido("gemini"))
        self.assertFalse(motori.valido(""))


class TestMotoreDi(unittest.TestCase):
    def test_scelto_nel_profilo(self):
        self.assertEqual(motori.motore_di("scout", {"motore": "codex"}), "codex")

    def test_predefinito_claude(self):
        self.assertEqual(motori.motore_di("scout", {}), "claude")
        self.assertEqual(motori.motore_di("scout", {"motore": "sconosciuto"}), "claude")

    def test_agente_col_lanciatore_resta_sul_suo_motore(self):
        self.assertEqual(motori.motore_di("revisore", {}), "codex")
        self.assertEqual(motori.motore_di("revisore", {"motore": "claude"}), "codex")


class TestComandi(unittest.TestCase):
    def test_claude_messaggio(self):
        cmd = motori.comando("claude", "", "PERSONA", "/bin/claude")
        self.assertEqual(cmd[:2], ["/bin/claude", "-p"])
        self.assertIn("--append-system-prompt", cmd)
        self.assertEqual(cmd[cmd.index("--append-system-prompt") + 1], "PERSONA")
        self.assertNotIn("--resume", cmd)
        cmd = motori.comando("claude", "abc", "PERSONA", "/bin/claude")
        self.assertEqual(cmd[cmd.index("--resume") + 1], "abc")

    def test_codex_messaggio(self):
        self.assertEqual(motori.comando("codex", "", "PERSONA", "/bin/codex"),
                         ["/bin/codex", "exec", "--json", "--skip-git-repo-check", "-"])
        self.assertEqual(motori.comando("codex", "sid1", "PERSONA", "/bin/codex"),
                         ["/bin/codex", "exec", "resume", "sid1", "--json", "--skip-git-repo-check", "-"])

    def test_entrata(self):
        # Codex non ha un'opzione per le istruzioni: la persona va davanti al primo messaggio.
        self.assertEqual(motori.entrata("codex", "", "PERSONA", "ciao"), "PERSONA\n\nciao")
        self.assertEqual(motori.entrata("codex", "sid", "PERSONA", "ciao"), "ciao")
        self.assertEqual(motori.entrata("claude", "", "PERSONA", "ciao"), "ciao")

    def test_terminale(self):
        self.assertEqual(motori.comando_terminale("claude", "", "P", "/bin/claude"),
                         ["/bin/claude", "--append-system-prompt", "P"])
        self.assertEqual(motori.comando_terminale("claude", "s", "P", "/bin/claude"),
                         ["/bin/claude", "--append-system-prompt", "P", "--resume", "s"])
        self.assertEqual(motori.comando_terminale("codex", "", "P", "/bin/codex"), ["/bin/codex", "P"])
        self.assertEqual(motori.comando_terminale("codex", "s", "P", "/bin/codex"), ["/bin/codex", "resume", "s"])


class TestPi(unittest.TestCase):
    # Comandi dalla documentazione di Pi 1.5.2 (docs/cli.md, docs/json.md, docs/message-types.md).
    def test_messaggio(self):
        cmd = motori.comando("pi", "", "PERSONA", "/bin/pi")
        self.assertEqual(cmd[:3], ["/bin/pi", "--mode", "json"])
        self.assertEqual(cmd[cmd.index("--append-system-prompt") + 1], "PERSONA")
        self.assertNotIn("--session", cmd)
        self.assertEqual(cmd[-2], "--")  # il testo vero arriva da stdin, anteposto a questo messaggio fisso
        cmd = motori.comando("pi", "uuid-1", "PERSONA", "/bin/pi")
        self.assertEqual(cmd[cmd.index("--session") + 1], "uuid-1")
        self.assertEqual(motori.entrata("pi", "", "PERSONA", "ciao"), "ciao")

    def test_risposta(self):
        righe = [json.dumps({"type": "session", "version": 3, "id": "uuid-7", "cwd": "/x"}),
                 json.dumps({"type": "message_end", "message": {"role": "user", "content": "domanda"}}),
                 json.dumps({"type": "message_end", "message": {"role": "assistant", "content": [
                     {"type": "thinking", "thinking": "..."}, {"type": "text", "text": "Ecco"}, {"type": "text", "text": " fatto"}]}}),
                 json.dumps({"type": "agent_settled", "aborted": False})]
        self.assertEqual(motori.leggi_risposta("pi", "\n".join(righe)), ("Ecco fatto", "uuid-7"))
        self.assertEqual(motori.leggi_risposta("pi", ""), ("", ""))

    def test_terminale(self):
        self.assertEqual(motori.comando_terminale("pi", "", "P", "/bin/pi"), ["/bin/pi", "--append-system-prompt", "P"])
        self.assertEqual(motori.comando_terminale("pi", "s", "P", "/bin/pi"),
                         ["/bin/pi", "--append-system-prompt", "P", "--session", "s"])


class TestRisposte(unittest.TestCase):
    def test_claude(self):
        u = json.dumps({"result": "ciao", "session_id": "s1"})
        self.assertEqual(motori.leggi_risposta("claude", u), ("ciao", "s1"))
        self.assertEqual(motori.leggi_risposta("claude", "non json"), ("", ""))

    def test_codex(self):
        righe = [json.dumps({"type": "thread.started", "thread_id": "t9"}), "rumore",
                 json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "fatto"}})]
        self.assertEqual(motori.leggi_risposta("codex", "\n".join(righe)), ("fatto", "t9"))
        self.assertEqual(motori.leggi_risposta("codex", ""), ("", ""))


class TestProfiloMotore(unittest.TestCase):
    def setUp(self):
        import tempfile
        import squadra
        self.squadra = squadra
        self.tmp = tempfile.TemporaryDirectory()
        self.c = os.path.join(self.tmp.name, "agenti")

    def tearDown(self):
        self.tmp.cleanup()

    def test_scelto_alla_creazione(self):
        self.squadra.imposta_motore("scout", "codex", cartella=self.c)
        self.assertEqual(self.squadra.leggi_profilo("scout", cartella=self.c)["motore"], "codex")

    def test_motore_sconosciuto(self):
        with self.assertRaises(ValueError):
            self.squadra.imposta_motore("scout", "gemini", cartella=self.c)

    def test_salvare_il_profilo_non_lo_perde(self):
        self.squadra.imposta_motore("scout", "codex", cartella=self.c)
        self.squadra.salva_profilo("scout", {"carattere": "curioso"}, cartella=self.c)
        p = self.squadra.leggi_profilo("scout", cartella=self.c)
        self.assertEqual((p["motore"], p["carattere"]), ("codex", "curioso"))

    def test_profilo_non_cambia_motore(self):
        # dalla scheda Profilo il motore non si cambia (la sessione ricomincerebbe da capo)
        self.squadra.imposta_motore("scout", "codex", cartella=self.c)
        self.squadra.salva_profilo("scout", {"motore": "claude"}, cartella=self.c)
        self.assertEqual(self.squadra.leggi_profilo("scout", cartella=self.c)["motore"], "codex")

    def test_agente_con_altro_motore(self):
        self.squadra.imposta_motore("scout", "codex", cartella=self.c)
        self.squadra.imposta_motore("scout", "codex", cartella=self.c)  # lo stesso: va bene
        with self.assertRaises(ValueError):
            self.squadra.imposta_motore("scout", "claude", cartella=self.c)


if __name__ == "__main__":
    unittest.main()
