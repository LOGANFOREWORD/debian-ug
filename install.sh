#!/bin/bash
# Installer Debian Ug per Debian 13 / Xfce.
# Uso:
#   ./install.sh                 installa o aggiorna per l'utente corrente
#   ./install.sh --system        installa o aggiorna per tutti (serve root)
#   ./install.sh --uninstall     disinstalla
#   curl .../install.sh | bash   scarica l'ultima release e installa
#
# Non chiede password. Se mancano i pacchetti GTK e non si e' root,
# stampa il comando apt e si ferma.
set -euo pipefail

APP_NAME="Debian Ug"
GITHUB_REPO="LOGANFOREWORD/debian-ug"
GITHUB_LATEST="https://github.com/${GITHUB_REPO}/releases/latest/download"
MODE="user"
ACTION="install"
KEEP_DESKTOP=0
PURGE_LIVE=0

usage() {
  cat <<'EOF'
Debian Ug - installer

  ./install.sh                 Installa o aggiorna per l'utente corrente
  ./install.sh --system        Installa o aggiorna in /usr (da root)
  ./install.sh --uninstall     Rimuove l'installazione utente
  ./install.sh --system --uninstall
  ./install.sh --desktop       Crea anche un launcher sul Desktop
  ./install.sh --purge-live    In disinstallazione toglie anche ~/bin

Installazione in un comando, sul K16:
  curl -fsSL https://github.com/LOGANFOREWORD/debian-ug/releases/latest/download/install.sh | bash
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --system) MODE="system" ;;
    --user) MODE="user" ;;
    --uninstall|--remove) ACTION="uninstall" ;;
    --desktop) KEEP_DESKTOP=1 ;;
    --purge-live) PURGE_LIVE=1 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Opzione sconosciuta: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

need_cmd() { command -v "$1" >/dev/null 2>&1; }

script_dir() {
  local src="${BASH_SOURCE[0]:-}"
  if [ -n "$src" ] && [ -f "$src" ]; then
    (cd "$(dirname "$src")" && pwd)
    return
  fi
  pwd
}

have_gtk() {
  python3 - <<'PY' >/dev/null 2>&1
import gi
gi.require_version("Gtk", "3.0")
gi.require_foreign("cairo")
from gi.repository import Gtk
import cairo
PY
}

install_deps() {
  if have_gtk && need_cmd python3; then
    return 0
  fi
  if [ "$(id -u)" -eq 0 ]; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-cairo
    return 0
  fi
  echo "Mancano i pacchetti GTK. Installali e rilancia:"
  echo "  sudo apt update"
  echo "  sudo apt install python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-cairo"
  exit 1
}

download_release() {
  local dest="$1"
  mkdir -p "$dest"
  local tar_url="${GITHUB_LATEST}/debian-ug-src.tar.gz"
  echo "Scarico ${tar_url}" >&2
  if need_cmd curl; then
    curl -fsSL "$tar_url" -o "$dest/debian-ug-src.tar.gz"
  elif need_cmd wget; then
    wget -qO "$dest/debian-ug-src.tar.gz" "$tar_url"
  else
    echo "Serve curl oppure wget per scaricare la release." >&2
    exit 1
  fi
  tar -xzf "$dest/debian-ug-src.tar.gz" -C "$dest"
  if [ -f "$dest/debian-ug/k16-taskmanager.py" ]; then
    echo "$dest/debian-ug"
  elif [ -f "$dest/k16-taskmanager.py" ]; then
    echo "$dest"
  else
    echo "Archivio release incompleto." >&2
    exit 1
  fi
}

resolve_source() {
  local here
  here="$(script_dir)"
  if [ -f "$here/k16-taskmanager.py" ] && [ -f "$here/VERSION" ]; then
    echo "$here"
    return
  fi
  local tmp
  tmp="$(mktemp -d /tmp/debian-ug-install-XXXXXX)"
  CLEANUP_DIR="$tmp"
  download_release "$tmp"
}

