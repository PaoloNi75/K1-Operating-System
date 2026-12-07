"""Prove di squadra.py (la pagina «Squadra» del Guscio). Mai i percorsi veri: solo file temporanei.

Lancio: python3 -m unittest discover -s ~/K1/60-Codice/guscio/tests -v
"""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agenti_prova  # noqa: E402,F401  (agenti finti, mai quelli veri)

import squadra  # noqa: E402


class TestScambi(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.cartella.name, "stato", "scambi.jsonl")

    def tearDown(self):
        self.cartella.cleanup()

    def test_scambio_scritto_e_riletto(self):
        squadra.registra_scambio("claude", "vega", "Puoi controllare lo script?", "lancio", percorso=self.file)
        righe = squadra.leggi_scambi(percorso=self.file)
        self.assertEqual(len(righe), 1)
        r = righe[0]
        self.assertEqual((r["da"], r["a"], r["testo"], r["progetto"]),
                         ("claude", "vega", "Puoi controllare lo script?", "lancio"))
        self.assertIsInstance(r["t"], int)

    def test_piu_recenti_prima_e_limite(self):
        for i in range(5):
            squadra.registra_scambio("claude", "vega", f"messaggio {i}", percorso=self.file)
        righe = squadra.leggi_scambi(limite=2, percorso=self.file)
        self.assertEqual([r["testo"] for r in righe], ["messaggio 4", "messaggio 3"])

    def test_progetto_vuoto_vale_per_tutti(self):
        squadra.registra_scambio("utente", "claude", "generale", "", percorso=self.file)
        squadra.registra_scambio("claude", "vega", "di un altro progetto", "altro", percorso=self.file)
        squadra.registra_scambio("claude", "vega", "del lancio", "lancio", percorso=self.file)
        testi = [r["testo"] for r in squadra.leggi_scambi("lancio", percorso=self.file)]
        self.assertEqual(testi, ["del lancio", "generale"])

    def test_chiave_nascosta(self):
        chiave = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        squadra.registra_scambio("utente", "claude", f"usa questa {chiave} grazie", percorso=self.file)
        with open(self.file, encoding="utf-8") as f:
            grezzo = f.read()
        self.assertNotIn(chiave, grezzo)
        self.assertIn("[chiave nascosta]", grezzo)

    def test_testo_tagliato_a_120_e_su_una_riga(self):
        squadra.registra_scambio("utente", "claude", ("riga\n" * 60), percorso=self.file)
        testo = squadra.leggi_scambi(percorso=self.file)[0]["testo"]
        self.assertLessEqual(len(testo), 120)
        self.assertNotIn("\n", testo)
        with open(self.file, encoding="utf-8") as f:
            self.assertEqual(len(f.read().splitlines()), 1)

    def test_righe_rotte_saltate(self):
        squadra.registra_scambio("claude", "vega", "prima", percorso=self.file)
        with open(self.file, "a", encoding="utf-8") as f:
            f.write("questa non è json\n{\"da\": 3}\n")
        squadra.registra_scambio("vega", "claude", "dopo", percorso=self.file)
        self.assertEqual([r["testo"] for r in squadra.leggi_scambi(percorso=self.file)], ["dopo", "prima"])

    def test_file_enorme_legge_solo_la_coda(self):
        os.makedirs(os.path.dirname(self.file))
        riga = json.dumps({"t": 1, "da": "claude", "a": "vega", "progetto": "", "testo": "x" * 100})
        with open(self.file, "w", encoding="utf-8") as f:
            for _ in range(3 * 1024 * 1024 // len(riga)):
                f.write(riga + "\n")
        squadra.registra_scambio("vega", "claude", "ultimo", percorso=self.file)
        inizio = time.monotonic()
        righe = squadra.leggi_scambi(limite=5, percorso=self.file)
        self.assertLess(time.monotonic() - inizio, 1.0)
        self.assertEqual(len(righe), 5)
        self.assertEqual(righe[0]["testo"], "ultimo")

    def test_file_assente_da_lista_vuota(self):
        self.assertEqual(squadra.leggi_scambi(percorso=self.file), [])


class TestSegreti(unittest.TestCase):
    def test_nascondi_chiavi_note_e_lascia_il_resto(self):
        import segreti
        testo = "token ghp_" + "a" * 24 + " e disk-usage e password e token"
        self.assertEqual(segreti.nascondi(testo), "token [chiave nascosta] e disk-usage e password e token")


class TestProgetti(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = os.path.join(self.tmp.name, "squadre")
        os.makedirs(self.cartella)

    def tearDown(self):
        self.tmp.cleanup()

    def scrivi(self, nome, testo):
        with open(os.path.join(self.cartella, nome), "w", encoding="utf-8") as f:
            f.write(testo)

    def test_legge_un_progetto(self):
        self.scrivi("lancio.md", "nome: Lancio K1\nobiettivo: sicurezza prima\nstato: attivo\n\n"
                    "- claude | guida\n- vega | controlla\n- lira | archivista | vega\n")
        [p] = squadra.leggi_progetti(self.cartella)
        self.assertEqual((p["id"], p["nome"], p["obiettivo"], p["stato"]),
                         ("lancio", "Lancio K1", "sicurezza prima", "attivo"))
        self.assertEqual(p["squadra"], [
            {"agente": "claude", "ruolo": "guida", "riporta": "utente"},
            {"agente": "vega", "ruolo": "controlla", "riporta": "claude"},
            {"agente": "lira", "ruolo": "archivista", "riporta": "vega"},
        ])

    def test_ordinati_per_nome(self):
        self.scrivi("a.md", "nome: Zeta\n\n- claude | guida\n")
        self.scrivi("b.md", "nome: Alfa\n\n- claude | guida\n")
        self.assertEqual([p["nome"] for p in squadra.leggi_progetti(self.cartella)], ["Alfa", "Zeta"])

    def test_cartella_assente_lista_vuota(self):
        self.assertEqual(squadra.leggi_progetti(os.path.join(self.tmp.name, "non-c-e")), [])

    def test_file_senza_squadra_non_cade(self):
        self.scrivi("vuoto.md", "nome: Vuoto\n")
        [p] = squadra.leggi_progetti(self.cartella)
        self.assertEqual((p["nome"], p["obiettivo"], p["squadra"]), ("Vuoto", "", []))

    def test_riga_rotta_saltata(self):
        self.scrivi("x.md", "nome: X\n\n- \n- solo-nome\n- claude | guida\n-  | senza agente\n- vega | controlla\n")
        [p] = squadra.leggi_progetti(self.cartella)
        self.assertEqual([m["agente"] for m in p["squadra"]], ["claude", "vega"])
        self.assertEqual(p["squadra"][1]["riporta"], "claude")

    def test_leggimi_ignorato(self):
        self.scrivi("LEGGIMI.md", "nome: non sono un progetto\n\n- claude | guida\n")
        self.scrivi("note.txt", "nome: nemmeno io\n")
        self.scrivi("vero.md", "nome: Vero\n\n- claude | guida\n")
        self.assertEqual([p["id"] for p in squadra.leggi_progetti(self.cartella)], ["vero"])

    def test_nome_file_non_valido_ignorato(self):
        # l'id del progetto viaggia dalla pagina al Guscio, che accetta solo [a-z0-9-]
        self.scrivi("Lancio K1.md", "nome: Con spazi\n\n- claude | guida\n")
        self.scrivi("lancio-k1.md", "nome: Buono\n\n- claude | guida\n")
        self.assertEqual([p["id"] for p in squadra.leggi_progetti(self.cartella)], ["lancio-k1"])


class TestVista(unittest.TestCase):
    AGENTI = [{"voce": "claude", "nome": "Claude", "colore": "verde", "nota": "in linea", "attiva": True},
              {"voce": "vega", "nome": "Vega", "colore": "giallo", "nota": "limite d'uso all'85%", "attiva": False}]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = os.path.join(self.tmp.name, "squadre")
        self.scambi = os.path.join(self.tmp.name, "scambi.jsonl")
        os.makedirs(self.cartella)
        for nome, testo in (("alfa.md", "nome: Alfa\n\n- claude | guida\n- vega | controlla\n- lira | archivista\n"),
                            ("beta.md", "nome: Beta\n\n- claude | guida\n")):
            with open(os.path.join(self.cartella, nome), "w", encoding="utf-8") as f:
                f.write(testo)

    def tearDown(self):
        self.tmp.cleanup()

    def vista(self, id_progetto="", agenti=None, biglietti=()):
        return squadra.vista(id_progetto, self.AGENTI if agenti is None else agenti, list(biglietti),
                             cartella=self.cartella, scambi=self.scambi)

    def nodi(self, v):
        return {n["agente"]: n for n in v["attivo"]["nodi"]}

    def test_vista_colori_e_radice(self):
        v = self.vista("alfa")
        self.assertEqual(v["progetti"], [{"id": "alfa", "nome": "Alfa"}, {"id": "beta", "nome": "Beta"}])
        self.assertEqual(v["attivo"]["nodi"][0], {"agente": "utente", "ruolo": "decide", "riporta": "",
                                                    "colore": "verde", "nota": ""})
        n = self.nodi(v)
        self.assertEqual((n["claude"]["colore"], n["claude"]["nota"], n["claude"]["riporta"]), ("verde", "in linea", "utente"))
        self.assertEqual((n["vega"]["colore"], n["vega"]["riporta"]), ("giallo", "claude"))

    def test_vista_motori(self):
        with tempfile.TemporaryDirectory() as profili:
            squadra.imposta_motore("lira", "codex", cartella=profili)
            v = squadra.vista("alfa", self.AGENTI, [], cartella=self.cartella, scambi=self.scambi, profili=profili)
        self.assertEqual([m["id"] for m in v["motori"]], ["claude", "codex", "pi"])
        # il motore viene dal profilo (lira) o dalle impostazioni; un nome da solo non decide niente (vega)
        self.assertEqual(v["motore_di"], {"claude": "claude", "vega": "claude", "lira": "codex"})

    def test_agente_sconosciuto_e_grigio(self):
        n = self.nodi(self.vista("alfa"))
        self.assertEqual((n["lira"]["colore"], n["lira"]["nota"]), ("grigio", "non collegato"))

    def test_id_sconosciuto_prende_il_primo(self):
        self.assertEqual(self.vista("non-esiste")["attivo"]["id"], "alfa")
        self.assertEqual(self.vista("")["attivo"]["id"], "alfa")
        self.assertEqual(self.vista("beta")["attivo"]["id"], "beta")

    def test_senza_progetti_attivo_none(self):
        v = squadra.vista("", self.AGENTI, [], cartella=os.path.join(self.tmp.name, "vuota"), scambi=self.scambi)
        self.assertEqual((v["progetti"], v["attivo"], v["scambi"], v["biglietti"]), ([], None, [], []))

    def test_biglietti_passati_com_sono(self):
        b = [{"da": "claude", "a": "vega", "quando": "17/11", "su": "Prova", "stato": "aperto", "testo": "<b>x</b>"}]
        self.assertEqual(self.vista("alfa", biglietti=b)["biglietti"], b)

    def test_scambi_del_progetto_attivo(self):
        squadra.registra_scambio("claude", "vega", "per alfa", "alfa", percorso=self.scambi)
        squadra.registra_scambio("claude", "vega", "per beta", "beta", percorso=self.scambi)
        self.assertEqual([s["testo"] for s in self.vista("alfa")["scambi"]], ["per alfa"])


class TestChatERigaDiComando(unittest.TestCase):
    QUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "scambi.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argomenti):
        import subprocess
        return subprocess.run([sys.executable, os.path.join(self.QUI, "squadra.py"), *argomenti],
                              env={**os.environ, "K1_SCAMBI": self.file}, capture_output=True, text=True, timeout=20)

    def test_riga_di_comando_scrive_uno_scambio(self):
        r = self.cli("scambio", "Vega", "claude", "fatto, 3 file", "--progetto", "lancio")
        self.assertEqual(r.returncode, 0, r.stderr)
        [s] = squadra.leggi_scambi(percorso=self.file)
        self.assertEqual((s["da"], s["a"], s["testo"], s["progetto"]), ("vega", "claude", "fatto, 3 file", "lancio"))

    def test_riga_di_comando_sbagliata_non_scrive(self):
        r = self.cli("scambio", "vega")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.file))

    def test_esito_risposta(self):
        self.assertEqual(squadra.esito_risposta({"errore": False, "fermato": False}), "ha risposto")
        self.assertEqual(squadra.esito_risposta({"errore": False, "fermato": True}), "risposta fermata")
        self.assertEqual(squadra.esito_risposta({"errore": True, "fermato": False}), "risposta non riuscita")
        self.assertEqual(squadra.esito_risposta(None), "ha risposto")


