#!/usr/bin/env bash
# Starts Clip & Ship on http://127.0.0.1:8765 and opens your browser.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ ! -x "$ROOT/backend/.venv/bin/python" ]; then
  echo "Clip & Ship isn't installed yet. Run scripts/install.sh first."; exit 1
fi
cd "$ROOT/backend"
exec ./.venv/bin/python -m clipship "$@"
