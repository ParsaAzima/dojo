"""Restore the configured database from a backup.

Usage:
    uv run python -m scripts.restore --input PATH

SQLite restores take a safety copy of the current file first (``*.before-restore``)
and then replace it through the sqlite3 backup API. PostgreSQL restores run
``pg_restore --clean --if-exists``.
"""

import argparse
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from app.core.config import settings
from scripts.backup import sqlite_file, sync_postgres_url


def restore_sqlite(source: Path, destination: Path) -> Path:
    if not source.exists():
        raise FileNotFoundError(f"Backup file not found: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        safety = destination.with_suffix(destination.suffix + ".before-restore")
        with (
            closing(sqlite3.connect(destination)) as current,
            closing(sqlite3.connect(safety)) as copy,
        ):
            current.backup(copy)
            copy.commit()
        destination.unlink()

    with (
        closing(sqlite3.connect(source)) as backup,
        closing(sqlite3.connect(destination)) as target,
    ):
        backup.backup(target)
        target.commit()
    return destination


def restore_postgres(dump: Path, database_url: str) -> None:
    if not dump.exists():
        raise FileNotFoundError(f"Backup file not found: {dump}")
    subprocess.run(
        [
            "pg_restore",
            "--clean",
            "--if-exists",
            "--no-owner",
            "--dbname",
            sync_postgres_url(database_url),
            str(dump),
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore the dojo database")
    parser.add_argument("--input", type=Path, required=True, help="Backup file path")
    args = parser.parse_args()

    if settings.database_url.startswith("sqlite"):
        restored = restore_sqlite(args.input, sqlite_file(settings.database_url))
        print(f"Database restored from {args.input} to {restored}")
    else:
        restore_postgres(args.input, settings.database_url)
        print(f"Database restored from {args.input}")


if __name__ == "__main__":
    main()
