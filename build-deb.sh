#!/bin/bash
# Costruisce debian-ug_<versione>_all.deb
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
if [ -z "${VERSION:-}" ] && [ -f "$ROOT/VERSION" ]; then
  VERSION="$(tr -d ' \r\n' < "$ROOT/VERSION")"
fi
VERSION="${VERSION:-1.3.3}"
PKG="debian-ug_${VERSION}_all"
STAGE="${TMPDIR:-/tmp}/debian-ug-deb-build"
OUT="$ROOT/dist"

rm -rf "$STAGE"
mkdir -p "$STAGE/$PKG/DEBIAN" \
  "$STAGE/$PKG/usr/bin" \
  "$STAGE/$PKG/usr/lib/debian-ug" \
  "$STAGE/$PKG/usr/share/applications" \
  "$STAGE/$PKG/usr/share/pixmaps" \
  "$STAGE/$PKG/usr/share/doc/debian-ug" \
  "$OUT"

install -m 0755 "$ROOT/k16-taskmanager.py" "$STAGE/$PKG/usr/lib/debian-ug/k16-taskmanager.py"
printf '%s\n' "$VERSION" > "$STAGE/$PKG/usr/lib/debian-ug/VERSION"
chmod 0644 "$STAGE/$PKG/usr/lib/debian-ug/VERSION"
if [ -f "$ROOT/debian-ug.png" ]; then
  install -m 0644 "$ROOT/debian-ug.png" "$STAGE/$PKG/usr/lib/debian-ug/debian-ug.png"
fi
if [ -f "$ROOT/install.sh" ]; then
  install -m 0755 "$ROOT/install.sh" "$STAGE/$PKG/usr/lib/debian-ug/install.sh"
fi
if [ -f "$ROOT/uninstall.sh" ]; then
  install -m 0755 "$ROOT/uninstall.sh" "$STAGE/$PKG/usr/lib/debian-ug/uninstall.sh"
fi

for size in 16 24 32 48 64 128 256 512; do
  src="$ROOT/assets/debian-ug-${size}.png"
  dir="$STAGE/$PKG/usr/share/icons/hicolor/${size}x${size}/apps"
  mkdir -p "$dir"
  if [ -f "$src" ]; then
    install -m 0644 "$src" "$dir/debian-ug.png"
  fi
done
if [ -f "$ROOT/assets/debian-ug-256.png" ]; then
  install -m 0644 "$ROOT/assets/debian-ug-256.png" "$STAGE/$PKG/usr/share/pixmaps/debian-ug.png"
elif [ -f "$ROOT/debian-ug.png" ]; then
  install -m 0644 "$ROOT/debian-ug.png" "$STAGE/$PKG/usr/share/pixmaps/debian-ug.png"
fi

cat > "$STAGE/$PKG/usr/bin/debian-ug" <<'EOF'
#!/bin/sh
exec python3 /usr/lib/debian-ug/k16-taskmanager.py "$@"
EOF
chmod 0755 "$STAGE/$PKG/usr/bin/debian-ug"

cat > "$STAGE/$PKG/usr/share/applications/debian-ug.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Debian Ug
Name[it]=Debian Ug
GenericName=Monitor di sistema
GenericName[it]=Monitor di sistema
Comment=Monitor prestazioni leggero: CPU, RAM, GPU, VRAM, GTT, dischi e processi
Comment[it]=Monitor prestazioni leggero: CPU, RAM, GPU, VRAM, GTT, dischi e processi
Exec=debian-ug
Icon=debian-ug
Terminal=false
Categories=System;Monitor;
Keywords=taskmanager;cpu;ram;gpu;vram;gtt;dischi;processi;
StartupNotify=true
StartupWMClass=debian-ug
DBusActivatable=false
EOF

install -m 0644 "$ROOT/README.md" "$STAGE/$PKG/usr/share/doc/debian-ug/README.md"
cat > "$STAGE/$PKG/usr/share/doc/debian-ug/copyright" <<'EOF'
Debian Ug
Copyright 2026 Logan
Icona e codice originali di questo progetto.
EOF

cat > "$STAGE/$PKG/DEBIAN/control" <<EOF
Package: debian-ug
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, python3-cairo
Maintainer: Logan <logan@localhost>
Description: Task manager leggero per Debian
 Monitor di CPU, RAM, GPU, VRAM, GTT, dischi e processi.
 Un solo file Python, GTK 3, lettura diretta di /proc e /sys.
 Scheda Info con versione e aggiornamenti da GitHub.
EOF

cat > "$STAGE/$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  rm -f /usr/share/icons/hicolor/icon-theme.cache
  gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 \
    || gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null 2>&1 \
    || true
fi
exit 0
EOF
chmod 0755 "$STAGE/$PKG/DEBIAN/postinst"

cat > "$STAGE/$PKG/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  rm -f /usr/share/icons/hicolor/icon-theme.cache
  gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 \
    || gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null 2>&1 \
    || true
fi
exit 0
EOF
chmod 0755 "$STAGE/$PKG/DEBIAN/postrm"

if dpkg-deb --help 2>/dev/null | grep -q -- '--root-owner-group'; then
  dpkg-deb --root-owner-group --build "$STAGE/$PKG" "$OUT/$PKG.deb"
else
  dpkg-deb --build "$STAGE/$PKG" "$OUT/$PKG.deb"
fi
echo "Creato $OUT/$PKG.deb"
dpkg-deb -I "$OUT/$PKG.deb"
