#!/usr/bin/env bash
set -eu

cd "$(dirname "$0")/.."
repo="$PWD"
frontend="${SMOKE_FRONTEND_DIR:-$repo/frontend}"
python_bin="${PYTHON_BIN:-python}"
if [[ "$python_bin" != */* ]]; then
    python_bin="$(command -v "$python_bin")"
elif [[ "$python_bin" != /* ]]; then
    python_bin="$repo/$python_bin"
fi
log_dir=$(mktemp -d)
export AUTH_ALLOW_ANONYMOUS_FALLBACK=false EMAIL_VERIFICATION_ENFORCED=false MAIL_SEND_ENABLED=false
export NEXT_TELEMETRY_DISABLED=1

# Refuse to register test accounts on an existing service.
"$python_bin" - <<'PY'
import socket

for port in (38100, 38101):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise SystemExit(f"Smoke test port {port} is unavailable") from exc
PY

(cd backend && exec "$python_bin" -m uvicorn app.main:app --host 127.0.0.1 --port 38100) > "$log_dir/api" 2>&1 &
api_pid=$!
(cd backend && exec "$python_bin" -m celery -A app.tasks:celery_app worker --concurrency=1 --loglevel=INFO) > "$log_dir/worker" 2>&1 &
worker_pid=$!
(cd backend && exec "$python_bin" -m celery -A app.tasks:celery_app beat --schedule="$log_dir/celerybeat") > "$log_dir/beat" 2>&1 &
beat_pid=$!
(cd "$frontend" && exec node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 38101) > "$log_dir/web" 2>&1 &
web_pid=$!
trap 'kill "$api_pid" "$worker_pid" "$beat_pid" "$web_pid" 2>/dev/null || true' EXIT
"$python_bin" scripts/full_stack_smoke.py || { tail -n 45 "$log_dir"/api "$log_dir"/worker "$log_dir"/beat "$log_dir"/web; exit 1; }
