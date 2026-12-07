#!/usr/bin/env bash
# Development mode: backend with auto-reload-free server + Vite dev server with hot reload.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export CLIPSHIP_TOKEN="${CLIPSHIP_TOKEN:-dev-$(date +%s)}"
(cd "$ROOT/backend" && ./.venv/bin/python -m clipship --dev) &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT
cd "$ROOT/frontend" && npm run dev
