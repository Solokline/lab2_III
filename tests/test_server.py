import json
import sqlite3

import server.app as telemetry_server


def test_init_db_creates_events_table(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(telemetry_server, "DB", db_path)

    telemetry_server.init_db()

    with sqlite3.connect(db_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(events)")}

    assert {
        "id",
        "session_id",
        "player_id",
        "event_type",
        "ts",
        "level",
        "x",
        "y",
        "payload",
    } <= columns


def test_ingest_stores_events_and_extra_fields(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(telemetry_server, "DB", db_path)

    telemetry_server.init_db()

    events = [
        telemetry_server.Event(
            session_id="s1",
            player_id="p1",
            event_type="death",
            ts=100.0,
            level="L1",
            x=12.4,
            y=3.1,
            cause="spikes",
        ),
        telemetry_server.Event(
            session_id="s1",
            player_id="p1",
            event_type="level_complete",
            ts=155.0,
            level="L1",
            time_s=55.0,
        ),
    ]

    result = telemetry_server.ingest(events)

    assert result == {"accepted": 2}

    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute("SELECT * FROM events ORDER BY id").fetchall()

    assert len(rows) == 2

    assert rows[0]["event_type"] == "death"
    assert rows[0]["x"] == 12.4
    assert json.loads(rows[0]["payload"])["cause"] == "spikes"

    assert rows[1]["event_type"] == "level_complete"
    assert json.loads(rows[1]["payload"])["time_s"] == 55.0


def test_ingest_preserves_custom_payload(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(telemetry_server, "DB", db_path)

    telemetry_server.init_db()

    event = telemetry_server.Event(
        session_id="s2",
        player_id="p2",
        event_type="checkpoint",
        ts=200.0,
        payload={"checkpoint_id": "cp_01"},
    )

    result = telemetry_server.ingest([event])

    assert result == {"accepted": 1}

    with sqlite3.connect(db_path) as connection:
        payload = connection.execute("SELECT payload FROM events").fetchone()[0]

    assert json.loads(payload) == {"checkpoint_id": "cp_01"}


def test_ingest_empty_batch():
    assert telemetry_server.ingest([]) == {"accepted": 0}
