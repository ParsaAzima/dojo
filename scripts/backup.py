"""Back up the configured database.

Usage:
    uv run python -m scripts.backup [--output PATH] [--keep N]

SQLite databases are copied through the sqlite3 backup API (safe while the API
is running); PostgreSQL databases are dumped with ``pg_dump``.
"""

import argparse
import sqlite3
import subprocess
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import settings

SQLITE_PREFIX = "sqlite+aiosqlite:///"


def sqlite_file(database_url: str) -> Path:
    if not database_url.startswith(SQLITE_PREFIX):
        raise ValueError("Not a SQLite database URL")
    raw = database_url[len(SQLITE_PREFIX):]
    if not raw or raw == ":memory:":
        raise ValueError("SQLite URL has no file to back up")
    return Path(raw)


def sync_postgres_url(database_url: str) -> str:
    """The plain libpq URL used by pg_dump/pg_restore."""
    return database_url.replace("+asyncpg", "").replace("+psycopg", "")


def backup_sqlite(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source)) as src, closing(
        sqlite3.connect(destination)
    ) as dst:
        src.backup(dst)
        dst.commit()
    return destination


def backup_postgres(database_url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "pg_dump",
            "--format=custom",
            "--no-owner",
            "--file",
            str(destination),
            sync_postgres_url(database_url),
        ],
        check=True,
    )
    return destination


def default_destination(database_url: str) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    suffix = ".db" if database_url.startswith("sqlite") else ".dump"
    return Path("backups") / f"dojo-{stamp}{suffix}"


def prune_backups(directory: Path, keep: int) -> list[Path]:
    """Keep only the newest ``keep`` backups and return the removed paths."""
    if keep <= 0:
        return []
    files = sorted(
        directory.glob("dojo-*"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    removed = files[keep:]
    for path in removed:
        path.unlink()
    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description="Back up the dojo database")
    parser.add_argument("--output", type=Path, help="Backup file path")
    parser.add_argument(
        "--keep",
        type=int,
        default=0,
        metavar="N",
        help="Keep only the newest N backups in the destination directory",
    )
    args = parser.parse_args()

    destination = args.output or default_destination(settings.database_url)
    if settings.database_url.startswith("sqlite"):
        written = backup_sqlite(sqlite_file(settings.database_url), destination)
    else:
        written = backup_postgres(settings.database_url, destination)
    print(f"Backup written to {written}")

    if args.keep:
        removed = prune_backups(written.parent, args.keep)
        for path in removed:
            print(f"Pruned old backup {path}")


if __name__ == "__main__":
    main()