class TestNuovoProgetto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = os.path.join(self.tmp.name, "squadre")

    def tearDown(self):
        self.tmp.cleanup()

    def test_crea_e_si_rilegge(self):
        id_ = squadra.crea_progetto("Città sicura!", "proteggere i dati",
                                    [{"agente": "claude", "ruolo": "guida"}, {"agente": "vega", "ruolo": "controlla"}],
                                    cartella=self.cartella)
        self.assertEqual(id_, "citta-sicura")
        [p] = squadra.leggi_progetti(self.cartella)
        self.assertEqual((p["nome"], p["obiettivo"]), ("Città sicura!", "proteggere i dati"))
        self.assertEqual([(m["agente"], m["riporta"]) for m in p["squadra"]], [("claude", "utente"), ("vega", "claude")])

    def test_non_sovrascrive_mai(self):
        a = squadra.crea_progetto("Prova", "", [{"agente": "claude", "ruolo": "guida"}], cartella=self.cartella)
        b = squadra.crea_progetto("Prova", "", [{"agente": "claude", "ruolo": "guida"}], cartella=self.cartella)
        self.assertEqual((a, b), ("prova", "prova-2"))
        self.assertEqual(len(squadra.leggi_progetti(self.cartella)), 2)

    def test_testi_su_una_riga_e_senza_separatori(self):
        id_ = squadra.crea_progetto("Riga\nnome: finto", "ob\n- vega | capo",
                                    [{"agente": "claude", "ruolo": "gui|da\n- x | y"}], cartella=self.cartella)
        [p] = squadra.leggi_progetti(self.cartella)
        self.assertEqual(p["id"], id_)
        self.assertEqual(p["nome"], "Riga nome: finto")
        self.assertEqual([m["agente"] for m in p["squadra"]], ["claude"])

    def test_dati_non_validi_rifiutati(self):
        for nome, squadra_ in (("", [{"agente": "claude", "ruolo": "guida"}]),
                               ("Ok", [{"agente": "../etc", "ruolo": "guida"}])):
            with self.assertRaises(ValueError):
                squadra.crea_progetto(nome, "", squadra_, cartella=self.cartella)
        self.assertFalse(os.path.exists(self.cartella) and os.listdir(self.cartella))

    def test_progetto_senza_agenti(self):
        # K1 pulito: si parte da un progetto vuoto e gli agenti si aggiungono dopo
        id_ = squadra.crea_progetto("Primo", "", [], cartella=self.cartella)
        [p] = squadra.leggi_progetti(self.cartella)
        self.assertEqual((p["id"], p["nome"], p["squadra"]), (id_, "Primo", []))


