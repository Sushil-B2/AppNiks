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

Start OmniRoute detached (immune to shell `SIGHUP`, cleans stale PIDs, logs to `logs/omniroute.log`):

```bash
/content/AppNiks/scripts/start_omniroute.sh --background
```

Check health:

```bash
omniroute doctor
curl -fsS http://127.0.0.1:20128/healthz
curl -fsS http://127.0.0.1:20128/v1/models | head -n 40
```

## Opening the Dashboard from Google Colab

OmniRoute binds to `127.0.0.1:20128` inside the Colab VM (`OMNIROUTE_SERVER_HOST=127.0.0.1` in `.env`) so unauthenticated `/v1/*` traffic is not exposed on `0.0.0.0`.

- **Recommended — SSH port forwarding:** Forward port `20128` over your Colab SSH connection (`ssh -L 20128:127.0.0.1:20128 ...`), then open `http://localhost:20128` (or `http://localhost:20128/login`).
- **Colab built-in port proxy (new tab):** Run in a Colab Python cell:

  ```python
  from google.colab import output
  output.serve_kernel_port_as_window(20128)
  ```

  Do not use `serve_kernel_port_as_iframe(20128)` — OmniRoute sets `X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors 'none'`. If onboarding asks for a one-time bootstrap token over a non-loopback proxy, copy the `[BOOTSTRAP]` token from `/content/AppNiks/logs/omniroute.log`.

Interactive terminal chat:

```bash
omniroute chat
```

## After a Google Colab Reset

Because `/content/` and global npm packages are ephemeral in Colab, push your work to a Git remote regularly. On a fresh runtime:

```bash
./scripts/bootstrap.sh
```
