"""Voce → testo per il Guscio, sul portatile e senza internet (Vosk, modello italiano piccolo).
Uso: ~/.local/share/k1/voce/venv/bin/python trascrivi.py file.wav   (wav mono 16 kHz, 16 bit)
Stampa il testo riconosciuto (2026-11-10)."""
import json, os, sys, wave
from vosk import Model, KaldiRecognizer, SetLogLevel

MODELLO = os.path.expanduser("~/.local/share/k1/voce/vosk-model-small-it-0.22")


def trascrivi(percorso):
    SetLogLevel(-1)
    w = wave.open(percorso, "rb")
    r = KaldiRecognizer(Model(MODELLO), w.getframerate())
    pezzi = []
    while True:
        dati = w.readframes(4000)
        if not dati:
            break
        if r.AcceptWaveform(dati):
            pezzi.append(json.loads(r.Result()).get("text", ""))
    pezzi.append(json.loads(r.FinalResult()).get("text", ""))
    return " ".join(p for p in pezzi if p).strip()


if __name__ == "__main__":
    print(trascrivi(sys.argv[1]))
