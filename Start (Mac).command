#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then echo "Animora Studio is not installed yet. Open 'Install (Mac).command' first."; read -r -p "Press Return to close."; exit 1; fi
# caffeinate keeps the Mac awake while the studio is open, so long renders finish
if command -v caffeinate >/dev/null; then exec caffeinate -i .venv/bin/python -m animora "$@"; fi
exec .venv/bin/python -m animora "$@"
