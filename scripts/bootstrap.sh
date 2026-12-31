#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MCP_CONFIG="/root/.gemini/config/mcp_config.json"

if ! command -v omniroute >/dev/null 2>&1; then
  npm install -g omniroute
fi

mkdir -p "$(dirname "$MCP_CONFIG")" "$PROJECT_ROOT/omniroute-data" "$PROJECT_ROOT/logs"
chmod +x "$PROJECT_ROOT/scripts/"*.sh

if [[ ! -f "$PROJECT_ROOT/.env" && -f "$PROJECT_ROOT/.env.example" ]]; then
  cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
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
