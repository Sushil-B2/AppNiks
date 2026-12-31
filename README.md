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

Because `/content/`, `/root/.omniroute/`, and global npm packages are ephemeral in Colab, persist OmniRoute state safely without committing secrets to Git:

1. **Colab Secrets** (left sidebar key icon, toggle *Notebook access* ON):
   - `STORAGE_ENCRYPTION_KEY` (from `/root/.omniroute/.env`) — required so encrypted credentials inside `storage.sqlite` stay readable after resets.
   - `OMNIROUTE_API_KEY` (optional, your generated OmniRoute API key).
   - Do **not** hardcode `OMNIROUTE_PUBLIC_BASE_URL` in Secrets; Colab assigns a new `*.prod.r.colab.dev` URL on every runtime, so detect it dynamically with `google.colab.kernel.proxyPort(20129)`.

2. **Encrypted Google Drive SQLite backup (Option 3: mount → copy → immediately unmount):**
   - Do **not** leave Google Drive mounted while running OmniRoute, `npm`/`pip`, or cloned repos, and do **not** point live `DATA_DIR` directly at Drive FUSE.
   - `backup_omniroute.py` writes an **encrypted** Fernet snapshot (`storage.sqlite.enc`) using `OMNIROUTE_BACKUP_KEY` or `STORAGE_ENCRYPTION_KEY` (never stored next to the backup):

   ```python
   from google.colab import drive
   import subprocess
   try:
     drive.mount('/content/drive')
     subprocess.run(['python3', '/content/AppNiks/scripts/backup_omniroute.py', '--backup'], check=True)
   finally:
     drive.flush_and_unmount()
   ```

   - Default backup path: `/content/drive/MyDrive/Colab Notebooks/AppNiks/omniroute-backup/storage.sqlite.enc` (override with `--backup-dir` or `OMNIROUTE_BACKUP_DIR`).
   - Drive stays mounted only for the few seconds needed to copy/encrypt, then `drive.flush_and_unmount()` disconnects it even if an error occurs.

3. **Fresh runtime bootstrap:**
   - Mount Drive briefly, export `STORAGE_ENCRYPTION_KEY` from Colab Secrets (if set), run `./scripts/bootstrap.sh`, and immediately unmount Drive:

   ```bash
   ./scripts/bootstrap.sh
   ```

   - `bootstrap.sh` reinstalls OmniRoute, restores `STORAGE_ENCRYPTION_KEY` into `/root/.omniroute/.env`, automatically decrypts and restores `storage.sqlite.enc` (or falls back to plaintext `storage.sqlite`) when no local DB exists, and recreates `/root/.gemini/config/mcp_config.json`.

4. **Embedded Colab dashboard proxy:**
   - Start `scripts/start_omniroute.sh --background` and `node scripts/colab_proxy.mjs` (port `20129`), set `OMNIROUTE_PUBLIC_BASE_URL` to the live `google.colab.kernel.proxyPort(20129)` origin (required to avoid `403 INVALID_ORIGIN` behind Colab's proxy), and open it via `output.serve_kernel_port_as_iframe(20129, path='/dashboard', height=720)`.
