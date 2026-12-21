#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
compose=(docker compose)
if [[ "${1:-}" == "--ai" ]]; then
    compose+=(-f compose.yaml)
    if [[ -f compose.override.yaml ]]; then
        compose+=(-f compose.override.yaml)
    fi
    compose+=(-f compose.ai.yaml)
    shift
fi
compose+=("$@")
"${compose[@]}" up --build --wait
"${compose[@]}" exec -T backend .venv/bin/alembic upgrade head
"${compose[@]}" exec -T backend .venv/bin/python -m app.financial.cli generate --seed 620 > data/synthetic.json
"${compose[@]}" exec -T backend .venv/bin/python -m app.financial.cli validate - < data/synthetic.json
"${compose[@]}" exec -T backend .venv/bin/python -m app.financial.cli seed - < data/synthetic.json
"${compose[@]}" exec -T backend .venv/bin/python -m app.financial.cli seed-meridian
./scripts/verify-local.sh
