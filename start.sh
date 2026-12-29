#!/usr/bin/env bash
# Run with preinstalled dependencies. Ollama is optional and managed separately.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -x backend/.venv/bin/python || ! -f frontend/node_modules/vite/bin/vite.js ]]; then
  echo 'Prepare dependencies first with (cd backend && uv sync --frozen) and (cd frontend && pnpm install --frozen-lockfile).' >&2
  exit 1
fi

backend/.venv/bin/python - <<'PY'
import socket
for port in (8000, 5173):
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Port {port} is already in use. Stop the existing server first.")
PY

(cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers) &
api=$!
cleanup() {
  kill "$api" ${web:+"$web"} 2>/dev/null || true
  wait || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

for attempt in {1..60}; do
  kill -0 "$api" || exit 1
  if curl --noproxy '*' -fs --max-time 3 http://127.0.0.1:8000/api/v1/health >/dev/null; then
    break
  fi
  if (( attempt == 60 )); then
    echo 'CareBook API did not become ready.' >&2
    exit 1
  fi
  sleep 0.5
done

(cd frontend && exec node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort) &
web=$!
wait -n "$api" "$web"