read_version() {
  local root="$1"
  if [ -f "$root/VERSION" ]; then
    tr -d ' \r\n' < "$root/VERSION"
  else
    echo "1.3.3"
  fi
}

install_icons() {
  local dest_root="$1"
  local src_root="$2"
  local size src dir
  for size in 16 24 32 48 64 128 256 512; do
    src="$src_root/assets/debian-ug-${size}.png"
    dir="$dest_root/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$dir"
    if [ -f "$src" ]; then
      cp -f "$src" "$dir/debian-ug.png"
    elif [ -f "$src_root/debian-ug.png" ]; then
      cp -f "$src_root/debian-ug.png" "$dir/debian-ug.png"
    fi
  done
  mkdir -p "$dest_root/share/pixmaps"
  if [ -f "$src_root/assets/debian-ug-256.png" ]; then
    cp -f "$src_root/assets/debian-ug-256.png" "$dest_root/share/pixmaps/debian-ug.png"
  elif [ -f "$src_root/debian-ug.png" ]; then
    cp -f "$src_root/debian-ug.png" "$dest_root/share/pixmaps/debian-ug.png"
  fi
}

write_desktop() {
  local dest="$1"
  local exec_path="$2"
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
Icon=debian-ug
Terminal=false
Categories=System;Monitor;
Keywords=taskmanager;cpu;ram;gpu;vram;gtt;dischi;processi;
StartupNotify=true
StartupWMClass=debian-ug
DBusActivatable=false
EOF
  chmod 0644 "$dest"
}

ensure_hicolor_index() {
  local icons="$1"
  mkdir -p "$icons"
  if [ ! -f "$icons/index.theme" ]; then
    cat > "$icons/index.theme" <<'EOF'
[Icon Theme]
Name=Hicolor
Comment=Fallback icon theme
Hidden=true
Directories=16x16/apps,24x24/apps,32x32/apps,48x48/apps,64x64/apps,128x128/apps,256x256/apps,512x512/apps

[16x16/apps]
Size=16
Context=Applications
Type=Fixed

[24x24/apps]
Size=24
Context=Applications
Type=Fixed

[32x32/apps]
Size=32
Context=Applications
Type=Fixed

[48x48/apps]
Size=48
Context=Applications
Type=Fixed

[64x64/apps]
Size=64
Context=Applications
Type=Fixed

[128x128/apps]
Size=128
Context=Applications
Type=Fixed

[256x256/apps]
Size=256
Context=Applications
Type=Fixed

[512x512/apps]
Size=512
Context=Applications
Type=Fixed
EOF
  fi
}

refresh_desktop() {
  local apps="$1"
  local icons="$2"
  if need_cmd update-desktop-database; then
    update-desktop-database "$apps" >/dev/null 2>&1 || true
  fi
  ensure_hicolor_index "$icons"
  # Toglie la cache vecchia prima di ricostruirla, altrimenti il menu
  # puo' continuare a mostrare l'icona della versione precedente.
  rm -f "$icons/icon-theme.cache"
  if need_cmd gtk-update-icon-cache; then
    gtk-update-icon-cache -f -t "$icons" >/dev/null 2>&1 \
      || gtk-update-icon-cache -f "$icons" >/dev/null 2>&1 \
      || true
  fi
  touch "$icons" >/dev/null 2>&1 || true
}

copy_app_files() {
  local src="$1"
  local dest="$2"
  local version="$3"
  mkdir -p "$dest"
  cp -f "$src/k16-taskmanager.py" "$dest/k16-taskmanager.py"
  chmod 0755 "$dest/k16-taskmanager.py"
  printf '%s\n' "$version" > "$dest/VERSION"
  chmod 0644 "$dest/VERSION"
  if [ -f "$src/assets/debian-ug-256.png" ]; then
    cp -f "$src/assets/debian-ug-256.png" "$dest/debian-ug.png"
  elif [ -f "$src/debian-ug.png" ]; then
    cp -f "$src/debian-ug.png" "$dest/debian-ug.png"
  fi
  if [ -f "$src/install.sh" ]; then
    cp -f "$src/install.sh" "$dest/install.sh"
    chmod 0755 "$dest/install.sh"
  fi
  if [ -f "$src/uninstall.sh" ]; then
    cp -f "$src/uninstall.sh" "$dest/uninstall.sh"
    chmod 0755 "$dest/uninstall.sh"
  fi
}

