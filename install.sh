#!/bin/bash
# Installa Debian Ug su Debian/Linux.
# Senza root: installazione utente in ~/.local e ~/bin.
# Come root: installazione di sistema in /usr/local.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP_PY="$ROOT/k16-taskmanager.py"
ICON_PNG="$ROOT/debian-ug.png"
DESKTOP_SRC="$ROOT/debian-ug.desktop"
VERSION_FILE="$ROOT/VERSION"
APP_VERSION="1.2.0"
if [ -f "$VERSION_FILE" ]; then
  APP_VERSION="$(tr -d ' \r\n' < "$VERSION_FILE")"
fi

if [ ! -f "$APP_PY" ]; then
  echo "Manca k16-taskmanager.py nella cartella $ROOT" >&2
  exit 1
fi

need_cmd() {
  command -v "$1" >/dev/null 2>&1
}

install_deps() {
  if [ "$(id -u)" -eq 0 ]; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y python3 python3-gi gir1.2-gtk-3.0 python3-cairo
  elif need_cmd sudo && sudo -n true 2>/dev/null; then
    sudo apt-get update
    sudo apt-get install -y python3 python3-gi gir1.2-gtk-3.0 python3-cairo
  else
    echo "Dipendenze da installare con:"
    echo "  sudo apt install python3 python3-gi gir1.2-gtk-3.0 python3-cairo"
    if ! python3 -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" 2>/dev/null; then
      echo "GTK 3 / PyGObject non disponibili. Installa i pacchetti e rilancia install.sh." >&2
      exit 1
    fi
  fi
}

install_icons() {
  local dest_root="$1"
  local size
  for size in 16 24 32 48 64 128 256 512; do
    local src="$ROOT/assets/debian-ug-${size}.png"
    local dir="$dest_root/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$dir"
    if [ -f "$src" ]; then
      cp -f "$src" "$dir/debian-ug.png"
    elif [ -f "$ICON_PNG" ]; then
      cp -f "$ICON_PNG" "$dir/debian-ug.png"
    fi
  done
  mkdir -p "$dest_root/share/pixmaps"
  if [ -f "$ROOT/assets/debian-ug-256.png" ]; then
    cp -f "$ROOT/assets/debian-ug-256.png" "$dest_root/share/pixmaps/debian-ug.png"
  elif [ -f "$ICON_PNG" ]; then
    cp -f "$ICON_PNG" "$dest_root/share/pixmaps/debian-ug.png"
  fi
}

write_desktop() {
  local dest="$1"
  local exec_path="$2"
  local icon_name="$3"
  mkdir -p "$(dirname "$dest")"
  cat > "$dest" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Debian Ug
Name[it]=Debian Ug
GenericName=Monitor di sistema
GenericName[it]=Monitor di sistema
Comment=Monitor prestazioni leggero: CPU, RAM, GPU, VRAM, GTT, dischi e processi
Comment[it]=Monitor prestazioni leggero: CPU, RAM, GPU, VRAM, GTT, dischi e processi
Exec=$exec_path
Icon=$icon_name
Terminal=false
Categories=System;Monitor;
Keywords=taskmanager;cpu;ram;gpu;vram;gtt;dischi;processi;
StartupNotify=true
StartupWMClass=debian-ug
EOF
  chmod 0644 "$dest"
}

install_deps

if [ "$(id -u)" -eq 0 ]; then
  PREFIX="${PREFIX:-/usr/local}"
  install_icons "$PREFIX"
  mkdir -p "$PREFIX/lib/debian-ug" "$PREFIX/bin"
  cp -f "$APP_PY" "$PREFIX/lib/debian-ug/k16-taskmanager.py"
  chmod 0755 "$PREFIX/lib/debian-ug/k16-taskmanager.py"
  printf '%s\n' "$APP_VERSION" > "$PREFIX/lib/debian-ug/VERSION"
  if [ -f "$ICON_PNG" ]; then
    cp -f "$ICON_PNG" "$PREFIX/lib/debian-ug/debian-ug.png"
  fi
  if [ -f "$ROOT/install.sh" ]; then
    cp -f "$ROOT/install.sh" "$PREFIX/lib/debian-ug/install.sh"
    chmod 0755 "$PREFIX/lib/debian-ug/install.sh"
  fi
  cat > "$PREFIX/bin/debian-ug" <<EOF
