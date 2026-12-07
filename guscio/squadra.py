"""La pagina «Squadra» del Guscio: chi lavora a cosa e cosa si dicono gli agenti.

Solo file leggibili, niente database.
- scambi: una riga JSON per messaggio in ~/.local/state/k1/scambi.jsonl
- progetti: un file Markdown per progetto in ~/K1/squadre/ (formato in squadre/LEGGIMI.md)
"""
import base64
import json
import os
import re
import time
import unicodedata
import uuid

import agenti
import motori
import segreti

UTENTE = agenti.UTENTE_ID  # la persona che usa il PC: radice della Squadra

HOME = os.path.expanduser("~")
SCAMBI = os.path.join(HOME, ".local", "state", "k1", "scambi.jsonl")
SQUADRE = os.path.join(HOME, "K1", "squadre")
PROFILI = os.path.join(SQUADRE, "agenti")  # carattere, tono, compiti, skill, MCP: dell'agente
FACCINE = os.path.join(SQUADRE, "faccine")  # la faccina è dell'agente, non del progetto
POSIZIONI = os.path.join(HOME, ".local", "state", "k1", "squadra-posizioni.json")
FILI = os.path.join(HOME, ".local", "state", "k1", "squadra-fili.json")  # collegamenti solo visivi
ID_VALIDO = re.compile(r"[a-z0-9-]{1,60}")  # lo stesso controllo di guscio.py sulle richieste
CODA = 200_000  # byte letti dalla fine del file degli scambi


def _registri(percorso, registri):
    return registri or os.path.join(os.path.dirname(percorso), "registri")


def _file_registro(progetto, percorso, registri):
    """Il registro del progetto (17/11: un file per progetto) o quello generale."""
    if progetto and ID_VALIDO.fullmatch(progetto):
        return os.path.join(_registri(percorso, registri), progetto + ".jsonl")
    return percorso


def _aggiungi_riga(file, riga):
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "a", encoding="utf-8") as f:
        f.write(json.dumps(riga, ensure_ascii=False) + "\n")


def registra_scambio(da, a, testo, progetto="", percorso=SCAMBI, registri=None, invio="inviato", lavoro="", perche="",
                     firma_di=None):
    """Aggiunge un messaggio al registro: chiavi nascoste, una riga sola, al massimo 120 caratteri.
    Stati (17/11): invio «inviato»/«da inviare»; lavoro «in corso»/«eseguito»/«non eseguito»; perché."""
    progetto = str(progetto).strip()[:60]
    if not ID_VALIDO.fullmatch(progetto):
        progetto = ""
    riga = {"id": uuid.uuid4().hex[:12], "t": int(time.time()),
            "da": str(da).strip().lower()[:30],
            "a": str(a).strip().lower()[:30],
            "progetto": progetto,
            "testo": " ".join(segreti.nascondi(str(testo)).split())[:120],
            "invio": invio if invio in ("inviato", "da inviare") else "inviato",
            "lavoro": lavoro if lavoro in ("", "in corso", "eseguito", "non eseguito") else "",
            "perche": " ".join(segreti.nascondi(str(perche)).split())[:160]}
    if firma_di:  # il Custode: chi scrive firma (la verifica: `squadra.py verifica-registro PROGETTO`)
        import custode
        riga["firma"] = custode.firma(firma_di, _da_firmare(riga))
        riga["firmato_da"] = firma_di
    _aggiungi_riga(_file_registro(progetto, percorso, registri), riga)
    return riga["id"]


def _da_firmare(r):
    return "|".join(str(r.get(k, "")) for k in ("id", "t", "da", "a", "progetto", "testo"))


def aggiorna_scambio(id_scambio, progetto, lavoro, perche="", percorso=SCAMBI, registri=None):
    """Cambia lo stato di un messaggio già scritto (riga di aggiornamento, il registro non si riscrive)."""
    if lavoro not in ("in corso", "eseguito", "non eseguito"):
        raise ValueError("Stato non valido.")
    progetto = progetto if ID_VALIDO.fullmatch(str(progetto)) else ""
    _aggiungi_riga(_file_registro(progetto, percorso, registri),
                   {"aggiorna": str(id_scambio)[:12], "t": int(time.time()), "lavoro": lavoro,
                    "perche": " ".join(segreti.nascondi(str(perche)).split())[:160]})


