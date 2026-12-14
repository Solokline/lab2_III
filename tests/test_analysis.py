import pandas as pd

import analysis.analyze as analytics
from analysis.analyze import (
    available_levels,
    completion_rate,
    conversion_funnel,
    death_heatmap,
    retention,
    session_length,
)


def _timestamp(value: str) -> float:
    return pd.Timestamp(value, tz="UTC").timestamp()


def test_session_length_uses_start_and_end_events():
    df = pd.DataFrame(
        [
            {"session_id": "s1", "event_type": "session_start", "ts": 0},
            {"session_id": "s1", "event_type": "death", "ts": 10},
            {"session_id": "s1", "event_type": "session_end", "ts": 60},
            {"session_id": "s2", "event_type": "session_start", "ts": 100},
            {"session_id": "s3", "event_type": "session_end", "ts": 200},
        ]
    )

    result = session_length(df)

    assert len(result) == 1
    assert result["s1"] == 60.0


def test_retention_calculates_d1():
    df = pd.DataFrame(
        [
            {
                "session_id": "s1",
                "player_id": "p1",
                "event_type": "session_start",
                "ts": _timestamp("2025-01-01 10:00:00"),
            },
            {
                "session_id": "s2",
                "player_id": "p1",
                "event_type": "session_start",
                "ts": _timestamp("2025-01-02 12:00:00"),
            },
            {
                "session_id": "s3",
                "player_id": "p2",
                "event_type": "session_start",
                "ts": _timestamp("2025-01-01 10:00:00"),
            },
            {
                "session_id": "s4",
                "player_id": "p2",
                "event_type": "session_start",
                "ts": _timestamp("2025-01-03 12:00:00"),
            },
            {
                "session_id": "s5",
                "player_id": "p3",
                "event_type": "session_start",
                "ts": _timestamp("2025-01-02 10:00:00"),
            },
        ]
    )

    assert retention(df) == 1 / 3


def test_conversion_funnel_requires_correct_event_order():
    df = pd.DataFrame(
        [
            {"session_id": "s1", "event_type": "session_start", "ts": 0},
            {"session_id": "s1", "event_type": "checkpoint", "ts": 20},
            {"session_id": "s1", "event_type": "level_complete", "ts": 50},
            {"session_id": "s2", "event_type": "session_start", "ts": 100},
            {"session_id": "s2", "event_type": "checkpoint", "ts": 130},
            {"session_id": "s2", "event_type": "level_complete", "ts": 120},
            {"session_id": "s3", "event_type": "session_start", "ts": 200},
            {"session_id": "s3", "event_type": "level_complete", "ts": 250},
            {"session_id": "s4", "event_type": "session_start", "ts": 300},
        ]
    )

    funnel = conversion_funnel(df)

    assert funnel["sessions"].tolist() == [4, 2, 1]
    assert funnel.iloc[1]["conversion_from_previous"] == 0.5
    assert funnel.iloc[2]["conversion_from_previous"] == 0.5
    assert completion_rate(df) == 0.25


def test_conversion_funnel_returns_zero_for_empty_data():
    df = pd.DataFrame(columns=["session_id", "event_type", "ts"])

    funnel = conversion_funnel(df)

    assert funnel["sessions"].tolist() == [0, 0, 0]
    assert completion_rate(df) == 0.0


def test_death_heatmap_generates_separate_level_panels(tmp_path, monkeypatch):
    monkeypatch.setattr(analytics, "RES", tmp_path)

    df = pd.DataFrame(
        [
            {
                "session_id": "s1",
                "event_type": "death",
                "ts": 1,
                "level": "L1",
                "x": 10,
                "y": 20,
            },
            {
                "session_id": "s2",
                "event_type": "death",
                "ts": 2,
                "level": "L2",
                "x": 30,
                "y": 40,
            },
        ]
    )

    result = death_heatmap(df)

    assert result.exists()
    assert available_levels(df) == ["L1", "L2"]


def test_death_heatmap_can_filter_one_level(tmp_path, monkeypatch):
    monkeypatch.setattr(analytics, "RES", tmp_path)

    df = pd.DataFrame(
        [
            {
                "session_id": "s1",
                "event_type": "death",
                "ts": 1,
                "level": "L1",
                "x": 10,
                "y": 20,
            },
            {
                "session_id": "s2",
                "event_type": "death",
                "ts": 2,
                "level": "L2",
                "x": 30,
                "y": 40,
            },
        ]
    )

    result = death_heatmap(df, level="L1")

    assert result.exists()
    assert result.name == "death_heatmap_L1.png"
