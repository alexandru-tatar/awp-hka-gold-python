"""Datenbank der App: Migrationen behalten Daten (HKA-84, R-PORT-8), Einstellungen, kurze Transaktionen."""

import sqlite3

import pytest

from app import db

V1 = ("CREATE TABLE buchung (id INTEGER PRIMARY KEY, raum TEXT NOT NULL, datum TEXT NOT NULL)",)
V2 = V1 + (
    "ALTER TABLE buchung ADD COLUMN zeitfenster TEXT NOT NULL DEFAULT '';"
    "CREATE UNIQUE INDEX buchung_einmalig ON buchung (raum, datum, zeitfenster)",
)


def lesen(path, sql):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def schreiben(path, sql):
    conn = sqlite3.connect(path)
    try:
        conn.execute(sql)
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def datei(tmp_path):
    return tmp_path / "app.db"


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(db, "MIGRATIONS", V2)
    return tmp_path


def test_alte_datenbank_wird_migriert_und_daten_bleiben(datei):
    db.migrate(datei, V1)
    schreiben(datei, "INSERT INTO buchung (raum, datum) VALUES ('E 101', '2026-12-01')")

    assert db.migrate(datei, V2) == 2
    assert lesen(datei, "PRAGMA user_version") == [(2,)]
    assert lesen(datei, "SELECT raum, datum, zeitfenster FROM buchung") == [("E 101", "2026-12-01", "")]


def test_zweiter_lauf_aendert_nichts(datei):
    db.migrate(datei, V2)
    schreiben(datei, "INSERT INTO buchung (raum, datum, zeitfenster) VALUES ('E 101', '2026-12-01', '08:00')")

    assert db.migrate(datei, V2) == 2
    assert lesen(datei, "SELECT count(*) FROM buchung") == [(1,)]


def test_fehler_in_migration_laesst_alten_stand(datei):
    db.migrate(datei, V1)
    schreiben(datei, "INSERT INTO buchung (raum, datum) VALUES ('E 101', '2026-12-01')")
    kaputt = V1 + ("ALTER TABLE buchung ADD COLUMN neu TEXT", "KEIN SQL")

    with pytest.raises(sqlite3.OperationalError):
        db.migrate(datei, kaputt)
    assert lesen(datei, "PRAGMA user_version") == [(1,)]
    assert "neu" not in [spalte[1] for spalte in lesen(datei, "PRAGMA table_info(buchung)")]
    assert lesen(datei, "SELECT raum FROM buchung") == [("E 101",)]


def test_neuere_datenbank_wird_abgelehnt(datei):
    db.migrate(datei, V2)

    with pytest.raises(RuntimeError, match="Version 2"):
        db.migrate(datei, V1)
    assert lesen(datei, "PRAGMA user_version") == [(2,)]


def test_connect_migriert_beim_ersten_oeffnen(data_dir):
    with db.connect() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        conn.execute("INSERT INTO buchung (raum, datum, zeitfenster) VALUES ('E 101', '2026-12-01', '08:00')")

    assert db.file() == data_dir / "app.db"
    assert lesen(data_dir / "app.db", "PRAGMA user_version") == [(2,)]
    assert lesen(data_dir / "app.db", "SELECT raum FROM buchung") == [("E 101",)]


def test_fehler_im_block_wird_zurueckgerollt(data_dir):
    with pytest.raises(ValueError), db.connect() as conn:
        conn.execute("INSERT INTO buchung (raum, datum, zeitfenster) VALUES ('E 101', '2026-12-01', '08:00')")
        raise ValueError("Abbruch nach dem Schreiben")

    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM buchung").fetchone()[0] == 0


def test_unique_verhindert_doppelbuchung(data_dir):
    sql = "INSERT INTO buchung (raum, datum, zeitfenster) VALUES (?, ?, ?)"
    with db.connect() as conn:
        conn.execute(sql, ("E 101", "2026-12-01", "08:00"))

    with pytest.raises(sqlite3.IntegrityError), db.connect() as conn:
        conn.execute(sql, ("E 101", "2026-12-01", "08:00"))

    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM buchung").fetchone()[0] == 1
