#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export DATA_DIR="${DATA_DIR:-$PROJECT_ROOT/omniroute-data}"
mkdir -p "$DATA_DIR" "$PROJECT_ROOT/logs"

if [[ -f "$PROJECT_ROOT/.env" ]]; then
  set -a
  source "$PROJECT_ROOT/.env"
  set +a
fi

export OMNIROUTE_SERVER_HOST="${OMNIROUTE_SERVER_HOST:-127.0.0.1}"
BASE_URL="${OMNIROUTE_BASE_URL:-http://localhost:20128}"
PROBE_HOST="$OMNIROUTE_SERVER_HOST"
if [[ "$PROBE_HOST" == "0.0.0.0" || "$PROBE_HOST" == "::" ]]; then
  PROBE_HOST="127.0.0.1"
fi
PORT_NUM="${PORT:-$(printf '%s' "$BASE_URL" | sed -nE 's|^https?://[^/:]+:([0-9]+).*|\1|p')}"
PORT_NUM="${PORT_NUM:-20128}"
PROBE_URL="http://${PROBE_HOST}:${PORT_NUM}"

is_healthy() {
  curl -fsS --max-time 2 "${PROBE_URL}/healthz" >/dev/null 2>&1 \
    || curl -fsS --max-time 2 "${PROBE_URL}/api/monitoring/health" >/dev/null 2>&1
}

# Clean stale PID files when recorded processes are no longer running
for pidfile in "$DATA_DIR/server/.pid" "$DATA_DIR/supervisor/.pid"; do
  if [[ -f "$pidfile" ]]; then
    old_pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [[ -z "$old_pid" ]] || ! kill -0 "$old_pid" 2>/dev/null; then
      rm -f "$pidfile"
    fi
  fi
done

echo "Starting OmniRoute gateway on ${BASE_URL} (host=${OMNIROUTE_SERVER_HOST}, DATA_DIR=$DATA_DIR)"

if [[ "${1:-}" == "--background" ]]; then
  if is_healthy; then
    echo "OmniRoute is already running and healthy at ${PROBE_URL}"
    exit 0
  fi
  setsid nohup omniroute serve --no-open --no-tray --log >> "$PROJECT_ROOT/logs/omniroute.log" 2>&1 < /dev/null &
  launcher_pid=$!
  echo "Launched OmniRoute in background (PID: $launcher_pid), logs: $PROJECT_ROOT/logs/omniroute.log"
  for _ in $(seq 1 30); do
    if is_healthy; then
      echo "OmniRoute is ready at ${PROBE_URL}"
      exit 0
    fi
    if ! kill -0 "$launcher_pid" 2>/dev/null; then
      echo "OmniRoute exited unexpectedly; check $PROJECT_ROOT/logs/omniroute.log" >&2
      exit 1
    fi
    sleep 1
  done
  echo "Timed out waiting for OmniRoute readiness at ${PROBE_URL}; check $PROJECT_ROOT/logs/omniroute.log" >&2
  exit 1
fi

exec omniroute serve --no-open --no-tray --log >> "$PROJECT_ROOT/logs/omniroute.log" 2>&1
