#!/usr/bin/env bash
# One-command pipeline: ./run.sh "What if Mumbai went underwater?"
set -e
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt
[ -f .env ] && set -a && . ./.env && set +a
python3 pipeline.py "${1:-What if Mumbai went underwater?}"