def _valido(r):
    return (isinstance(r, dict) and isinstance(r.get("t"), int)
            and all(isinstance(r.get(k), str) for k in ("da", "a", "progetto", "testo")))


def _coda(file):
    try:
        with open(file, "rb") as f:
            dimensione = os.path.getsize(file)
            f.seek(max(0, dimensione - CODA))
            righe = f.read().decode("utf-8", "replace").splitlines()
            return righe[1:] if dimensione > CODA else righe  # la prima riga letta può essere a metà
    except OSError:
        return []


def leggi_scambi(progetto=None, limite=30, percorso=SCAMBI, registri=None):
    """Gli ultimi scambi, dal più recente. Con un progetto: i suoi (dal suo registro) e quelli generali."""
    file = [percorso]
    if progetto and ID_VALIDO.fullmatch(progetto):
        file.append(_file_registro(progetto, percorso, registri))
    elif progetto is None:  # nessun progetto indicato: tutti i registri
        cartella = _registri(percorso, registri)
        try:
            file += [os.path.join(cartella, n) for n in sorted(os.listdir(cartella)) if n.endswith(".jsonl")]
        except OSError:
            pass
    messaggi, aggiornamenti = [], {}
    for f in file:
        for riga in _coda(f):
            try:
                r = json.loads(riga)
            except ValueError:
                continue
            if isinstance(r, dict) and isinstance(r.get("aggiorna"), str):
                aggiornamenti[r["aggiorna"]] = r  # vale l'ultimo
                continue
            if not _valido(r) or (progetto is not None and r["progetto"] not in ("", progetto)):
                continue
            messaggi.append(r)
    messaggi.sort(key=lambda r: r["t"])
    elenco = []
    for r in reversed(messaggi):
        m = {k: r[k] for k in ("t", "da", "a", "progetto", "testo")}
        m.update({"id": str(r.get("id", "")), "invio": str(r.get("invio", "")), "lavoro": str(r.get("lavoro", "")),
                  "perche": str(r.get("perche", "")), "firmato_da": str(r.get("firmato_da", "")) if r.get("firma") else ""})
        u = aggiornamenti.get(m["id"]) if m["id"] else None
        if u:
            m["lavoro"], m["perche"] = str(u.get("lavoro", m["lavoro"])), str(u.get("perche", m["perche"]))
        elenco.append(m)
        if len(elenco) >= limite:
            break
    return elenco


def _autorizzazioni(attivo, verifica):
    """Per la pagina: chi è autorizzato a fare cosa nel progetto (il Custode, passo 2e)."""
    if not attivo:
        return {}
    if verifica is None:
        import custode
        verifica = custode.verifica
    esito = {}
    for m in attivo["squadra"]:
        try:
            esito[m["agente"]] = verifica(attivo["id"], m["agente"])
        except Exception:  # la pagina non deve mai cadere per il Custode
            esito[m["agente"]] = {"valida": False, "permessi": [], "scadenza": "", "motivo": "verifica non riuscita"}
    return esito


def _leggi_progetto(percorso):
    with open(percorso, encoding="utf-8") as f:
        testo = f.read(20000)
    campi, squadra = {}, []
    for riga in testo.splitlines():
        riga = riga.strip()
        if riga.startswith("- "):
            parti = [x.strip() for x in riga[2:].split("|")]
            if len(parti) < 2 or not parti[0]:
                continue  # riga rotta: si salta, le altre restano
            capo = UTENTE if not squadra else squadra[0]["agente"]
            if len(parti) > 2 and parti[2] == "-":
                riporta = ""  # collegamento tagliato: nessun superiore
            else:
                riporta = parti[2].lower()[:30] if len(parti) > 2 and parti[2] else capo
            squadra.append({"agente": parti[0].lower()[:30], "ruolo": parti[1][:60], "riporta": riporta})
        else:
            k, sep, v = riga.partition(":")
            k = k.strip().lower()
            if sep and k in ("nome", "obiettivo", "stato") and k not in campi:
                campi[k] = v.strip()[:200]
    nome_file = os.path.basename(percorso)[:-3]
    return {"id": nome_file, "nome": campi.get("nome") or nome_file, "obiettivo": campi.get("obiettivo", ""),
            "stato": campi.get("stato", ""), "squadra": squadra}


