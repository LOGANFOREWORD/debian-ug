#!/bin/bash
# Costruisce gli artefatti della release: .deb, tarball sorgente, install.sh, SHA256.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
VERSION="$(tr -d ' \r\n' < "$ROOT/VERSION")"
OUT="$ROOT/dist"
STAGE="$(mktemp -d /tmp/debian-ug-pack-XXXXXX)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$OUT"
"$ROOT/build-deb.sh"

mkdir -p "$STAGE/debian-ug"
cp -a "$ROOT/k16-taskmanager.py" "$ROOT/VERSION" "$ROOT/debian-ug.png" \
  "$ROOT/debian-ug.desktop" "$ROOT/install.sh" "$ROOT/uninstall.sh" \
  "$ROOT/build-deb.sh" "$ROOT/README.md" "$ROOT/CHANGELOG.md" \
  "$STAGE/debian-ug/"
mkdir -p "$STAGE/debian-ug/assets" "$STAGE/debian-ug/tools"
cp -a "$ROOT/assets/." "$STAGE/debian-ug/assets/"
cp -a "$ROOT/tools/." "$STAGE/debian-ug/tools/"
tar -C "$STAGE" -czf "$OUT/debian-ug-src.tar.gz" debian-ug
cp -f "$ROOT/install.sh" "$OUT/install.sh"
cp -f "$ROOT/uninstall.sh" "$OUT/uninstall.sh"

(
  cd "$OUT"
  sha256sum "debian-ug_${VERSION}_all.deb" debian-ug-src.tar.gz install.sh uninstall.sh > SHA256SUMS
)
echo "Artefatti in $OUT"
cat "$OUT/SHA256SUMS"
