#!/bin/bash
# K1 Schede — registra il ponte presso Chrome (solo per questo utente).
# Annullare: rm ~/.config/google-chrome/NativeMessagingHosts/it.k1.schede.json
set -e
QUI="$(cd "$(dirname "$0")" && pwd)"
ID="deonhnablfceeonboncjohenodjabnkn"   # fisso: viene dalla "key" del manifest
mkdir -p ~/.config/google-chrome/NativeMessagingHosts
cat > ~/.config/google-chrome/NativeMessagingHosts/it.k1.schede.json <<JSON
{
  "name": "it.k1.schede",
  "description": "K1 Schede: ponte locale verso il Guscio",
  "path": "$QUI/ponte.py",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://$ID/"]
}
JSON
echo "Ponte registrato. Estensione da caricare: $QUI/estensione"
