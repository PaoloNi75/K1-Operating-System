#!/usr/bin/env bash
# K1 — installa K1 su un Debian 13 (trixie) che c'è già.
#
#   sudo bash installa-k1.sh            installa (si può rilanciare: aggiorna K1)
#   sudo bash installa-k1.sh --prova    dice cosa farebbe, non tocca niente
#   sudo bash installa-k1.sh --annulla  rimette il sistema com'era prima di K1
#   --schede  aggiunge anche K1 Schede (estensione di Firefox non firmata: per
#             caricarla Firefox deve accettare estensioni senza firma)
#
# Cosa fa: aggiunge i pacchetti che mancano, mette il Guscio in /opt/k1 e la
# sessione grafica K1 (labwc) tra quelle che si scelgono all'accesso, accende il
# firewall e gli aggiornamenti di sicurezza automatici.
# Cosa NON fa: non tocca dischi, avvio (GRUB), utenti, password né `sudo`; non
# installa nessuna intelligenza artificiale (la CLI del tuo agente la scarichi
# tu dal sito ufficiale). Ogni file toccato finisce nel registro
# /var/lib/k1/registro, con una copia di riserva: --annulla lo legge al contrario.
#
# K1 è software libero: GPL-3.0-or-later.
set -euo pipefail

QUI="$(cd "$(dirname "$0")" && pwd)"
# Due disposizioni: repository pubblico (installa/ accanto a guscio/) o 60-Codice/installa/pubblico.
if [ -d "$QUI/../guscio" ]; then
  GUSCIO="$(cd "$QUI/../guscio" && pwd)"; FILE="$QUI/file"
else
  GUSCIO="$(cd "$QUI/../../guscio" && pwd)"; FILE="$(cd "$QUI/../file" && pwd)"
fi
DEST=/opt/k1
STATO=/var/lib/k1
REGISTRO=$STATO/registro
RISERVE=$STATO/riserve

PACCHETTI=(
  labwc foot wlrctl grim mako-notifier libnotify-bin wl-clipboard xwayland swaybg
  brightnessctl pipewire wireplumber pipewire-pulse
  fonts-noto-core adwaita-icon-theme xdg-utils
  python3 python3-gi gir1.2-gtk-4.0 gir1.2-webkit-6.0
  firefox-esr zathura zathura-pdf-poppler imv less git curl rsync
  nftables unattended-upgrades
)

MODO=installa; SCHEDE=0
for a in "$@"; do
  case "$a" in
    --prova) MODO=prova ;;
    --annulla) MODO=annulla ;;
    --schede) SCHEDE=1 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "Opzione sconosciuta: $a (vedi --help)"; exit 2 ;;
  esac
done

dici() { echo "K1: $*"; }
avviso() { AVVISI+=("$*"); }   # mostrati tutti insieme alla fine
AVVISI=()
fai() { if [ "$MODO" = prova ]; then echo "   (prova) $*"; else "$@"; fi; }
annota() { [ "$MODO" = prova ] || echo "$*" >> "$REGISTRO"; }
gia_annotato() { [ -f "$REGISTRO" ] && grep -qxF "$*" "$REGISTRO"; }

[ "$(id -u)" -eq 0 ] || { echo "Serve l'amministratore: sudo bash $0 ${1:-}"; exit 1; }

