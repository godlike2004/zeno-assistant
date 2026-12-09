#!/usr/bin/env bash
# One-command launcher for macOS/Linux (ZENO is developed on Windows; some tools are Windows-only).
set -e
cd "$(dirname "$0")"

PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "Python 3.11+ not found."; exit 1; }

[ -x .venv/bin/python ] || { echo "Creating virtual environment in .venv ..."; "$PY" -m venv .venv; }

if ! cmp -s requirements.txt .venv/requirements.installed; then
  echo "First-time setup: installing dependencies into .venv (a few hundred MB; nothing outside this folder)."
  read -r -p "Install now? [Y/n] " ans
  case "${ans:-Y}" in [Nn]*) echo "Cancelled."; exit 1;; esac
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/requirements.installed
fi

[ -f .env ] || { cp .env.example .env; echo "Created .env (only needed for the claude provider)."; }

exec .venv/bin/python main.py "$@"