def leggi_progetti(cartella=SQUADRE):
    """I progetti della Squadra, ordinati per nome. File illeggibili o scritti male non fermano nulla."""
    try:
        nomi = sorted(os.listdir(cartella))
    except OSError:
        return []
    progetti = []
    for nome in nomi:
        if not nome.endswith(".md") or not ID_VALIDO.fullmatch(nome[:-3]):
            continue  # LEGGIMI.md, nomi con maiuscole o spazi: non sono progetti
        try:
            progetti.append(_leggi_progetto(os.path.join(cartella, nome)))
        except (OSError, UnicodeDecodeError):
            continue
    return sorted(progetti, key=lambda p: p["nome"].casefold())


def vista(id_progetto, agenti, biglietti, cartella=SQUADRE, scambi=SCAMBI, posizioni=POSIZIONI, faccine=FACCINE,
          profili=PROFILI, fili=FILI, autorizza_con=None):
    """Tutto quello che la pagina «Squadra» disegna, per il progetto scelto (o il primo)."""
    progetti = leggi_progetti(cartella)
    attivo = next((p for p in progetti if p["id"] == id_progetto), progetti[0] if progetti else None)
    stato = {a.get("voce"): a for a in agenti}
    dati_attivo = None
    if attivo is not None:
        nodi = [{"agente": UTENTE, "ruolo": "decide", "riporta": "", "colore": "verde", "nota": ""}]
        for m in attivo["squadra"]:
            if m["agente"] == UTENTE:
                continue  # chi usa il PC è sempre la radice
            a = stato.get(m["agente"])
            nodi.append({**m, "colore": a["colore"] if a else "grigio",
                         "nota": a.get("nota", "") if a else "non collegato"})
        dati_attivo = {"id": attivo["id"], "nome": attivo["nome"], "obiettivo": attivo["obiettivo"], "nodi": nodi}
    dove = {}
    for p in progetti:
        for m in p["squadra"]:
            if p["nome"] not in dove.setdefault(m["agente"], []):
                dove[m["agente"]].append(p["nome"])
    return {"progetti": [{"id": p["id"], "nome": p["nome"]} for p in progetti],
            "attivo": dati_attivo,
            "agente_progetti": dove,
            "posizioni": leggi_posizioni(attivo["id"], percorso=posizioni) if attivo else {},
            "faccine": leggi_faccine(faccine),
            "fili": leggi_fili(attivo["id"], percorso=fili) if attivo else None,
            "autorizzazioni": _autorizzazioni(attivo, autorizza_con),
            "profili": {m["agente"]: leggi_profilo(m["agente"], cartella=profili) for m in (attivo["squadra"] if attivo else [])},
            "motori": motori.elenco(),  # per il menu «Motore» di «Nuovo agente» (29/11)
            "motore_di": {m["agente"]: motori.motore_di(m["agente"], leggi_profilo(m["agente"], cartella=profili))
                          for m in (attivo["squadra"] if attivo else [])},
            "scambi": leggi_scambi(attivo["id"] if attivo else None, percorso=scambi) if progetti else [],
            "biglietti": biglietti}


AGENTE_VALIDO = re.compile(r"[a-z0-9-]{1,30}")


def _una_riga(testo, massimo):
    return " ".join(str(testo).replace("|", " ").split())[:massimo]


