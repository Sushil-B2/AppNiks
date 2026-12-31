# AppNiks

Project workspace connected to a local **OmniRoute** AI gateway (`http://localhost:20128`) and **Antigravity MCP** (`omniroute --mcp`).

## Directory Layout

- `src/` — Application source code
- `data/` — Datasets and generated artifacts
- `logs/` — OmniRoute gateway and runtime logs
- `omniroute-data/` — OmniRoute `DATA_DIR` (SQLite DB, runtime state; gitignored)
- `scripts/start_omniroute.sh` — Starts the local OmniRoute gateway
- `scripts/bootstrap.sh` — Reinstalls OmniRoute and restores `/root/.gemini/config/mcp_config.json` after a Colab reset

## Quick Start

Load environment variables in any terminal shell:

```bash
set -a && source /content/AppNiks/.env && set +a
```

Start OmniRoute (if not already running):

```bash
nohup /content/AppNiks/scripts/start_omniroute.sh >/dev/null 2>&1 &
```

Check health:

```bash
omniroute doctor
curl -fsS http://localhost:20128/v1/models | head -n 40
```

Interactive terminal chat:

```bash
omniroute chat
```

## After a Google Colab Reset

Because `/content/` and global npm packages are ephemeral in Colab, push your work to a Git remote regularly. On a fresh runtime:

```bash
./scripts/bootstrap.sh
```