#!/bin/sh
exec python3 "$PREFIX/lib/debian-ug/k16-taskmanager.py" "\$@"
EOF
  chmod 0755 "$PREFIX/bin/debian-ug"
  write_desktop "$PREFIX/share/applications/debian-ug.desktop" "$PREFIX/bin/debian-ug" "debian-ug"
  if need_cmd update-desktop-database; then
    update-desktop-database "$PREFIX/share/applications" >/dev/null 2>&1 || true
  fi
  if need_cmd gtk-update-icon-cache; then
    gtk-update-icon-cache -f "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true
  fi
  echo "Debian Ug $APP_VERSION installato in $PREFIX"
  echo "Avvio: debian-ug"
  echo "Aggiornamenti: scheda Info, oppure https://github.com/LOGANFOREWORD/debian-ug"
else
  PREFIX="${PREFIX:-$HOME/.local}"
  mkdir -p "$HOME/bin" "$PREFIX"
  # Backup non distruttivo della copia live, se presente.
  STAMP="$(date +%Y%m%d-%H%M%S)"
  BK="$HOME/.local/share/debian-ug/backup-$STAMP"
  mkdir -p "$BK"
  [ -f "$HOME/bin/k16-taskmanager.py" ] && cp -a "$HOME/bin/k16-taskmanager.py" "$BK/"
  [ -f "$HOME/bin/debian-ug.png" ] && cp -a "$HOME/bin/debian-ug.png" "$BK/"
  [ -f "$HOME/bin/VERSION" ] && cp -a "$HOME/bin/VERSION" "$BK/"
  [ -f "$HOME/.local/share/applications/debian-ug.desktop" ] && cp -a "$HOME/.local/share/applications/debian-ug.desktop" "$BK/"

  install_icons "$PREFIX"
  mkdir -p "$PREFIX/lib/debian-ug"
  cp -f "$APP_PY" "$PREFIX/lib/debian-ug/k16-taskmanager.py"
  chmod 0755 "$PREFIX/lib/debian-ug/k16-taskmanager.py"
  cp -f "$APP_PY" "$HOME/bin/k16-taskmanager.py"
  chmod 0755 "$HOME/bin/k16-taskmanager.py"
  printf '%s\n' "$APP_VERSION" > "$PREFIX/lib/debian-ug/VERSION"
  printf '%s\n' "$APP_VERSION" > "$HOME/bin/VERSION"
  if [ -f "$ROOT/install.sh" ]; then
    cp -f "$ROOT/install.sh" "$PREFIX/lib/debian-ug/install.sh"
    chmod 0755 "$PREFIX/lib/debian-ug/install.sh"
  fi
  if [ -f "$ICON_PNG" ]; then
    cp -f "$ICON_PNG" "$PREFIX/lib/debian-ug/debian-ug.png"
    cp -f "$ICON_PNG" "$HOME/bin/debian-ug.png"
  elif [ -f "$ROOT/assets/debian-ug-256.png" ]; then
    cp -f "$ROOT/assets/debian-ug-256.png" "$HOME/bin/debian-ug.png"
  fi
  cat > "$HOME/bin/debian-ug" <<EOF
#!/bin/sh
exec python3 "$HOME/bin/k16-taskmanager.py" "\$@"
EOF
  chmod 0755 "$HOME/bin/debian-ug"
  write_desktop "$HOME/.local/share/applications/debian-ug.desktop" "$HOME/bin/debian-ug" "debian-ug"
  if [ -d "$HOME/Desktop" ]; then
    write_desktop "$HOME/Desktop/Debian-Ug.desktop" "$HOME/bin/debian-ug" "debian-ug"
    chmod 0755 "$HOME/Desktop/Debian-Ug.desktop"
  fi
  if need_cmd update-desktop-database; then
    update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
  fi
  if need_cmd gtk-update-icon-cache; then
    gtk-update-icon-cache -f "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
  fi
  echo "Debian Ug $APP_VERSION installato per l'utente $USER"
  echo "Backup: $BK"
  echo "Avvio: $HOME/bin/debian-ug"
  echo "Menu: Applicazioni -> Sistema -> Debian Ug"
  echo "Aggiornamenti: scheda Info, repository https://github.com/LOGANFOREWORD/debian-ug"
fi
