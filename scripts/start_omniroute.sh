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

echo "Starting OmniRoute gateway on ${OMNIROUTE_BASE_URL:-http://localhost:20128} (DATA_DIR=$DATA_DIR)"
exec omniroute serve --no-open --no-tray --log > "$PROJECT_ROOT/logs/omniroute.log" 2>&1
