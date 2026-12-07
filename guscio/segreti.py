"""Chiavi e token non devono finire in chiaro nel Registro né negli scambi della Squadra.

13/11: una chiave API incollata in chat era finita così nel Registro.
"""
import re

# AQ. = chiavi Google del nuovo formato, gsk_ = Groq (18/11: una chiave AQ. era sfuggita).
SEGRETI = re.compile(r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}"
                     r"|\bAQ\.[A-Za-z0-9_-]{20,}|\bgsk_[A-Za-z0-9]{20,}"
                     r"|xox[abpr]-[A-Za-z0-9-]{10,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)")


def nascondi(testo):
    return SEGRETI.sub("[chiave nascosta]", testo)
