import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pytest

from scripts.backup import backup_sqlite, prune_backups, sqlite_file, sync_postgres_url
from scripts.restore import restore_sqlite


def _make_database(path: Path, name: str = "keep") -> Path:
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE members (id INTEGER PRIMARY KEY, name TEXT)")
        connection.execute("INSERT INTO members (name) VALUES (?)", (name,))
        connection.commit()
    return path


def test_sqlite_backup_and_restore_roundtrip(tmp_path: Path) -> None:
    live = _make_database(tmp_path / "live.db")
    backup = tmp_path / "backup.db"

    backup_sqlite(live, backup)
    assert backup.exists()

    with closing(sqlite3.connect(live)) as connection:
        connection.execute("DELETE FROM members")
        connection.commit()

    restore_sqlite(backup, live)

    with closing(sqlite3.connect(live)) as connection:
        rows = connection.execute("SELECT name FROM members").fetchall()
    assert rows == [("keep",)]
    assert (tmp_path / "live.db.before-restore").exists()


def test_restore_rejects_a_missing_backup(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        restore_sqlite(tmp_path / "missing.db", tmp_path / "live.db")


def test_sqlite_url_parsing() -> None:
    assert sqlite_file("sqlite+aiosqlite:///./dojo.db") == Path("dojo.db")

    with pytest.raises(ValueError):
        sqlite_file("postgresql+asyncpg://dojo:dojo@db/dojo")
    with pytest.raises(ValueError):
        sqlite_file("sqlite+aiosqlite:///:memory:")


def test_postgres_url_is_converted_for_pg_tools() -> None:
    assert (
        sync_postgres_url("postgresql+asyncpg://dojo:secret@db:5432/dojo")
        == "postgresql://dojo:secret@db:5432/dojo"
    )


def test_prune_backups_keeps_the_newest(tmp_path: Path) -> None:
    now = time.time()
    for index in range(3):
        path = tmp_path / f"dojo-{index}.db"
        path.write_bytes(b"backup")
        os.utime(path, (now + index, now + index))

    removed = prune_backups(tmp_path, keep=2)

    assert [path.name for path in removed] == ["dojo-0.db"]
    assert sorted(path.name for path in tmp_path.glob("dojo-*")) == [
        "dojo-1.db",
        "dojo-2.db",
    ]


def test_prune_with_zero_keeps_everything(tmp_path: Path) -> None:
    (tmp_path / "dojo-0.db").write_bytes(b"backup")
    assert prune_backups(tmp_path, keep=0) == []