write_wrapper() {
  local dest="$1"
  local py_path="$2"
  mkdir -p "$(dirname "$dest")"
  cat > "$dest" <<EOF
#!/bin/sh
exec python3 "$py_path" "\$@"
EOF
  chmod 0755 "$dest"
}

remove_icons() {
  local dest_root="$1"
  local size
  for size in 16 24 32 48 64 128 256 512; do
    rm -f "$dest_root/share/icons/hicolor/${size}x${size}/apps/debian-ug.png"
  done
  rm -f "$dest_root/share/pixmaps/debian-ug.png"
}

uninstall_user() {
  rm -f "$HOME/.local/bin/debian-ug"
  rm -f "$HOME/.local/share/applications/debian-ug.desktop"
  rm -f "$HOME/Desktop/Debian-Ug.desktop"
  rm -f "$HOME/.local/share/debian-ug.desktop"
  rm -rf "$HOME/.local/lib/debian-ug"
  remove_icons "$HOME/.local"
  if [ "$PURGE_LIVE" -eq 1 ]; then
    rm -f "$HOME/bin/debian-ug" "$HOME/bin/k16-taskmanager.py" "$HOME/bin/debian-ug.png" "$HOME/bin/VERSION"
  else
    # Aggiorna il wrapper legacy solo se punta ancora a Debian Ug.
    if [ -f "$HOME/bin/debian-ug" ] && grep -q "k16-taskmanager.py" "$HOME/bin/debian-ug" 2>/dev/null; then
      rm -f "$HOME/bin/debian-ug"
    fi
    rm -f "$HOME/bin/VERSION"
  fi
  refresh_desktop "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor"
  echo "Debian Ug disinstallato per l'utente ${USER:-utente}."
  if [ "$PURGE_LIVE" -eq 0 ] && [ -f "$HOME/bin/k16-taskmanager.py" ]; then
    echo "Copia legacy $HOME/bin/k16-taskmanager.py lasciata. Per toglierla: ./install.sh --uninstall --purge-live"
  fi
}

uninstall_system() {
  if [ "$(id -u)" -ne 0 ]; then
    echo "La disinstallazione di sistema richiede root: sudo ./install.sh --system --uninstall" >&2
    exit 1
  fi
  rm -f /usr/bin/debian-ug /usr/local/bin/debian-ug
  rm -rf /usr/lib/debian-ug /usr/local/lib/debian-ug
  rm -f /usr/share/applications/debian-ug.desktop /usr/local/share/applications/debian-ug.desktop
  remove_icons /usr
  remove_icons /usr/local
  refresh_desktop /usr/share/applications /usr/share/icons/hicolor
  echo "Debian Ug rimosso dall'installazione di sistema."
}

