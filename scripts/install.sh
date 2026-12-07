#!/usr/bin/env bash
# Clip & Ship installer for macOS and Linux.
# Creates a private Python environment in backend/.venv and builds the interface (if Node.js is installed).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

say() { printf "\n\033[36m▸ %s\033[0m\n" "$1"; }
fail() { printf "\n\033[31m✗ %s\033[0m\n" "$1"; exit 1; }

say "Checking Python (3.10 or newer)"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then PY="$c"; break; fi
  done
fi
[ -n "$PY" ] || fail "Python 3.10+ not found. On a Mac: brew install python@3.12  (see docs/SETUP-macOS.md)"
echo "  using $($PY --version)"

say "Checking FFmpeg"
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  fail "FFmpeg not found. On a Mac: brew install ffmpeg   (see docs/SETUP-macOS.md)"
fi
echo "  $(ffmpeg -hide_banner -version | head -1)"

say "Creating the Python environment (backend/.venv)"
[ -d backend/.venv ] || "$PY" -m venv backend/.venv
backend/.venv/bin/python -m pip install --upgrade pip -q
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt -q

if command -v npm >/dev/null 2>&1; then
  say "Building the interface (frontend)"
  (cd frontend && npm install --no-fund --no-audit && npm run build)
elif [ -f frontend/dist/index.html ]; then
  say "Node.js not found. Using the interface that's already built (frontend/dist)."
else
  fail "Node.js is needed once to build the interface. On a Mac: brew install node"
fi

chmod +x scripts/*.sh scripts/*.command 2>/dev/null || true
say "Running the system check"
backend/.venv/bin/python scripts/check.py || true

printf "\n\033[32m✓ Installed.\033[0m Start Clip & Ship with:  scripts/start.sh  (or double-click scripts/start.command on a Mac)\n\n"
