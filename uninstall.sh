#!/bin/bash
# Disinstalla Debian Ug. Richiama install.sh, cosi' i percorsi restano allineati.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
if [ "$(id -u)" -eq 0 ]; then
  exec "$ROOT/install.sh" --system --uninstall "$@"
fi
exec "$ROOT/install.sh" --uninstall "$@"
