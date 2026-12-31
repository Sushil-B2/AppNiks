#!/usr/bin/env python3
"""Safe SQLite snapshot backup and restore for OmniRoute on Google Colab.

Uses Python's sqlite3 online backup API so WAL databases are captured cleanly
without pointing OmniRoute's live DATA_DIR directly at Google Drive FUSE.
Never writes or prints secrets (.env / STORAGE_ENCRYPTION_KEY).
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import sys

DEFAULT_DB = Path("/content/AppNiks/omniroute-data/storage.sqlite")
DEFAULT_BACKUP_DIR = Path(
    "/content/drive/MyDrive/Colab Notebooks/AppNiks/omniroute-backup"
)
DRIVE_MOUNT = Path("/content/drive/MyDrive")


def require_drive_mounted(backup_dir: Path) -> None:
  try:
    backup_dir.resolve().relative_to(DRIVE_MOUNT.resolve())
  except ValueError:
    return
  if not DRIVE_MOUNT.is_dir():
    raise RuntimeError(
        "Google Drive is not mounted at /content/drive/MyDrive. "
        "Mount Drive first (Files sidebar -> Mount Drive, or drive.mount('/content/drive')) "
        "so backups survive Colab runtime resets."
    )


def sqlite_copy(src: Path, dst: Path) -> None:
  if not src.is_file():
    raise FileNotFoundError(f"Source SQLite database not found: {src}")
  dst.parent.mkdir(parents=True, exist_ok=True)
  tmp = dst.with_suffix(dst.suffix + ".tmp")
  if tmp.exists():
    tmp.unlink()
  src_uri = f"file:{src.resolve()}?mode=ro"
  with sqlite3.connect(src_uri, uri=True) as src_conn:
    with sqlite3.connect(str(tmp)) as dst_conn:
      src_conn.backup(dst_conn)
      dst_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
  tmp.replace(dst)


def remove_wal_sidecars(db_path: Path) -> None:
  for suffix in ("-wal", "-shm"):
    sidecar = Path(str(db_path) + suffix)
    if sidecar.exists():
      sidecar.unlink()


def main() -> int:
  parser = argparse.ArgumentParser(
      description="Back up or restore OmniRoute storage.sqlite safely."
  )
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument(
      "--backup",
      action="store_true",
      help="Snapshot live storage.sqlite to backup directory (default).",
  )
  mode.add_argument(
      "--restore",
      action="store_true",
      help="Restore backup storage.sqlite into OmniRoute DATA_DIR.",
  )
  parser.add_argument(
      "--db",
      type=Path,
      default=DEFAULT_DB,
      help=f"Path to live storage.sqlite (default: {DEFAULT_DB})",
  )
  parser.add_argument(
      "--backup-dir",
      type=Path,
      default=DEFAULT_BACKUP_DIR,
      help=f"Backup directory (default: {DEFAULT_BACKUP_DIR})",
  )
  parser.add_argument(
      "--overwrite",
      action="store_true",
      help="Allow --restore to replace an existing live storage.sqlite.",
  )
  args = parser.parse_args()

  backup_file = args.backup_dir / "storage.sqlite"

  if args.restore:
    require_drive_mounted(args.backup_dir)
    if not backup_file.is_file():
      raise FileNotFoundError(f"Backup file not found: {backup_file}")
    if args.db.exists() and not args.overwrite:
      print(
          f"Skipping restore: live database already exists at {args.db} "
          "(pass --overwrite to replace it)."
      )
      return 0
    remove_wal_sidecars(args.db)
    sqlite_copy(backup_file, args.db)
    print(f"Restored {backup_file} -> {args.db} ({args.db.stat().st_size} bytes)")
    return 0

  require_drive_mounted(args.backup_dir)
  sqlite_copy(args.db, backup_file)
  print(
      f"Backed up {args.db} -> {backup_file} "
      f"({backup_file.stat().st_size} bytes)"
  )
  print(
      "Reminder: also keep STORAGE_ENCRYPTION_KEY (from /root/.omniroute/.env) "
      "in Colab Secrets so encrypted credentials remain readable after a reset."
  )
  return 0


if __name__ == "__main__":
  try:
    raise SystemExit(main())
  except Exception as exc:
    print(f"Error: {exc}", file=sys.stderr)
    raise SystemExit(1)
