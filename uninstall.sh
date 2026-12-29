#!/bin/bash
# Disinstalla Debian Ug. Non cancella backup e non tocca altri programmi.
set -euo pipefail

remove_icons() {
  local dest_root="$1"
  local size
  for size in 16 24 32 48 64 128 256 512; do
    rm -f "$dest_root/share/icons/hicolor/${size}x${size}/apps/debian-ug.png"
  done
  rm -f "$dest_root/share/pixmaps/debian-ug.png"
}

if [ "$(id -u)" -eq 0 ]; then
  PREFIX="${PREFIX:-/usr/local}"
  rm -f "$PREFIX/bin/debian-ug"
  rm -rf "$PREFIX/lib/debian-ug"
  rm -f "$PREFIX/share/applications/debian-ug.desktop"
  rm -f "$PREFIX/lib/debian-ug/VERSION"
  remove_icons "$PREFIX"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$PREFIX/share/applications" >/dev/null 2>&1 || true
  fi
  echo "Debian Ug rimosso da $PREFIX"
else
  rm -f "$HOME/bin/debian-ug"
  rm -f "$HOME/bin/VERSION"
  rm -f "$HOME/.local/share/applications/debian-ug.desktop"
  rm -f "$HOME/Desktop/Debian-Ug.desktop"
  rm -rf "$HOME/.local/lib/debian-ug"
  remove_icons "$HOME/.local"
  # La copia live ~/bin/k16-taskmanager.py resta, salvo --purge-live
  if [ "${1:-}" = "--purge-live" ]; then
    rm -f "$HOME/bin/k16-taskmanager.py" "$HOME/bin/debian-ug.png" "$HOME/bin/VERSION"
    echo "Rimossa anche la copia live in $HOME/bin"
  else
    echo "Copia live $HOME/bin/k16-taskmanager.py lasciata al suo posto."
    echo "Per rimuoverla: ./uninstall.sh --purge-live"
  fi
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
  fi
  echo "Debian Ug disinstallato per l'utente $USER"
fi
