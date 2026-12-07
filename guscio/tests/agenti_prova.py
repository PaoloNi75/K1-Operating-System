"""Impostazioni degli agenti per le prove: due agenti finti, mai quelli veri di chi usa il PC.

Basta importare questo modulo prima di provare: K1_AGENTI punta a un file temporaneo.
"""
import atexit
import json
import os
import shutil
import tempfile

CARTELLA = tempfile.mkdtemp(prefix="k1-agenti-prova-")
atexit.register(shutil.rmtree, CARTELLA, ignore_errors=True)
FILE = os.path.join(CARTELLA, "agenti.json")
LANCIATORE = os.path.join(CARTELLA, "bin", "revisore")

DATI = {
    "utente": "Prova",
    "predefinito": "guida",
    "agenti": {
        "guida": {"nome": "Guida", "persona": "Sei la guida di prova.", "parole": ["gui"], "risveglio": True},
        "revisore": {"nome": "Revisore", "motore": "codex", "cartella": os.path.join(CARTELLA, "revisore"),
                     "lanciatore": LANCIATORE},
    },
    "programmi_extra": {"pi": ["pi-gabbia", "../non/un/nome", "pi --opzione"]},
}


def scrivi(dati=None, percorso=FILE):
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(DATI if dati is None else dati, f)
    os.environ["K1_AGENTI"] = percorso


scrivi()
