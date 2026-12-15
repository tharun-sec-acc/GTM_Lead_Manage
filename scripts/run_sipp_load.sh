#!/usr/bin/env bash
# Reproducible SIPp load tests for controlled internal infrastructure only.
#
# Requirements: sipp binary in PATH, python3, an internal SIPp UAS or Asterisk
# target reachable on a private/loopback address.
#
# Usage:
#   TARGET_HOST=127.0.0.1 TARGET_PORT=5070 scripts/run_sipp_load.sh
#
# Environment:
#   TARGET_HOST        SIP target (must be loopback or private; refuses public IPs)
#   TARGET_PORT        SIP target port (default 5070 for SIPp UAS, 5060 for Asterisk)
#   DESTINATION        Request URI user / extension (default 1001)
#   CONCURRENCY_LIST   Space separated calls (default "5 10 25 50 100")
#   CALL_DURATION_MS   Pause after answer in ms (default 3000)
#   MEDIA              "1" to add -rtp_echo (requires UAS -rtp_echo or echo app)
#   OUT_DIR            Output folder (default /tmp/sipp-results)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TARGET_HOST="${TARGET_HOST:-127.0.0.1}"
TARGET_PORT="${TARGET_PORT:-5070}"
DESTINATION="${DESTINATION:-1001}"
REGISTER_USER="${REGISTER_USER:-2001}"
CONCURRENCY_LIST="${CONCURRENCY_LIST:-5 10 25 50 100}"
CALL_DURATION_MS="${CALL_DURATION_MS:-3000}"
MEDIA="${MEDIA:-0}"
OUT_DIR="${OUT_DIR:-/tmp/sipp-results}"
CALLS_PER_CONCURRENCY="${CALLS_PER_CONCURRENCY:-10}"
RATE="${RATE:-}"
SERVER_SCENARIO="${SERVER_SCENARIO:-}"

if ! command -v sipp >/dev/null 2>&1; then
  echo "SIPp is not installed. Install sipp and rerun." >&2
  exit 1
fi

if ! python3 - "$TARGET_HOST" <<'PY'
import ipaddress, socket, sys
host = sys.argv[1]
try:
    infos = socket.getaddrinfo(host, None)
except OSError:
    print(f"Target {host} does not resolve.")
    sys.exit(1)
for info in infos:
    ip = ipaddress.ip_address(info[4][0])
    if not (ip.is_loopback or ip.is_private):
        print(f"Refusing to load test non-internal target {host} -> {ip}.")
        sys.exit(1)
PY
then
  exit 1
fi

mkdir -p "$OUT_DIR"
SCENARIO="$ROOT_DIR/sipp/uac_call.xml"
if [ "$MEDIA" = "1" ]; then
  SCENARIO="${MEDIA_SCENARIO:-$ROOT_DIR/sipp/uac_call_media.xml}"
fi
echo "SIPp load test: target=${TARGET_HOST}:${TARGET_PORT} destination=${DESTINATION} media=${MEDIA}"
echo "Scenario: ${SCENARIO}"
echo "Output: ${OUT_DIR}"

if [ "$TARGET_PORT" = "5070" ]; then
  if ! (echo > /dev/tcp/"$TARGET_HOST"/"$TARGET_PORT") 2>/dev/null; then
    echo "Starting local SIPp UAS on ${TARGET_HOST}:${TARGET_PORT} (UAS echo ${MEDIA})"
    UAS_ARGS=(-sf "$ROOT_DIR/sipp/uas_call.xml" -i "$TARGET_HOST" -p "$TARGET_PORT" -m 100000 -timeout 60s -timeout_error)
    if [ "$MEDIA" = "1" ]; then UAS_ARGS+=(-rtp_echo); fi
    sipp "${UAS_ARGS[@]}" >"$OUT_DIR/uas.log" 2>&1 &
    UAS_PID=$!
    trap 'kill "$UAS_PID" 2>/dev/null || true' EXIT
    sleep 1
  fi
fi

for CONC in $CONCURRENCY_LIST; do
  LABEL="signalling"
  EXTRA=()
  if [ "$MEDIA" = "1" ]; then
    LABEL="media"
  fi
  CSV="$OUT_DIR/${LABEL}_c${CONC}.csv"
  LOG="$OUT_DIR/${LABEL}_c${CONC}.log"
  CALLS=$(( CONC * CALLS_PER_CONCURRENCY ))
  CALL_RATE="${RATE:-$(( CONC > 10 ? CONC / 5 : 1 ))}"
  echo "--- Running concurrency=${CONC} calls=${CALLS} rate=${CALL_RATE} (${LABEL}) ---"
  sipp "$TARGET_HOST:$TARGET_PORT" \
    -sf "$SCENARIO" \
    -s "$DESTINATION" \
    -l "$CONC" -r "$CALL_RATE" \
    -m "$CALLS" \
    -d "$CALL_DURATION_MS" \
    -timeout 60s -timeout_error \
    -trace_stat -stf "$CSV" -fd 1 \
    "${EXTRA[@]}" >"$LOG" 2>&1 || true
  python3 "$ROOT_DIR/scripts/summarize_sipp.py" "$CSV" --label "$LABEL" --concurrency "$CONC"
done

if [ -n "${UAS_PID:-}" ]; then
  kill "$UAS_PID" 2>/dev/null || true
fi

echo "Raw SIPp statistics and logs are in ${OUT_DIR}."