def crea_progetto(nome, obiettivo, squadra, cartella=SQUADRE):
    """Scrive un progetto nuovo e ne restituisce l'id. Non sovrascrive mai un file che c'è già."""
    nome, obiettivo = _una_riga(nome, 80), _una_riga(obiettivo, 200)
    if not nome:
        raise ValueError("Il progetto ha bisogno di un nome.")
    membri = []
    for m in squadra:
        agente = str(m.get("agente", "")).strip().lower()
        if not AGENTE_VALIDO.fullmatch(agente):
            raise ValueError("Nome di agente non valido.")
        membri.append((agente, _una_riga(m.get("ruolo", ""), 60) or "aiuta"))
    # Senza agenti si può partire lo stesso (K1 pulito): li si aggiunge dopo con «Nuovo agente».
    base = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:55] or "progetto"
    os.makedirs(cartella, exist_ok=True)
    testo = (f"nome: {nome}\nobiettivo: {obiettivo}\nstato: attivo\n\n"
             + "".join(f"- {a} | {r}\n" for a, r in membri)
             + "\nVedi [[K1-Squadra-Guscio]].\n")
    for n in range(1, 100):
        id_ = base if n == 1 else f"{base}-{n}"
        try:
            with open(os.path.join(cartella, id_ + ".md"), "x", encoding="utf-8") as f:
                f.write(testo)
            return id_
        except FileExistsError:
            continue
    raise ValueError("Troppi progetti con lo stesso nome.")



def cambia_riporta(id_progetto, agente, riporta, cartella=SQUADRE):
    """Cambia a chi riporta un agente nel file del progetto. Niente giri chiusi, niente sconosciuti."""
    progetto = next((p for p in leggi_progetti(cartella) if p["id"] == id_progetto), None)
    if progetto is None:
        raise ValueError("Progetto sconosciuto.")
    capi = {m["agente"]: m["riporta"] for m in progetto["squadra"]}
    if agente not in capi:
        raise ValueError("Agente non in questo progetto.")
    if riporta not in (UTENTE, "") and riporta not in capi:
        raise ValueError("Il nuovo superiore non è in questo progetto.")
    capi[agente] = riporta
    x, visti = agente, set()
    while x not in (UTENTE, ""):  # dal nuovo legame si arriva all'utente o a un agente scollegato, mai in giro
        if x in visti or x not in capi:
            raise ValueError("Così si creerebbe un giro chiuso.")
        visti.add(x)
        x = capi[x]
    percorso = os.path.join(cartella, id_progetto + ".md")
    with open(percorso, encoding="utf-8") as f:
        righe = f.read().split("\n")
    for i, riga in enumerate(righe):
        parti = [p.strip() for p in riga.strip()[2:].split("|")] if riga.strip().startswith("- ") else []
        if len(parti) >= 2 and parti[0].lower() == agente:
            righe[i] = f"- {parti[0]} | {parti[1]} | {riporta or '-'}"
    nuovo = percorso + ".nuovo"
    with open(nuovo, "w", encoding="utf-8") as f:
        f.write("\n".join(righe))
    os.replace(nuovo, percorso)


def aggiungi_agente(id_progetto, agente, ruolo, riporta, cartella=SQUADRE):
    """«+ Nuovo agente»: aggiunge una riga alla squadra del progetto, dopo l'ultimo agente."""
    progetto = next((p for p in leggi_progetti(cartella) if p["id"] == id_progetto), None)
    if progetto is None:
        raise ValueError("Progetto sconosciuto.")
    agente = str(agente).strip().lower()
    if not AGENTE_VALIDO.fullmatch(agente) or agente == UTENTE:
        raise ValueError("Nome non valido: solo lettere minuscole, numeri e trattini.")
    membri = {m["agente"] for m in progetto["squadra"]}
    if agente in membri:
        raise ValueError("C'è già un agente con questo nome nel progetto.")
    riporta = str(riporta).strip().lower()
    if riporta != UTENTE and riporta not in membri:
        raise ValueError("Il superiore scelto non è in questo progetto.")
    percorso = os.path.join(cartella, id_progetto + ".md")
    with open(percorso, encoding="utf-8") as f:
        righe = f.read().split("\n")
    ultimo = max((i for i, r in enumerate(righe) if r.strip().startswith("- ")), default=None)
    if ultimo is None:  # nessun agente ancora: dopo l'intestazione
        ultimo = next((i for i, r in enumerate(righe) if not r.strip()), len(righe) - 1)
    righe.insert(ultimo + 1, f"- {agente} | {_una_riga(ruolo, 60) or 'aiuta'} | {riporta}")
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        f.write("\n".join(righe))
    os.replace(percorso + ".nuovo", percorso)


