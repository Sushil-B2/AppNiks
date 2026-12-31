#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MCP_CONFIG="/root/.gemini/config/mcp_config.json"
OMNIROUTE_ENV="/root/.omniroute/.env"
BACKUP_DIR="${OMNIROUTE_BACKUP_DIR:-/content/drive/MyDrive/Colab Notebooks/AppNiks/omniroute-backup}"
LIVE_DB="$PROJECT_ROOT/omniroute-data/storage.sqlite"

if ! command -v omniroute >/dev/null 2>&1; then
  npm install -g omniroute
fi

mkdir -p "$(dirname "$MCP_CONFIG")" "$(dirname "$OMNIROUTE_ENV")" "$PROJECT_ROOT/omniroute-data" "$PROJECT_ROOT/logs"
chmod +x "$PROJECT_ROOT/scripts/"*.sh "$PROJECT_ROOT/scripts/"*.py

if [[ ! -f "$PROJECT_ROOT/.env" && -f "$PROJECT_ROOT/.env.example" ]]; then
  cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
fi

# Preserve STORAGE_ENCRYPTION_KEY supplied via environment (e.g., Colab Secrets)
if [[ -n "${STORAGE_ENCRYPTION_KEY:-}" ]]; then
  if [[ -f "$OMNIROUTE_ENV" ]] && grep -q '^STORAGE_ENCRYPTION_KEY=' "$OMNIROUTE_ENV"; then
    python3 - "$OMNIROUTE_ENV" <<'PY'
import os, re, sys
path = sys.argv[1]
val = os.environ["STORAGE_ENCRYPTION_KEY"]
text = open(path).read()
text = re.sub(r"^STORAGE_ENCRYPTION_KEY=.*$", f"STORAGE_ENCRYPTION_KEY={val}", text, flags=re.M)
open(path, "w").write(text)
PY
  else
    printf 'STORAGE_ENCRYPTION_KEY=%s\n' "$STORAGE_ENCRYPTION_KEY" >> "$OMNIROUTE_ENV"
  fi
  chmod 600 "$OMNIROUTE_ENV"
fi

# Restore OmniRoute SQLite snapshot from Google Drive if present and no live DB exists
if [[ ! -f "$LIVE_DB" && ( -f "$BACKUP_DIR/storage.sqlite.enc" || -f "$BACKUP_DIR/storage.sqlite" ) ]]; then
  echo "Restoring OmniRoute database from $BACKUP_DIR"
  python3 "$PROJECT_ROOT/scripts/backup_omniroute.py" --restore --db "$LIVE_DB" --backup-dir "$BACKUP_DIR"
fi

if [[ ! -s "$MCP_CONFIG" ]]; then
  cat > "$MCP_CONFIG" <<'EOF'
{
  "mcpServers": {
    "omniroute": {
      "command": "omniroute",
      "args": ["--mcp"],
      "env": {
        "OMNIROUTE_BASE_URL": "http://localhost:20128",
        "DATA_DIR": "/content/AppNiks/omniroute-data"
      }
    }
  }
}
EOF
fi

echo "Bootstrap complete for $PROJECT_ROOT"
omniroute doctor || true