# ---------------------------------------------------------------- annulla
annulla() {
  [ -f "$REGISTRO" ] || { dici "non trovo $REGISTRO: K1 non risulta installato da questo script."; exit 1; }
  dici "rimetto il sistema com'era (leggo $REGISTRO al contrario)"
  local pacchetti=()
  while read -r tipo a b; do
    case "$tipo" in
      nuovo)    rm -f -- "$a" && echo "  tolto $a" ;;
      dir)      rmdir -- "$a" 2>/dev/null && echo "  tolta la cartella $a" ;;
      cartella) rm -rf -- "$a" && echo "  tolta $a" ;;
      riserva)  cp -a -- "$b" "$a" && echo "  ripristinato $a" ;;
      servizio) systemctl disable --now "$a" >/dev/null 2>&1 || true; echo "  spento $a" ;;
      pacchetto|dipendenza) dpkg-query -W -f='${Status}' "$a" 2>/dev/null | grep -q 'install ok installed' && pacchetti+=("$a") ;;
    esac
  done < <(tac "$REGISTRO")
  if [ -f /etc/nftables.conf ] && systemctl is-active -q nftables; then
    systemctl restart nftables || true
  fi
  if [ ${#pacchetti[@]} -gt 0 ]; then
    # Si tolgono solo se apt non porterebbe via nient'altro (programmi messi dopo che ne hanno bisogno).
    local altri
    altri=$(apt-get -s purge "${pacchetti[@]}" 2>/dev/null | awk '/^(Purg|Remv) /{print $2}' \
            | grep -vxF -f <(printf '%s\n' "${pacchetti[@]}") || true)
    dici "pacchetti aggiunti da K1: ${#pacchetti[@]}"
    if [ -n "$altri" ]; then
      dici "non li tolgo: servono anche a programmi installati dopo ($(echo $altri))."
    else
      read -r -p "K1: li tolgo? [s/N] " r || r=n
      if [ "$r" = s ] || [ "$r" = S ]; then
        apt-get -y -q purge "${pacchetti[@]}"
      else
        dici "lasciati installati."
      fi
    fi
  fi
  rm -rf -- "$STATO"
  dici "fatto: il sistema è com'era prima di K1."
  exit 0
}
[ "$MODO" = annulla ] && annulla

# ---------------------------------------------------------------- controlli
. /etc/os-release
[ "${ID:-}" = debian ] && [ "${VERSION_ID:-}" = 13 ] || {
  echo "K1 per ora si installa solo su Debian 13 (trixie). Qui c'è: ${PRETTY_NAME:-sconosciuto}."; exit 1; }
UTENTE="${SUDO_USER:-}"
[ -n "$UTENTE" ] && [ "$UTENTE" != root ] || { echo "Lancialo dal tuo utente con sudo, non da root."; exit 1; }
[ -f "$GUSCIO/guscio.py" ] || { echo "Non trovo il Guscio in $GUSCIO."; exit 1; }

dici "installo K1 per l'utente «$UTENTE» (modo: $MODO)"
[ "$MODO" = prova ] || install -d -m 755 "$STATO" "$RISERVE"

# Copia di riserva (una sola volta, la prima) e annotazione di ogni file toccato.
tocca() {  # tocca DESTINAZIONE: annota se è nuovo o se ne fa la riserva
  local d="$1" p nuove=()
  gia_annotato "nuovo $d" && return 0
  grep -q "^riserva $d " "$REGISTRO" 2>/dev/null && return 0
  # Le cartelle che non c'erano: annotate dalla più esterna, --annulla le toglie se vuote.
  p=$(dirname "$d")
  while [ ! -e "$p" ]; do nuove=("$p" "${nuove[@]}"); p=$(dirname "$p"); done
  for p in "${nuove[@]}"; do gia_annotato "dir $p" || annota "dir $p"; done
  if [ -e "$d" ]; then
    local r="$RISERVE/$(echo "$d" | sed 's|^/||; s|/|__|g')"
    fai cp -a -- "$d" "$r"
    annota "riserva $d $r"
  else
    annota "nuovo $d"
  fi
}
metti() {  # metti SORGENTE DESTINAZIONE PERMESSI
  tocca "$2"
  fai install -D -m "$3" "$1" "$2"
}
scrivi() {  # scrivi DESTINAZIONE PERMESSI  (contenuto da stdin)
  tocca "$1"
  if [ "$MODO" = prova ]; then echo "   (prova) scrivo $1"; cat >/dev/null
  else install -d "$(dirname "$1")"; cat > "$1"; chmod "$2" "$1"; fi
}

# ---------------------------------------------------------------- 1. pacchetti
mancano=()
for p in "${PACCHETTI[@]}"; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'install ok installed' || mancano+=("$p")
done
if [ ${#mancano[@]} -gt 0 ]; then
  dici "pacchetti da aggiungere (${#mancano[@]}): ${mancano[*]}"
  # Annotati prima di installare: se apt si ferma a metà, --annulla sa comunque cosa togliere.
  for p in "${mancano[@]}"; do annota "pacchetto $p"; done
  [ "$MODO" = prova ] || dpkg-query -W -f='${Package}\n' | sort > "$STATO/pacchetti-prima"
  fai apt-get update -q
  stato_apt=0
  fai env DEBIAN_FRONTEND=noninteractive apt-get -y -q install --no-install-recommends "${mancano[@]}" || stato_apt=$?
  # Anche quelli arrivati insieme (le dipendenze): --annulla toglie pure questi.
  if [ "$MODO" != prova ]; then
    dpkg-query -W -f='${Package}\n' | sort | comm -13 "$STATO/pacchetti-prima" - \
      | { grep -vxF -f <(printf '%s\n' "${mancano[@]}") || true; } | while read -r p; do annota "dipendenza $p"; done
    rm -f "$STATO/pacchetti-prima"
  fi
  [ "$stato_apt" -eq 0 ] || { echo "apt non è riuscito a installare i pacchetti: per tornare indietro  sudo bash $0 --annulla"; exit 1; }
else
  dici "pacchetti: c'è già tutto"
fi

# ---------------------------------------------------------------- 2. il codice in /opt/k1
dici "metto il Guscio in $DEST"
gia_annotato "cartella $DEST" || { [ -e "$DEST" ] && { echo "$DEST esiste già e non l'ho creato io: mi fermo."; exit 1; }; annota "cartella $DEST"; }
fai install -d -m 755 "$DEST" "$DEST/bin"
fai rsync -a --delete --exclude='__pycache__' --exclude='tests' --exclude='apparmor' "$GUSCIO/" "$DEST/guscio/"
fai install -m 755 "$QUI/bin/k1-agente" "$QUI/bin/k1-primo-avvio" "$FILE/bin/k1-tasti" "$DEST/bin/"
[ "$MODO" = prova ] || echo "K1 $(date +%F) — installato da installa-k1.sh" > "$DEST/VERSIONE"

# ---------------------------------------------------------------- 3. la sessione K1 (labwc)
dici "preparo la sessione grafica K1 (labwc)"
genera() {  # i file di questa macchina puntano a ~/K1: qui puntano a /opt/k1
  sed -e "s|python3 \$HOME/K1/60-Codice/guscio/guscio.py|python3 $DEST/guscio/guscio.py|g" \
      -e "s|python3 \"\$HOME/K1/60-Codice/guscio/guscio.py\"|python3 $DEST/guscio/guscio.py|g" \
      -e "s|\$HOME/K1/50-Strumenti/k1-claude.sh|$DEST/bin/k1-agente|g" \
      -e "s|/usr/local/bin/k1-primo-avvio|$DEST/bin/k1-primo-avvio|g" \
      -e "s|command=\"k1-tasti |command=\"$DEST/bin/k1-tasti |g" \
      -e 's|label="Claude"|label="Agente"|' "$1"
}
for f in rc.xml menu.xml autostart; do
  genera "$FILE/labwc/$f" | scrivi "/etc/xdg/labwc/$f" 644
done
# Ambiente: lingua e tastiera sono quelle già scelte su questo Debian.
TASTIERA=$(sed -n 's/^XKBLAYOUT="\?\([^"]*\)"\?/\1/p' /etc/default/keyboard 2>/dev/null | head -1)
LINGUA=$(sed -n 's/^LANG=//p' /etc/default/locale 2>/dev/null | tr -d '"' | head -1)
{
  echo "# K1 — ambiente della sessione grafica (lingua e tastiera da questo Debian)"
  echo "XKB_DEFAULT_LAYOUT=${TASTIERA:-us}"
  echo "XDG_CURRENT_DESKTOP=labwc:wlroots"
  echo "MOZ_ENABLE_WAYLAND=1"
  echo "XCURSOR_THEME=Adwaita"
  echo "XCURSOR_SIZE=24"
  [ -n "$LINGUA" ] && echo "LANG=$LINGUA"
} | scrivi /etc/xdg/labwc/environment 644
metti "$FILE/foot.ini" /etc/xdg/foot/foot.ini 644
# Programmi predefiniti solo dentro la sessione K1 (le altre sessioni restano come sono)
metti "$FILE/mimeapps.list" /etc/xdg/labwc-mimeapps.list 644
metti "$FILE/k1-leggi.desktop" /usr/share/applications/k1-leggi.desktop 644

# ---------------------------------------------------------------- 4. Firefox (e, a richiesta, K1 Schede)
# Di serie: solo preferenze innocue (niente telemetria, meno memoria). Le firme delle
# estensioni restano obbligatorie, a meno di --schede.
dici "preparo Firefox"
if [ "$SCHEDE" = 1 ]; then cat "$FILE/firefox/k1.js"; else grep -v -e 'xpinstall.signatures' -e 'Estensione K1 Schede' "$FILE/firefox/k1.js"; fi \
  | scrivi /etc/firefox-esr/k1.js 644
python3 -c '
import json, sys
p = json.load(open(sys.argv[1]))
if sys.argv[2] != "1":
    p["policies"].pop("ExtensionSettings", None)
print(json.dumps(p, indent=2))
' "$FILE/firefox/policies.json" "$SCHEDE" | scrivi /usr/lib/firefox-esr/distribution/policies.json 644
XPI=/usr/lib/k1/k1-schede.xpi
PONTE=/usr/lib/mozilla/native-messaging-hosts/it.k1.schede.json
if [ "$SCHEDE" = 1 ]; then
  dici "aggiungo K1 Schede (estensione non firmata)"
  avviso "K1 Schede è installata: Firefox accetta estensioni senza firma. Installa solo estensioni di cui ti fidi."
  tocca "$XPI"
  if [ "$MODO" != prova ]; then
    install -d /usr/lib/k1
    python3 - "$GUSCIO/schede/estensione" "$XPI" <<'PY'
import json, sys, zipfile, pathlib
sorgente, xpi = pathlib.Path(sys.argv[1]), sys.argv[2]
m = json.loads((sorgente / "manifest.json").read_text())
m.pop("key", None)
m["background"] = {"scripts": ["sfondo.js"]}
m["browser_specific_settings"] = {"gecko": {"id": "k1-schede@k1.local", "strict_min_version": "128.0"}}
with zipfile.ZipFile(xpi, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("manifest.json", json.dumps(m, indent=2, ensure_ascii=False))
    for f in sorgente.iterdir():
        if f.name != "manifest.json":
            z.write(f, f.name)
PY
  fi
  scrivi "$PONTE" 644 <<J
{
  "name": "it.k1.schede",
  "description": "K1 Schede: ponte locale verso il Guscio",
  "path": "$DEST/guscio/schede/ponte.py",
  "type": "stdio",
  "allowed_extensions": ["k1-schede@k1.local"]
}
J
else
  # Rilancio senza --schede dopo un'installazione con: si tolgono (solo se le aveva messe K1).
  for f in "$XPI" "$PONTE"; do
    if gia_annotato "nuovo $f" && [ -e "$f" ]; then fai rm -f "$f"; fi
  done
fi

# ---------------------------------------------------------------- 5. protezioni di base
dici "protezioni di base: firewall e aggiornamenti di sicurezza"
altro_firewall=""
for s in ufw firewalld; do systemctl is-active -q "$s" 2>/dev/null && altro_firewall=$s; done
if [ -n "$altro_firewall" ]; then
  avviso "c'è già un firewall attivo ($altro_firewall): non lo tocco."
else
  ssh_aperto=""
  systemctl is-active -q ssh 2>/dev/null && ssh_aperto="    tcp dport 22 accept   # SSH era acceso: resta raggiungibile"
  scrivi /etc/nftables.conf 755 <<N
#!/usr/sbin/nft -f
# K1 — firewall di base: in entrata solo risposte e servizi locali.
flush ruleset
table inet k1 {
  chain entrata {
    type filter hook input priority 0; policy drop;
    iif lo accept
    ct state established,related accept
    ct state invalid drop
    meta l4proto { icmp, ipv6-icmp } accept
    udp dport 68 accept
    udp sport 547 udp dport 546 accept
$ssh_aperto
  }
  chain inoltro { type filter hook forward priority 0; policy drop; }
  chain uscita { type filter hook output priority 0; policy accept; }
}
N
  [ -n "$ssh_aperto" ] && avviso "SSH è acceso: nel firewall ho lasciato aperta la porta 22."
  if ! systemctl is-enabled -q nftables 2>/dev/null; then annota "servizio nftables"; fi
  fai systemctl enable nftables >/dev/null 2>&1 || true
  fai systemctl restart nftables
fi
scrivi /etc/apt/apt.conf.d/20auto-upgrades 644 <<'U'
// K1 — aggiornamenti di sicurezza automatici, ogni giorno
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
U

# ---------------------------------------------------------------- 6. controlli finali
if grep -rqsE "^[^#]*\b($UTENTE|ALL|%sudo)\b.*NOPASSWD" /etc/sudoers /etc/sudoers.d/; then
  avviso "sudo senza password è attivo per qualcuno (in /etc/sudoers o /etc/sudoers.d). Un agente AI con sudo libero può cambiare tutto il sistema: valuta di toglierlo."
fi

echo
dici "fatto."
echo "  • Esci e, nella schermata di accesso, scegli la sessione «labwc»: è K1."
echo "    (Senza schermata di accesso: dalla console scrivi  labwc )"
echo "  • Il Guscio parte da solo. Per gli agenti: installa la loro CLI dal sito ufficiale"
echo "    (Claude Code, Codex…), poi creali nella Squadra del Guscio."
echo "  • Per togliere K1:  sudo bash $0 --annulla"
for a in "${AVVISI[@]}"; do echo "  ⚠ $a"; done