OCCHI = ("punti", "ovali", "felici", "sonno")
IMMAGINE = re.compile(r"data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}")


def _faccia_valida(dati):
    if not isinstance(dati, dict):
        return None
    if "immagine" in dati:
        img = str(dati["immagine"])
        if not IMMAGINE.fullmatch(img) or len(img) > 420_000:
            return None
        try:
            if len(base64.b64decode(img.split(",", 1)[1], validate=True)) > 300_000:
                return None
        except ValueError:
            return None
        return {"immagine": img}
    colore, occhi = str(dati.get("colore", "")).lower(), dati.get("occhi")
    if re.fullmatch(r"#[0-9a-f]{6}", colore) and occhi in OCCHI:
        return {"colore": colore, "occhi": occhi}
    return None


def leggi_faccine(cartella=FACCINE):
    """Le faccine scelte o costruite da chi usa il PC, per nome di agente."""
    faccine = {}
    try:
        nomi = os.listdir(cartella)
    except OSError:
        return {}
    for nome in nomi:
        agente = nome[:-5]
        if not nome.endswith(".json") or not AGENTE_VALIDO.fullmatch(agente):
            continue
        try:
            with open(os.path.join(cartella, nome), encoding="utf-8") as f:
                dati = _faccia_valida(json.load(f))
        except (OSError, ValueError):
            continue
        if dati:
            faccine[agente] = dati
    return faccine


def salva_faccia(agente, dati, cartella=FACCINE):
    """La stellina ✦: salva una faccina costruita (colore + occhi) o un'immagine; «togli» torna alla base."""
    agente = str(agente).strip().lower()
    if not AGENTE_VALIDO.fullmatch(agente):
        raise ValueError("Nome di agente non valido.")
    percorso = os.path.join(cartella, agente + ".json")
    if isinstance(dati, dict) and dati.get("togli"):
        if os.path.exists(percorso):
            os.remove(percorso)
        return
    pulita = _faccia_valida(dati)
    if pulita is None:
        raise ValueError("Faccina non valida (colore, occhi o immagine fino a 300 KB: png, jpeg, webp).")
    os.makedirs(cartella, exist_ok=True)
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        json.dump(pulita, f)
    os.replace(percorso + ".nuovo", percorso)


PROFILO_VUOTO = {"carattere": "", "tono": "", "compiti": [], "skill": [], "mcp": [], "subagent": False, "motore": ""}


def _pulisci_profilo(d):
    d = d if isinstance(d, dict) else {}
    lista = lambda x: [str(v).strip()[:80] for v in (x if isinstance(x, list) else []) if str(v).strip()][:20]
    return {"carattere": str(d.get("carattere", "")).strip()[:600],
            "tono": " ".join(str(d.get("tono", "")).split())[:40],
            "compiti": lista(d.get("compiti")), "skill": lista(d.get("skill")), "mcp": lista(d.get("mcp")),
            "subagent": d.get("subagent") is True,
            "motore": d.get("motore") if motori.valido(d.get("motore")) else ""}


def leggi_profilo(agente, cartella=PROFILI):
    try:
        with open(os.path.join(cartella, str(agente) + ".json"), encoding="utf-8") as f:
            return _pulisci_profilo(json.load(f))
    except (OSError, ValueError):
        return dict(PROFILO_VUOTO)


def salva_profilo(agente, dati, cartella=PROFILI):
    """Profilo dell'agente (18/11): carattere, tono, compiti, skill, connettori MCP, sub-agent."""
    agente = str(agente).strip().lower()
    if not AGENTE_VALIDO.fullmatch(agente):
        raise ValueError("Nome di agente non valido.")
    pulito = _pulisci_profilo(dati)
    pulito["motore"] = leggi_profilo(agente, cartella)["motore"]  # il motore si sceglie solo alla creazione
    _scrivi_profilo(agente, pulito, cartella)


