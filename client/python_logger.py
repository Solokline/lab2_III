"""Клиентский логгер игровой телеметрии.

Поддерживает запись событий в JSON Lines и отправку батчами
на FastAPI-сервер. Режим симуляции создаёт воспроизводимый
набор игровых сессий для проверки аналитики.
"""

import argparse
import json
import random
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

SERVER = "http://localhost:8000/events"
OUT = Path(__file__).resolve().parents[1] / "data" / "events.jsonl"

PLAYERS = [f"p{i}" for i in range(1, 9)]
LEVELS = ("L1", "L2")
DEATH_CAUSES = ("spikes", "enemy", "fall", "trap")


class TelemetryLogger:
    """Буферизует события, сохраняет их в JSONL и отправляет серверу."""

    def __init__(
        self,
        player_id: str,
        batch_size: int = 20,
        send_http: bool = True,
    ):
        if batch_size < 1:
            raise ValueError("batch_size должен быть положительным числом.")

        self.session_id = uuid.uuid4().hex
        self.player_id = player_id
        self.batch_size = batch_size
        self.send_http = send_http
        self.buffer: list[dict] = []

        OUT.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        event_type: str,
        timestamp: float | None = None,
        **kw,
    ) -> None:
        """Добавляет игровое событие в буфер."""
        event = {
            **kw,
            "session_id": self.session_id,
            "player_id": self.player_id,
            "event_type": event_type,
            "ts": time.time() if timestamp is None else float(timestamp),
        }

        self.buffer.append(event)

        if len(self.buffer) >= self.batch_size:
            self.flush()

    def flush(self) -> None:
        """Сохраняет накопленные события и отправляет их серверу."""
        if not self.buffer:
            return

        batch = self.buffer

        with OUT.open("a", encoding="utf-8") as file:
            for event in batch:
                file.write(json.dumps(event, ensure_ascii=False) + "\n")

        self.buffer = []

        if self.send_http:
            try:
                response = requests.post(
                    SERVER,
                    json=batch,
                    timeout=5,
                )
                response.raise_for_status()
            except requests.RequestException as exc:
                print(f"Ошибка отправки телеметрии: {exc}")
                print("События сохранены локально в JSONL.")


def _build_schedule(n_sessions: int) -> list[tuple[str, int]]:
    """Распределяет сессии игроков по календарным дням.

    Первые 8 сессий формируют стартовую когорту.
    5 из 8 игроков возвращаются на следующий день.
    Остальные дополнительные сессии распределяются
    по более поздним дням.
    """
    schedule = [(player_id, 0) for player_id in PLAYERS]

    schedule.extend((player_id, 1) for player_id in PLAYERS[:5])

    for index in range(n_sessions - len(schedule)):
        player_id = PLAYERS[(index * 3 + 5) % len(PLAYERS)]
        day_offset = 2 + index // len(PLAYERS)
        schedule.append((player_id, day_offset))

    return schedule


def simulate(
    n_sessions: int,
    seed: int = 42,
    start_date: str = "2026-12-01",
    send_http: bool = True,
) -> None:
    """Создаёт синтетические игровые сессии.

    Для D1 Retention используются 8 игроков:
    5 возвращаются на следующий календарный день.

    Для проверки остальных метрик генерируются смерти,
    контрольные точки, завершения уровней и окончания сессий.
    """
    if n_sessions < 20:
        raise ValueError("Для выполнения требования лабораторной необходимо сгенерировать не менее 20 сессий.")

    try:
        base_date = date.fromisoformat(start_date)
    except ValueError as exc:
        raise ValueError("Дата должна иметь формат YYYY-MM-DD.") from exc

    rng = random.Random(seed)
    schedule = _build_schedule(n_sessions)
    day_slots: dict[int, int] = {}

    for session_index, (player_id, day_offset) in enumerate(schedule):
        slot = day_slots.get(day_offset, 0)
        day_slots[day_offset] = slot + 1

        session_date = base_date + timedelta(days=day_offset)

        start_datetime = datetime(
            session_date.year,
            session_date.month,
            session_date.day,
            9,
            0,
            tzinfo=timezone.utc,
        ) + timedelta(minutes=slot * 35 + rng.randint(0, 10))

        start_ts = start_datetime.timestamp()
        current_ts = start_ts
        current_level = "L1"

        logger = TelemetryLogger(
            player_id=player_id,
            send_http=send_http,
        )

        # Начало сессии.
        logger.log(
            "session_start",
            timestamp=current_ts,
            level="L1",
        )

        # Смерти на первом уровне.
        for _ in range(rng.randint(1, 3)):
            current_ts += rng.uniform(15, 45)

            logger.log(
                "death",
                timestamp=current_ts,
                level="L1",
                x=round(rng.uniform(0, 100), 2),
                y=round(rng.uniform(0, 100), 2),
                cause=rng.choice(DEATH_CAUSES),
            )

        # Часть игроков достигает контрольной точки.
        has_checkpoint = session_index % 5 != 0

        # Часть игроков завершает уровень после checkpoint.
        has_completed = has_checkpoint and session_index % 3 != 0

        if has_checkpoint:
            current_ts += rng.uniform(15, 35)

            logger.log(
                "checkpoint",
                timestamp=current_ts,
                level="L1",
                x=round(rng.uniform(0, 100), 2),
                y=round(rng.uniform(0, 100), 2),
            )

        if has_completed:
            current_ts += rng.uniform(30, 90)

            logger.log(
                "level_complete",
                timestamp=current_ts,
                level="L1",
                time_s=round(current_ts - start_ts, 2),
            )

            current_level = "L2"

            # Смерти на втором уровне.
            if session_index % 4 == 0:
                current_ts += rng.uniform(15, 30)

                logger.log(
                    "death",
                    timestamp=current_ts,
                    level="L2",
                    x=round(rng.uniform(0, 100), 2),
                    y=round(rng.uniform(0, 100), 2),
                    cause=rng.choice(DEATH_CAUSES),
                )

        # Завершение сессии.
        current_ts += rng.uniform(20, 80)

        logger.log(
            "session_end",
            timestamp=current_ts,
            level=current_level,
            reason="completed" if has_completed else "quit",
        )

        logger.flush()

    print(f"Сгенерировано сессий: {n_sessions}")
    print(f"Количество игроков: {len(PLAYERS)}")
    print("Игроков, вернувшихся на D1: 5 из 8 (62.5%)")
    print(f"Период данных: {base_date} — {base_date + timedelta(days=max(day for _, day in schedule))}")
    print(f"Файл событий: {OUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Клиентский логгер игровой телеметрии.")

    parser.add_argument(
        "--simulate",
        type=int,
        default=0,
        help="Количество синтетических игровых сессий (минимум 20).",
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Seed генератора случайных данных.",
    )

    parser.add_argument(
        "--start-date",
        default="2026-12-01",
        help="Дата первой группы сессий в формате YYYY-MM-DD.",
    )

    parser.add_argument(
        "--no-http",
        action="store_true",
        help="Сохранить данные только в JSONL, не отправляя их серверу.",
    )

    args = parser.parse_args()

    if args.simulate:
        try:
            simulate(
                n_sessions=args.simulate,
                seed=args.seed,
                start_date=args.start_date,
                send_http=not args.no_http,
            )
        except ValueError as exc:
            parser.error(str(exc))
    else:
        parser.print_help()
