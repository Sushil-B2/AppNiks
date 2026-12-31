#!/usr/bin/env python3
"""Encrypted SQLite snapshot backup and restore for OmniRoute on Google Colab.

Uses Python's sqlite3 online backup API so WAL databases are captured cleanly
without pointing OmniRoute's live DATA_DIR directly at Google Drive FUSE, and
encrypts backups with authenticated Fernet encryption (cryptography) so files
sitting on Drive cannot be read without your secret key.

Key lookup order (never printed or written to backup dir):
  1. OMNIROUTE_BACKUP_KEY env var (optional dedicated backup passphrase/key)
  2. STORAGE_ENCRYPTION_KEY env var (e.g. from Colab Secrets)
  3. STORAGE_ENCRYPTION_KEY in /root/.omniroute/.env
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

DEFAULT_DB = Path("/content/AppNiks/omniroute-data/storage.sqlite")
DEFAULT_BACKUP_DIR = Path(
    "/content/drive/MyDrive/Colab Notebooks/AppNiks/omniroute-backup"
)
DEFAULT_OMNIROUTE_ENV = Path("/root/.omniroute/.env")
DRIVE_MOUNT = Path("/content/drive/MyDrive")
ENC_FILENAME = "storage.sqlite.enc"
PLAIN_FILENAME = "storage.sqlite"


def require_drive_mounted(backup_dir: Path) -> None:
  try:
    backup_dir.resolve().relative_to(DRIVE_MOUNT.resolve())
  except ValueError:
    return
  if not DRIVE_MOUNT.is_dir():
    raise RuntimeError(
        "Google Drive is not mounted at /content/drive/MyDrive. "
        "Mount Drive briefly (drive.mount('/content/drive')), run this script, "
        "then call drive.flush_and_unmount() immediately."
    )


def read_key_from_env_file(env_file: Path, key_name: str) -> str | None:
  if not env_file.is_file():
    return None
  for raw_line in env_file.read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
      continue
    k, _, v = line.partition("=")
    if k.strip() == key_name:
      value = v.strip().strip('"').strip("'")
      if value:
        return value
  return None


def resolve_secret(env_file: Path) -> tuple[str, str]:
  for name in ("OMNIROUTE_BACKUP_KEY", "STORAGE_ENCRYPTION_KEY"):
    val = os.environ.get(name, "").strip()
    if val:
      return val, f"env:{name}"
  file_val = read_key_from_env_file(env_file, "STORAGE_ENCRYPTION_KEY")
  if file_val:
    return file_val, f"file:{env_file}"
  raise RuntimeError(
      "No encryption key found. Set OMNIROUTE_BACKUP_KEY or "
      "STORAGE_ENCRYPTION_KEY (recommended: store STORAGE_ENCRYPTION_KEY in "
      "Colab Secrets)."
  )


def derive_fernet(secret: str):
  try:
    from cryptography.fernet import Fernet
  except ImportError as exc:
    raise RuntimeError(
        "Python package 'cryptography' is required for encrypted backups."
    ) from exc
  digest = hashlib.sha256(secret.encode("utf-8")).digest()
  return Fernet(base64.urlsafe_b64encode(digest))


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


def write_encrypted(src_db: Path, dst_enc: Path, secret: str) -> int:
  fernet = derive_fernet(secret)
  dst_enc.parent.mkdir(parents=True, exist_ok=True)
  with tempfile.TemporaryDirectory() as tmpdir:
    snap = Path(tmpdir) / PLAIN_FILENAME
    sqlite_copy(src_db, snap)
    token = fernet.encrypt(snap.read_bytes())
  tmp_enc = dst_enc.with_suffix(dst_enc.suffix + ".tmp")
  tmp_enc.write_bytes(token)
  tmp_enc.replace(dst_enc)
  return dst_enc.stat().st_size


def read_decrypted(src_enc: Path, dst_db: Path, secret: str) -> int:
  from cryptography.fernet import InvalidToken

  fernet = derive_fernet(secret)
  try:
    raw = fernet.decrypt(src_enc.read_bytes())
  except InvalidToken as exc:
    raise RuntimeError(
        "Failed to decrypt backup: wrong OMNIROUTE_BACKUP_KEY / "
        "STORAGE_ENCRYPTION_KEY or corrupted file."
    ) from exc
  with tempfile.TemporaryDirectory() as tmpdir:
    plain = Path(tmpdir) / PLAIN_FILENAME
    plain.write_bytes(raw)
    with sqlite3.connect(str(plain)) as conn:
      check = conn.execute("PRAGMA integrity_check").fetchone()
      if not check or check[0] != "ok":
        raise RuntimeError(f"Decrypted database failed integrity check: {check}")
    remove_wal_sidecars(dst_db)
    sqlite_copy(plain, dst_db)
  return dst_db.stat().st_size


def main() -> int:
  parser = argparse.ArgumentParser(
      description="Back up or restore OmniRoute storage.sqlite (encrypted by default)."
  )
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument(
      "--backup",
      action="store_true",
      help="Snapshot live storage.sqlite and write encrypted backup (default).",
  )
  mode.add_argument(
      "--restore",
      action="store_true",
      help="Restore backup (prefers storage.sqlite.enc, falls back to plaintext).",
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
      "--env-file",
      type=Path,
      default=DEFAULT_OMNIROUTE_ENV,
      help=f"OmniRoute .env fallback for STORAGE_ENCRYPTION_KEY (default: {DEFAULT_OMNIROUTE_ENV})",
  )
  parser.add_argument(
      "--plain",
      action="store_true",
      help="Write/read unencrypted storage.sqlite (not recommended).",
  )
  parser.add_argument(
      "--overwrite",
      action="store_true",
      help="Allow --restore to replace an existing live storage.sqlite.",
  )
  args = parser.parse_args()

  enc_file = args.backup_dir / ENC_FILENAME
  plain_file = args.backup_dir / PLAIN_FILENAME

  if args.restore:
    require_drive_mounted(args.backup_dir)
    if args.db.exists() and not args.overwrite:
      print(
          f"Skipping restore: live database already exists at {args.db} "
          "(pass --overwrite to replace it)."
      )
      return 0
    if not args.plain and enc_file.is_file():
      secret, source = resolve_secret(args.env_file)
      size = read_decrypted(enc_file, args.db, secret)
      print(f"Decrypted and restored {enc_file} -> {args.db} ({size} bytes, key={source})")
      return 0
    if plain_file.is_file():
      remove_wal_sidecars(args.db)
      sqlite_copy(plain_file, args.db)
      print(
          f"Restored plaintext {plain_file} -> {args.db} "
          f"({args.db.stat().st_size} bytes)"
      )
      return 0
    raise FileNotFoundError(
        f"No backup found in {args.backup_dir} (expected {ENC_FILENAME} or {PLAIN_FILENAME})"
    )

  require_drive_mounted(args.backup_dir)
  if args.plain:
    sqlite_copy(args.db, plain_file)
    print(
        f"Backed up (unencrypted) {args.db} -> {plain_file} "
        f"({plain_file.stat().st_size} bytes)"
    )
    return 0

  secret, source = resolve_secret(args.env_file)
  size = write_encrypted(args.db, enc_file, secret)
  print(f"Encrypted backup {args.db} -> {enc_file} ({size} bytes, key={source})")
  print(
      "Reminder: keep STORAGE_ENCRYPTION_KEY (and OMNIROUTE_BACKUP_KEY, if set) "
      "in Colab Secrets — never in Google Drive alongside the backup."
  )
  return 0


if __name__ == "__main__":
  try:
    raise SystemExit(main())
  except Exception as exc:
    print(f"Error: {exc}", file=sys.stderr)
    raise SystemExit(1)
