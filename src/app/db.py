"""Datenbank der App (SQLite): eine Datei unter DATA_DIR. Das Schema ändert sich nur über MIGRATIONS (R-PORT-8).

Kurze Transaktion, nichts verschachteln:

    from app import db

    with db.connect() as conn:
        conn.execute("INSERT INTO buchung (raum, datum, zeitfenster) VALUES (?, ?, ?)", (raum, datum, zeitfenster))
"""

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Nummer = Position (1, 2, …). Nur hinten anhängen; vorhandene Einträge nie ändern oder löschen.
# Beispiel:
#   MIGRATIONS = (
#       "CREATE TABLE buchung (id INTEGER PRIMARY KEY, raum TEXT NOT NULL, datum TEXT NOT NULL)",  # 1
#       "ALTER TABLE buchung ADD COLUMN zeitfenster TEXT NOT NULL DEFAULT ''",                     # 2
#   )
MIGRATIONS: tuple[str, ...] = ()

_lock = threading.Lock()
_migrated: set[Path] = set()


def file() -> Path:
    """$DATA_DIR/app.db; lokal ohne DATA_DIR: data/app.db im Repository (steht in .gitignore)."""
    base = os.environ.get("DATA_DIR") or Path(__file__).resolve().parents[2] / "data"
    return Path(base) / "app.db"


def _open(path: Path, **kwargs) -> sqlite3.Connection:
    conn = sqlite3.connect(path, **kwargs)
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(path: Path, migrations: tuple[str, ...] | None = None) -> int:
    """Fehlende Migrationen in einer Transaktion anwenden. Gibt die Version danach zurück."""
    migrations = MIGRATIONS if migrations is None else migrations
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = _open(path, autocommit=True)
    try:
        conn.execute("PRAGMA journal_mode = WAL")  # bleibt in der Datei gespeichert
        conn.execute("BEGIN IMMEDIATE")  # zweiter Prozess wartet hier und liest danach die neue Version
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > len(migrations):
                raise RuntimeError(f"Datenbank hat Version {version}, die App kennt nur {len(migrations)}")
            for number in range(version + 1, len(migrations) + 1):
                conn.executescript(migrations[number - 1])
                conn.execute(f"PRAGMA user_version = {number}")
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        return len(migrations)
    finally:
        conn.close()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Eine kurze Transaktion: commit am Ende, rollback bei Fehler, Verbindung immer schließen."""
    path = file()
    with _lock:
        if path not in _migrated:
            migrate(path)
            _migrated.add(path)
    conn = _open(path, isolation_level="IMMEDIATE")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
