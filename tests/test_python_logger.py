import json

import pandas as pd
import pytest

import client.python_logger as python_logger
from analysis.analyze import retention, session_length


def test_simulate_generates_valid_telemetry(tmp_path, monkeypatch):
    output = tmp_path / "events.jsonl"
    monkeypatch.setattr(python_logger, "OUT", output)

    python_logger.simulate(
        n_sessions=20,
        seed=42,
        start_date="2026-12-01",
        send_http=False,
    )

    records = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]

    df = pd.DataFrame(records)

    assert df["session_id"].nunique() == 20
    assert df["player_id"].nunique() == 8

    assert {"session_start", "session_end", "death", "checkpoint", "level_complete"} <= set(df["event_type"])

    assert {"L1", "L2"} <= set(df.loc[df["event_type"] == "death", "level"])

    assert len(session_length(df)) == 20
    assert retention(df) == 0.625


def test_simulate_requires_at_least_twenty_sessions():
    with pytest.raises(ValueError, match="не менее 20"):
        python_logger.simulate(
            n_sessions=10,
            send_http=False,
        )


def test_simulated_events_have_valid_order(tmp_path, monkeypatch):
    output = tmp_path / "events.jsonl"
    monkeypatch.setattr(python_logger, "OUT", output)

    python_logger.simulate(
        n_sessions=20,
        seed=42,
        send_http=False,
    )

    df = pd.read_json(output, lines=True)

    for _, session in df.groupby("session_id"):
        assert session.iloc[0]["event_type"] == "session_start"
        assert session.iloc[-1]["event_type"] == "session_end"
        assert session["ts"].is_monotonic_increasing