def _scrivi_profilo(agente, pulito, cartella):
    os.makedirs(cartella, exist_ok=True)
    percorso = os.path.join(cartella, agente + ".json")
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        json.dump(pulito, f, ensure_ascii=False, indent=1)
    os.replace(percorso + ".nuovo", percorso)


def imposta_motore(agente, motore, cartella=PROFILI):
    """«Nuovo agente» (29/11): il motore scelto va nel profilo. Se l'agente ne ha già un altro, si ferma:
    cambiarlo farebbe ricominciare la sua sessione da capo."""
    agente = str(agente).strip().lower()
    if not AGENTE_VALIDO.fullmatch(agente):
        raise ValueError("Nome di agente non valido.")
    if not motori.valido(motore):
        raise ValueError("Motore sconosciuto.")
    profilo = leggi_profilo(agente, cartella)
    if profilo["motore"] and profilo["motore"] != motore:
        raise ValueError(f"{nome_visibile(agente)} esiste già e usa il motore {motori.MOTORI[profilo['motore']]['nome']}.")
    profilo["motore"] = motore
    _scrivi_profilo(agente, profilo, cartella)


def nome_visibile(agente):
    """Come si chiama l'agente: il nome delle impostazioni (agenti.py), altrimenti la chiave con la maiuscola."""
    return agenti.nome(agente)


def testo_persona(agente, ruolo, profilo, strumenti=True):
    """Le istruzioni che l'agente riceve nella sua chat privata della Squadra."""
    nome = nome_visibile(agente)
    righe = [f"Sei {nome}, un agente della Squadra di K1. Il tuo ruolo: {ruolo or 'aiutare'}.",
             f"Parli con {agenti.utente() or 'chi usa questo PC'} in questa chat privata: italiano semplice, frasi brevi, onestà prima di tutto."]
    persona = (agenti.di(agente) or {}).get("persona")
    if persona:  # quello che l'agente deve sapere di sé, dalle impostazioni di chi usa il PC
        righe.append(persona)
    if profilo.get("carattere"):
        righe.append("Il tuo carattere: " + profilo["carattere"])
    if profilo.get("tono"):
        righe.append("Il tuo tono: " + profilo["tono"] + ".")
    if profilo.get("compiti"):
        righe.append("I tuoi compiti: " + "; ".join(profilo["compiti"]) + ".")
    if strumenti and profilo.get("skill"):
        righe.append("Skill che puoi usare: " + ", ".join(profilo["skill"]) + ".")
    if strumenti and profilo.get("mcp"):
        righe.append("Connettori MCP che puoi usare: " + ", ".join(profilo["mcp"]) + ".")
    if profilo.get("subagent"):
        righe.append(f"Se un compito è molto complesso, puoi proporre a {agenti.utente() or 'chi usa il PC'} di creare sub-agent dedicati solo a quel "
                     "compito: spiega quali e perché, e non crearli senza il suo ok.")
    return "\n".join(righe)


def cambia_ruolo(id_progetto, agente, ruolo, cartella=SQUADRE):
    """Il ruolo si decide all'origine del progetto o si cambia in corsa; chi usa il PC resta il leader."""
    progetto = next((p for p in leggi_progetti(cartella) if p["id"] == id_progetto), None)
    if progetto is None:
        raise ValueError("Progetto sconosciuto.")
    if agente == UTENTE:
        raise ValueError("Chi usa il PC è il leader: il suo ruolo non cambia.")
    if agente not in {m["agente"] for m in progetto["squadra"]}:
        raise ValueError("Agente non in questo progetto.")
    ruolo = _una_riga(ruolo, 60) or "aiuta"
    percorso = os.path.join(cartella, id_progetto + ".md")
    with open(percorso, encoding="utf-8") as f:
        righe = f.read().split("\n")
    for i, riga in enumerate(righe):
        parti = [p.strip() for p in riga.strip()[2:].split("|")] if riga.strip().startswith("- ") else []
        if len(parti) >= 2 and parti[0].lower() == agente:
            righe[i] = " | ".join([f"- {parti[0]}", ruolo] + parti[2:3])
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        f.write("\n".join(righe))
    os.replace(percorso + ".nuovo", percorso)


