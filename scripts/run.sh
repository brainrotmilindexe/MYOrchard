#!/usr/bin/env bash
# One-command local start for MYOrchard.
#
#   ./scripts/run.sh          # http://localhost:3000
#   PORT=8080 ./scripts/run.sh
#
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${PORT:-3000}"

if [ ! -x .venv/bin/python ]; then
  echo "Creating Python virtual environment…"
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip >/dev/null
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -f frontend/dist/index.html ]; then
  if [ -d frontend/node_modules ]; then
    echo "Building the frontend…"
    (cd frontend && npm run build)
  else
    echo "Frontend dependencies are missing. Run:"
    echo "  cd frontend && npm install && npm run build"
    echo "The API will still start, but the web interface will not be served."
  fi
fi

echo "MYOrchard → http://localhost:${PORT}"
exec .venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "$PORT"
