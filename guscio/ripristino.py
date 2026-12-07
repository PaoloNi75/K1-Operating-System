"""K1 — l'indicatore «Foto» del Guscio: l'ultima foto di sicurezza (k1-foto.sh, cartella CARTELLA_FOTO nella home).

Le foto di sicurezza esistono solo sul PC dove si sviluppa K1: su un K1 installato da installa-k1.sh
lo strumento non c'è, e l'indicatore non si mostra (difetto del collaudo del 07/12, corretto il 09/12).
"""
import datetime
import glob
import os

CARTELLA_FOTO = "K1-Backup"


def ultima_foto(home):
    """«Foto 07/12 22:57», «Foto nessuna», oppure None se su questo PC non si fanno foto di sicurezza."""
    if not os.path.exists(os.path.join(home, "K1", "50-Strumenti", "k1-foto.sh")):
        return None
    foto = sorted(glob.glob(os.path.join(home, CARTELLA_FOTO, "20*")))
    if not foto:
        return "Foto nessuna"
    try:
        d = datetime.datetime.strptime(os.path.basename(foto[-1]), "%Y-%m-%d_%H%M")
        return "Foto " + d.strftime("%d/%m %H:%M")
    except ValueError:
        return "Foto " + os.path.basename(foto[-1])