install_user() {
  local src="$1"
  local version="$2"
  local prefix="$HOME/.local"
  local libdir="$prefix/lib/debian-ug"
  mkdir -p "$prefix/bin" "$libdir" "$HOME/bin"

  local stamp backup
  stamp="$(date +%Y%m%d-%H%M%S)"
  backup="$HOME/.local/share/debian-ug/backup-$stamp"
  mkdir -p "$backup"
  [ -f "$libdir/k16-taskmanager.py" ] && cp -a "$libdir/k16-taskmanager.py" "$backup/" || true
  [ -f "$HOME/bin/k16-taskmanager.py" ] && cp -a "$HOME/bin/k16-taskmanager.py" "$backup/" || true
  [ -f "$prefix/share/applications/debian-ug.desktop" ] && cp -a "$prefix/share/applications/debian-ug.desktop" "$backup/" || true

  copy_app_files "$src" "$libdir" "$version"
  install_icons "$prefix" "$src"
  write_wrapper "$prefix/bin/debian-ug" "$libdir/k16-taskmanager.py"
  # Compatibilita' con le installazioni 1.2 che usavano ~/bin.
  cp -f "$libdir/k16-taskmanager.py" "$HOME/bin/k16-taskmanager.py"
  chmod 0755 "$HOME/bin/k16-taskmanager.py"
  printf '%s\n' "$version" > "$HOME/bin/VERSION"
  if [ -f "$libdir/debian-ug.png" ]; then
    cp -f "$libdir/debian-ug.png" "$HOME/bin/debian-ug.png"
  fi
  write_wrapper "$HOME/bin/debian-ug" "$libdir/k16-taskmanager.py"
  write_desktop "$prefix/share/applications/debian-ug.desktop" "$prefix/bin/debian-ug"
  if [ "$KEEP_DESKTOP" -eq 1 ] && [ -d "$HOME/Desktop" ]; then
    write_desktop "$HOME/Desktop/Debian-Ug.desktop" "$prefix/bin/debian-ug"
    chmod 0755 "$HOME/Desktop/Debian-Ug.desktop"
  fi
  refresh_desktop "$prefix/share/applications" "$prefix/share/icons/hicolor"

  echo "Debian Ug $version installato per l'utente ${USER:-utente}."
  echo "Backup: $backup"
  echo "Avvio: $prefix/bin/debian-ug"
  echo "Menu: Applicazioni -> Sistema -> Debian Ug"
  case ":$PATH:" in
    *":$prefix/bin:"*) ;;
    *) echo "Se il comando debian-ug non si trova, aggiungi $prefix/bin al PATH oppure usa $prefix/bin/debian-ug" ;;
  esac
}

install_system() {
  local src="$1"
  local version="$2"
  if [ "$(id -u)" -ne 0 ]; then
    echo "L'installazione di sistema richiede root: sudo ./install.sh --system" >&2
    echo "Senza root usa: ./install.sh" >&2
    exit 1
  fi
  local prefix="/usr"
  local libdir="$prefix/lib/debian-ug"
  copy_app_files "$src" "$libdir" "$version"
  install_icons "$prefix" "$src"
  write_wrapper "$prefix/bin/debian-ug" "$libdir/k16-taskmanager.py"
  write_desktop "$prefix/share/applications/debian-ug.desktop" "debian-ug"
  refresh_desktop "$prefix/share/applications" "$prefix/share/icons/hicolor"
  echo "Debian Ug $version installato in $prefix"
  echo "Avvio: debian-ug"
}

CLEANUP_DIR=""
cleanup() {
  if [ -n "$CLEANUP_DIR" ] && [ -d "$CLEANUP_DIR" ]; then
    rm -rf "$CLEANUP_DIR"
  fi
}
trap cleanup EXIT

if [ "$ACTION" = "uninstall" ]; then
  if [ "$MODE" = "system" ]; then
    uninstall_system
  else
    uninstall_user
  fi
  exit 0
fi

install_deps
SRC="$(resolve_source)"
VER="$(read_version "$SRC")"
if [ ! -f "$SRC/k16-taskmanager.py" ]; then
  echo "Manca k16-taskmanager.py in $SRC" >&2
  exit 1
fi

if [ "$MODE" = "system" ]; then
  install_system "$SRC" "$VER"
else
  if [ "$(id -u)" -eq 0 ] && [ "${DEBIAN_UG_ALLOW_ROOT_USER_INSTALL:-}" != "1" ]; then
    echo "Sei root. Per l'installazione di sistema: $0 --system" >&2
    echo "Per forzare una copia nella home di root: DEBIAN_UG_ALLOW_ROOT_USER_INSTALL=1 $0" >&2
    exit 1
  fi
  install_user "$SRC" "$VER"
fi
