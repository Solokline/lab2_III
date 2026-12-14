"""FastAPI-сервер для приёма игровой телеметрии и сохранения в SQLite."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

DB = Path(__file__).resolve().parents[1] / "data" / "telemetry.db"


class Event(BaseModel):
    """Общая модель игрового события."""

    model_config = ConfigDict(extra="allow")

    session_id: str = Field(min_length=1)
    player_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    ts: float = Field(allow_inf_nan=False)

    level: str | None = None
    x: float | None = Field(default=None, allow_inf_nan=False)
    y: float | None = Field(default=None, allow_inf_nan=False)

    payload: dict[str, Any] = Field(default_factory=dict)


def init_db() -> None:
    """Создаёт таблицу событий и необходимые индексы."""
    DB.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                ts REAL NOT NULL,
                level TEXT,
                x REAL,
                y REAL,
                payload TEXT NOT NULL DEFAULT '{}'
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_events_session
            ON events(session_id)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_events_player
            ON events(player_id)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_events_type
            ON events(event_type)
            """
        )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Game Telemetry API",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    """Проверка доступности сервера."""
    return {"status": "ok"}


@app.post("/events", status_code=202)
def ingest(events: list[Event]) -> dict[str, int]:
    """Принимает пакет событий и сохраняет его в SQLite."""
    if not events:
        return {"accepted": 0}

    rows = []

    for event in events:
        # Неизвестные заранее дополнительные поля сохраняются
        # внутри JSON payload, а не теряются.
        payload = dict(event.model_extra or {})
        payload.update(event.payload)

        rows.append(
            (
                event.session_id,
                event.player_id,
                event.event_type,
                event.ts,
                event.level,
                event.x,
                event.y,
                json.dumps(payload, ensure_ascii=False),
            )
        )

    with sqlite3.connect(DB) as connection:
        connection.executemany(
            """
            INSERT INTO events (
                session_id,
                player_id,
                event_type,
                ts,
                level,
                x,
                y,
                payload
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    return {"accepted": len(rows)}
