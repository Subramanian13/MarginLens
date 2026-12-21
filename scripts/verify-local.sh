#!/usr/bin/env sh
set -eu

frontend_url=${FRONTEND_URL:-http://localhost:5173}
backend_url=${BACKEND_URL:-http://localhost:8000}

printf 'Backend health: '
curl --fail --silent --show-error --max-time 10 "$backend_url/health"
printf '\nDatabase readiness: '
curl --fail --silent --show-error --max-time 10 "$backend_url/ready"
printf '\n'

curl --fail --silent --show-error --max-time 10 "$frontend_url/" | grep '<title>MarginLens</title>' > /dev/null
headers=$(curl --fail --silent --show-error --max-time 10 -D - -o /dev/null \
  -H "Origin: $frontend_url" "$backend_url/health")
printf '%s\n' "$headers" | tr -d '\r' | grep -iFx "access-control-allow-origin: $frontend_url" > /dev/null
printf 'Frontend served and backend accepts its browser origin.\n'
