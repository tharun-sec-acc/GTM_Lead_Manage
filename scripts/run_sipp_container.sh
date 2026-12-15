#!/usr/bin/env bash
# Run inside the ip-sipp:local container with the repository mounted at /work.
# Usage: bash /work/scripts/run_sipp_container.sh [signalling|media]
set -u
MODE="${1:-signalling}"
export TARGET_HOST="${TARGET_HOST:-ip-sipp-asterisk}"
export TARGET_PORT="${TARGET_PORT:-5060}"
export DESTINATION="${DESTINATION:-1001}"
export CONCURRENCY_LIST="${CONCURRENCY_LIST:-5 10 25 50 100}"
export CALL_DURATION_MS="${CALL_DURATION_MS:-2000}"
export CALLS_PER_CONCURRENCY="${CALLS_PER_CONCURRENCY:-5}"
if [ "$MODE" = "media" ]; then
  export MEDIA=1
else
  export MEDIA=0
fi
export OUT_DIR="/work/sipp/results/${MODE}"
mkdir -p "$OUT_DIR"
bash /work/scripts/run_sipp_load.sh > "/work/sipp/results/${MODE}_harness.log" 2>&1
echo $? > "/work/sipp/results/${MODE}.done"