class TestProgettiDiOgniAgente(unittest.TestCase):
    def test_vista_dice_dove_lavora_ogni_agente(self):
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "squadre")
            squadra.crea_progetto("Alfa", "", [{"agente": "claude", "ruolo": "guida"}, {"agente": "lira", "ruolo": "x"}], cartella=c)
            squadra.crea_progetto("Beta", "", [{"agente": "claude", "ruolo": "guida"}], cartella=c)
            v = squadra.vista("alfa", [], [], cartella=c, scambi=os.path.join(t, "s.jsonl"))
            self.assertEqual(v["agente_progetti"], {"claude": ["Alfa", "Beta"], "lira": ["Alfa"]})


class TestFlusso(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = os.path.join(self.tmp.name, "squadre")
        self.pos = os.path.join(self.tmp.name, "posizioni.json")
        squadra.crea_progetto("Alfa", "", [{"agente": "claude", "ruolo": "guida"}, {"agente": "vega", "ruolo": "controlla"},
                                           {"agente": "lira", "ruolo": "archivista"}], cartella=self.c)

    def tearDown(self):
        self.tmp.cleanup()

    def riporta(self):
        return {m["agente"]: m["riporta"] for m in squadra.leggi_progetti(self.c)[0]["squadra"]}

    def test_cambia_a_chi_riporta(self):
        squadra.cambia_riporta("alfa", "lira", "vega", cartella=self.c)
        self.assertEqual(self.riporta(), {"claude": "utente", "vega": "claude", "lira": "vega"})

    def test_giro_chiuso_rifiutato(self):
        squadra.cambia_riporta("alfa", "lira", "vega", cartella=self.c)
        with self.assertRaises(ValueError):
            squadra.cambia_riporta("alfa", "vega", "lira", cartella=self.c)
        with self.assertRaises(ValueError):
            squadra.cambia_riporta("alfa", "vega", "vega", cartella=self.c)
        self.assertEqual(self.riporta()["vega"], "claude")

    def test_sconosciuti_rifiutati(self):
        for args in (("beta", "lira", "claude"), ("alfa", "nessuno", "claude"), ("alfa", "lira", "nessuno")):
            with self.assertRaises(ValueError):
                squadra.cambia_riporta(*args, cartella=self.c)


    def test_taglia_collegamento(self):
        squadra.cambia_riporta("alfa", "lira", "", cartella=self.c)
        self.assertEqual(self.riporta()["lira"], "")
        with open(os.path.join(self.c, "alfa.md"), encoding="utf-8") as f:
            self.assertIn("- lira | archivista | -", f.read())
        squadra.cambia_riporta("alfa", "lira", "vega", cartella=self.c)
        self.assertEqual(self.riporta()["lira"], "vega")

    def test_posizioni_salvate_per_progetto(self):
        squadra.salva_posizioni("alfa", {"claude": [10, 20], "lira": [300.5, 40], "<x>": [1, 1], "vega": ["a", 2]}, percorso=self.pos)
        self.assertEqual(squadra.leggi_posizioni("alfa", percorso=self.pos), {"claude": [10, 20], "lira": [300, 40]})
        self.assertEqual(squadra.leggi_posizioni("beta", percorso=self.pos), {})


class TestNuovoAgente(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = os.path.join(self.tmp.name, "squadre")
        squadra.crea_progetto("Alfa", "", [{"agente": "claude", "ruolo": "guida"}], cartella=self.c)

    def tearDown(self):
        self.tmp.cleanup()

    def squadra_(self):
        return [(m["agente"], m["ruolo"], m["riporta"]) for m in squadra.leggi_progetti(self.c)[0]["squadra"]]

    def test_aggiunge_agente(self):
        squadra.aggiungi_agente("alfa", "Scout", "ricerca | fonti", "claude", cartella=self.c)
        self.assertEqual(self.squadra_(), [("claude", "guida", "utente"), ("scout", "ricerca fonti", "claude")])

    def test_nome_doppio_o_non_valido_rifiutato(self):
        for agente, riporta in (("claude", "utente"), ("../x", "claude"), ("", "claude"), ("nuovo", "nessuno")):
            with self.assertRaises(ValueError):
                squadra.aggiungi_agente("alfa", agente, "ruolo", riporta, cartella=self.c)
        self.assertEqual(len(self.squadra_()), 1)

    def test_progetto_sconosciuto(self):
        with self.assertRaises(ValueError):
            squadra.aggiungi_agente("beta", "scout", "ricerca", "claude", cartella=self.c)


class TestFaccine(unittest.TestCase):
    PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = os.path.join(self.tmp.name, "faccine")

    def tearDown(self):
        self.tmp.cleanup()

    def test_costruita_salvata_e_riletta(self):
        squadra.salva_faccia("vega", {"colore": "#3366ff", "occhi": "felici"}, cartella=self.c)
        self.assertEqual(squadra.leggi_faccine(self.c), {"vega": {"colore": "#3366ff", "occhi": "felici"}})

    def test_immagine_sostituisce_la_costruita(self):
        squadra.salva_faccia("vega", {"colore": "#3366ff", "occhi": "punti"}, cartella=self.c)
        squadra.salva_faccia("vega", {"immagine": self.PNG}, cartella=self.c)
        self.assertEqual(squadra.leggi_faccine(self.c), {"vega": {"immagine": self.PNG}})

    def test_togli_torna_alla_base(self):
        squadra.salva_faccia("vega", {"immagine": self.PNG}, cartella=self.c)
        squadra.salva_faccia("vega", {"togli": True}, cartella=self.c)
        self.assertEqual(squadra.leggi_faccine(self.c), {})

    def test_dati_non_validi(self):
        for agente, dati in (("../x", {"colore": "#000000", "occhi": "punti"}),
                             ("vega", {"colore": "rosso", "occhi": "punti"}),
                             ("vega", {"colore": "#000000", "occhi": "<b>"}),
                             ("vega", {"immagine": "data:text/html;base64,PGI+"}),
                             ("vega", {"immagine": "data:image/png;base64," + "A" * 500000})):
            with self.assertRaises(ValueError):
                squadra.salva_faccia(agente, dati, cartella=self.c)
        self.assertEqual(squadra.leggi_faccine(self.c), {})


class TestFiliERuolo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = os.path.join(self.tmp.name, "squadre")
        self.f = os.path.join(self.tmp.name, "fili.json")
        squadra.crea_progetto("Alfa", "", [{"agente": "claude", "ruolo": "guida"}, {"agente": "vega", "ruolo": "controlla"}], cartella=self.c)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fili_liberi_salvati_e_puliti(self):
        fili = [["claude", "out", "vega", "in"], ["vega", "in", "utente", "out"], ["vega", "out", "vega", "in"],
                ["<x>", "out", "vega", "in"], ["claude", "su", "vega", "in"], ["claude", "out", "vega", "in"]]
        squadra.salva_fili("alfa", fili, percorso=self.f)
        self.assertEqual(squadra.leggi_fili("alfa", percorso=self.f),
                         [["claude", "out", "vega", "in"], ["vega", "in", "utente", "out"]])
        self.assertIsNone(squadra.leggi_fili("beta", percorso=self.f))

    def test_cambia_ruolo_ma_non_quello_dell_utente(self):
        squadra.cambia_ruolo("alfa", "vega", "revisore | capo", cartella=self.c)
        p = squadra.leggi_progetti(self.c)[0]
        self.assertEqual([(m["agente"], m["ruolo"], m["riporta"]) for m in p["squadra"]],
                         [("claude", "guida", "utente"), ("vega", "revisore capo", "claude")])
        for agente in ("utente", "nessuno"):
            with self.assertRaises(ValueError):
                squadra.cambia_ruolo("alfa", agente, "x", cartella=self.c)


class TestRegistroEStati(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "stato", "scambi.jsonl")
        self.reg = os.path.join(self.tmp.name, "stato", "registri")

    def tearDown(self):
        self.tmp.cleanup()

    def test_un_registro_per_progetto(self):
        squadra.registra_scambio("utente", "claude", "generale", "", percorso=self.file)
        squadra.registra_scambio("utente", "vega", "del lancio", "lancio", percorso=self.file)
        self.assertTrue(os.path.exists(os.path.join(self.reg, "lancio.jsonl")))
        self.assertEqual([m["testo"] for m in squadra.leggi_scambi("lancio", percorso=self.file)], ["del lancio", "generale"])
        self.assertEqual([m["testo"] for m in squadra.leggi_scambi("altro", percorso=self.file)], ["generale"])

    def test_progetto_con_nome_strano_va_nel_generale(self):
        squadra.registra_scambio("utente", "vega", "x", "../evil", percorso=self.file)
        self.assertFalse(os.path.exists(self.reg))
        self.assertEqual(squadra.leggi_scambi(None, percorso=self.file)[0]["testo"], "x")

    def test_stati_e_aggiornamento(self):
        i = squadra.registra_scambio("utente", "vega", "rivedi", "lancio", percorso=self.file,
                                     lavoro="in corso", perche="in attesa della risposta")
        [m] = squadra.leggi_scambi("lancio", percorso=self.file)
        self.assertEqual((m["id"], m["invio"], m["lavoro"], m["perche"]), (i, "inviato", "in corso", "in attesa della risposta"))
        squadra.aggiorna_scambio(i, "lancio", "eseguito", "ha risposto", percorso=self.file)
        [m] = squadra.leggi_scambi("lancio", percorso=self.file)
        self.assertEqual((m["testo"], m["lavoro"], m["perche"]), ("rivedi", "eseguito", "ha risposto"))

    def test_da_inviare(self):
        squadra.registra_scambio("utente", "vega", "aspetta", "lancio", percorso=self.file, invio="da inviare",
                                 lavoro="non eseguito", perche="Vega stava ancora rispondendo")
        [m] = squadra.leggi_scambi("lancio", percorso=self.file)
        self.assertEqual((m["invio"], m["lavoro"]), ("da inviare", "non eseguito"))

    def test_vecchie_righe_senza_stato(self):
        os.makedirs(os.path.dirname(self.file))
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"t": 1, "da": "a", "a": "b", "progetto": "", "testo": "vecchia"}) + "\n")
        [m] = squadra.leggi_scambi(None, percorso=self.file)
        self.assertEqual((m["testo"], m["id"], m["invio"], m["lavoro"]), ("vecchia", "", "", ""))


if __name__ == "__main__":
    unittest.main()