def leggi_fili(id_progetto, percorso=FILI):
    """Collegamenti disegnati nella scheda Stato (solo visivi); None = mai disegnati."""
    d = _leggi_tutte_posizioni(percorso).get(id_progetto)
    return d if isinstance(d, list) else None


def salva_fili(id_progetto, fili, percorso=FILI):
    pulite, viste = [], set()
    for f in list(fili)[:200]:
        if not (isinstance(f, list) and len(f) == 4):
            continue
        da, pda, a, pa = (str(x) for x in f)
        nome_ok = lambda x: x == UTENTE or AGENTE_VALIDO.fullmatch(x)
        if nome_ok(da) and nome_ok(a) and da != a and pda in ("in", "out") and pa in ("in", "out") and (da, pda, a, pa) not in viste:
            viste.add((da, pda, a, pa))
            pulite.append([da, pda, a, pa])
    tutte = _leggi_tutte_posizioni(percorso)
    tutte[id_progetto] = pulite
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        json.dump(tutte, f)
    os.replace(percorso + ".nuovo", percorso)


def _leggi_tutte_posizioni(percorso):
    try:
        with open(percorso, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def leggi_posizioni(id_progetto, percorso=POSIZIONI):
    d = _leggi_tutte_posizioni(percorso).get(id_progetto, {})
    return d if isinstance(d, dict) else {}


def salva_posizioni(id_progetto, posizioni, percorso=POSIZIONI):
    """Dove stanno i riquadri nella scheda Stato. Solo agenti con nome valido e numeri veri."""
    pulite = {}
    for agente, xy in list(posizioni.items())[:40]:
        if (AGENTE_VALIDO.fullmatch(str(agente)) or agente == UTENTE) and isinstance(xy, list) and len(xy) == 2 \
                and all(isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n < 10000 for n in xy):
            pulite[agente] = [int(xy[0]), int(xy[1])]
    tutte = _leggi_tutte_posizioni(percorso)
    tutte[id_progetto] = pulite
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        json.dump(tutte, f)
    os.replace(percorso + ".nuovo", percorso)


def esito_risposta(dati):
    """Cosa scrivere negli scambi a fine risposta: mai il testo della risposta, solo com'è andata."""
    dati = dati or {}
    if dati.get("fermato"):
        return "risposta fermata"
    if dati.get("errore"):
        return "risposta non riuscita"
    return "ha risposto"


def principale(argomenti=None):
    """Riga di comando per gli agenti: python3 squadra.py scambio DA A "testo" [--progetto ID]."""
    import argparse
    parser = argparse.ArgumentParser(prog="squadra.py", description="Scrive un messaggio nel registro della Squadra.")
    sotto = parser.add_subparsers(dest="comando", required=True)
    s = sotto.add_parser("scambio", help="un agente lascia un messaggio a un altro")
    s.add_argument("da")
    s.add_argument("a")
    s.add_argument("testo")
    s.add_argument("--progetto", default="")
    v = sotto.add_parser("verifica-registro", help="controlla le firme dei messaggi di un progetto")
    v.add_argument("progetto")
    args = parser.parse_args(argomenti)
    if args.comando == "verifica-registro":
        import custode
        file = _file_registro(args.progetto, os.environ.get("K1_SCAMBI", SCAMBI), None)
        buoni = cattivi = senza = 0
        for riga in _coda(file):
            try:
                r = json.loads(riga)
            except ValueError:
                continue
            if not isinstance(r, dict) or "aggiorna" in r:
                continue
            if not r.get("firma"):
                senza += 1
            elif custode.verifica_firma(r.get("firmato_da", ""), _da_firmare(r), r["firma"]):
                buoni += 1
            else:
                cattivi += 1
                print("FIRMA NON VALIDA:", r.get("da"), "→", r.get("a"), r.get("testo", "")[:60])
        print(f"firmati e validi: {buoni} · firma non valida: {cattivi} · senza firma: {senza}")
        return 1 if cattivi else 0
    registra_scambio(args.da, args.a, args.testo, args.progetto, percorso=os.environ.get("K1_SCAMBI", SCAMBI))
    return 0


if __name__ == "__main__":
    raise SystemExit(principale())
