#!/bin/bash
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] && .venv/bin/python -m animora --stop
