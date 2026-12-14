"""Расчёт метрик игровой телеметрии и построение графиков."""

import math
import re
import sqlite3
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd

matplotlib.use("Agg")


ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "telemetry.db"
RES = ROOT / "results"
RES.mkdir(exist_ok=True)


def load() -> pd.DataFrame:
    """Загружает события из SQLite."""
    with sqlite3.connect(DB) as connection:
        return pd.read_sql_query("SELECT * FROM events", connection)


def _prepare_events(df: pd.DataFrame) -> pd.DataFrame:
    """Проверяет обязательные поля и приводит временные метки к числовому виду."""
    required = {"session_id", "event_type", "ts"}
    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"В таблице отсутствуют обязательные поля: {sorted(missing)}")

    events = df.copy()
    events["ts"] = pd.to_numeric(events["ts"], errors="coerce")
    events = events.dropna(subset=["session_id", "event_type", "ts"])

    return events


def session_length(df: pd.DataFrame) -> pd.Series:
    """
    Рассчитывает длительность сессии по событиям session_start и session_end.

    Сессии без одного из двух событий не учитываются.
    """
    events = _prepare_events(df)

    starts = events.loc[events["event_type"] == "session_start"].groupby("session_id")["ts"].min()

    ends = events.loc[events["event_type"] == "session_end"].groupby("session_id")["ts"].max()

    lengths = (ends - starts).dropna()
    lengths = lengths[lengths >= 0]

    return lengths.astype(float).rename("length_s")


def retention(df: pd.DataFrame) -> float:
    """
    Рассчитывает D1 Retention.

    Игрок считается вернувшимся, если начал хотя бы одну новую
    сессию на следующий календарный день после своей первой сессии.

    Календарные даты определяются в UTC.
    """
    if "player_id" not in df.columns:
        raise ValueError("Для расчёта Retention необходимо поле player_id.")

    events = _prepare_events(df)

    starts = (
        events.loc[
            events["event_type"] == "session_start",
            ["player_id", "ts"],
        ]
        .dropna(subset=["player_id"])
        .copy()
    )

    if starts.empty:
        return 0.0

    starts["session_day"] = pd.to_datetime(
        starts["ts"],
        unit="s",
        utc=True,
        errors="coerce",
    ).dt.normalize()

    starts = starts.dropna(subset=["session_day"])

    if starts.empty:
        return 0.0

    days_by_player = {player_id: set(group["session_day"]) for player_id, group in starts.groupby("player_id")}

    first_days = {player_id: min(days) for player_id, days in days_by_player.items() if days}

    if not first_days:
        return 0.0

    returned = sum(
        first_day + pd.Timedelta(days=1) in days_by_player[player_id] for player_id, first_day in first_days.items()
    )

    return returned / len(first_days)


def available_levels(df: pd.DataFrame) -> list[str]:
    """Возвращает список уровней, присутствующих в событиях."""
    if "level" not in df.columns:
        raise ValueError("В таблице отсутствует поле level.")

    levels = df["level"].dropna().astype(str).unique()
    return sorted(levels.tolist())


def _draw_death_heatmap(
    ax: plt.Axes,
    deaths: pd.DataFrame,
    title: str,
) -> None:
    """Рисует тепловую карту смертей на заданной области графика."""
    coordinates = deaths[["x", "y"]].copy()

    coordinates["x"] = pd.to_numeric(coordinates["x"], errors="coerce")
    coordinates["y"] = pd.to_numeric(coordinates["y"], errors="coerce")
    coordinates = coordinates.dropna(subset=["x", "y"])

    ax.set_title(title)
    ax.set_xlabel("X")
    ax.set_ylabel("Y")

    if coordinates.empty:
        ax.text(
            0.5,
            0.5,
            "Нет данных о смертях",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )
        return

    histogram = ax.hist2d(
        coordinates["x"],
        coordinates["y"],
        bins=10,
    )

    ax.figure.colorbar(histogram[3], ax=ax, label="Количество смертей")


def _safe_filename(value: str) -> str:
    """Преобразует название уровня в безопасное имя файла."""
    result = re.sub(r"[^a-zA-Z0-9_-]+", "_", value)
    return result.strip("_") or "unknown"


def death_heatmap(df: pd.DataFrame, level: str | None = None) -> Path:
    """
    Строит тепловую карту смертей.

    Если level не указан, каждый уровень отображается
    в отдельной области одного изображения.
    Если level указан, строится карта только для него.
    """
    required = {"level", "x", "y"}
    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"Для построения heatmap отсутствуют поля: {sorted(missing)}")

    events = _prepare_events(df)

    deaths = events.loc[events["event_type"] == "death"].copy()
    deaths["level"] = deaths["level"].fillna("Unknown").astype(str)

    if level is not None:
        selected_levels = [str(level)]
        output = RES / f"death_heatmap_{_safe_filename(str(level))}.png"
    else:
        selected_levels = sorted(deaths["level"].unique().tolist())
        output = RES / "death_heatmap.png"

        if not selected_levels:
            selected_levels = ["No data"]

    columns = min(2, len(selected_levels))
    rows = math.ceil(len(selected_levels) / columns)

    figure, axes = plt.subplots(
        rows,
        columns,
        figsize=(6 * columns, 4 * rows),
        squeeze=False,
    )

    for ax, current_level in zip(axes.flat, selected_levels, strict=False):
        if current_level == "No data":
            selected = deaths.iloc[0:0]
        else:
            selected = deaths.loc[deaths["level"] == current_level]

        title = f"Уровень: {current_level}" if current_level != "No data" else "Тепловая карта смертей"

        _draw_death_heatmap(ax, selected, title)

    for ax in list(axes.flat)[len(selected_levels) :]:
        ax.set_visible(False)

    figure.tight_layout()
    RES.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=150, bbox_inches="tight")
    plt.close(figure)

    return output


def conversion_funnel(df: pd.DataFrame) -> pd.DataFrame:
    """
    Рассчитывает воронку:
    session_start -> checkpoint -> level_complete.

    Учитываются только события в правильном временном порядке
    внутри одной сессии.
    """
    events = _prepare_events(df)

    started = 0
    reached_checkpoint = 0
    completed = 0

    for _, session in events.groupby("session_id"):
        start_times = session.loc[
            session["event_type"] == "session_start",
            "ts",
        ]

        if start_times.empty:
            continue

        started += 1
        start_time = start_times.min()

        checkpoint_times = session.loc[
            (session["event_type"] == "checkpoint") & (session["ts"] >= start_time),
            "ts",
        ]

        if checkpoint_times.empty:
            continue

        reached_checkpoint += 1
        checkpoint_time = checkpoint_times.min()

        completion_times = session.loc[
            (session["event_type"] == "level_complete") & (session["ts"] >= checkpoint_time),
            "ts",
        ]

        if not completion_times.empty:
            completed += 1

    checkpoint_rate = reached_checkpoint / started if started else 0.0

    completion_after_checkpoint = completed / reached_checkpoint if reached_checkpoint else 0.0

    completion_from_start = completed / started if started else 0.0

    return pd.DataFrame(
        [
            {
                "stage": "session_start",
                "sessions": started,
                "conversion_from_previous": 1.0 if started else 0.0,
                "conversion_from_start": 1.0 if started else 0.0,
            },
            {
                "stage": "checkpoint",
                "sessions": reached_checkpoint,
                "conversion_from_previous": checkpoint_rate,
                "conversion_from_start": checkpoint_rate,
            },
            {
                "stage": "level_complete",
                "sessions": completed,
                "conversion_from_previous": completion_after_checkpoint,
                "conversion_from_start": completion_from_start,
            },
        ]
    )


def completion_rate(df: pd.DataFrame) -> float:
    """Возвращает долю стартовавших сессий, завершивших всю воронку."""
    funnel = conversion_funnel(df)
    return float(funnel.iloc[-1]["conversion_from_start"])


def _save_session_length_histogram(lengths: pd.Series) -> Path:
    """Сохраняет гистограмму длительности игровых сессий."""
    figure, ax = plt.subplots(figsize=(8, 5))

    if lengths.empty:
        ax.text(
            0.5,
            0.5,
            "Нет завершённых сессий",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )
    else:
        ax.hist(lengths, bins="auto", edgecolor="black")

    ax.set_title("Распределение длительности игровых сессий")
    ax.set_xlabel("Длительность, секунд")
    ax.set_ylabel("Количество сессий")

    figure.tight_layout()

    output = RES / "session_length_histogram.png"
    figure.savefig(output, dpi=150)
    plt.close(figure)

    return output


if __name__ == "__main__":
    df = load()

    RES.mkdir(parents=True, exist_ok=True)

    lengths = session_length(df)
    funnel = conversion_funnel(df)
    d1 = retention(df)

    print(f"Количество сессий с началом и завершением: {len(lengths)}")

    if not lengths.empty:
        print(f"Средняя длина сессии: {lengths.mean():.1f} с")
        print(f"Медианная длина сессии: {lengths.median():.1f} с")
    else:
        print("Нет завершённых сессий для расчёта длительности.")

    print(f"D1 Retention: {d1:.2%}")
    print("\nВоронка конверсии:")
    print(funnel.to_string(index=False))

    lengths.rename_axis("session_id").reset_index().to_csv(
        RES / "session_length.csv",
        index=False,
    )

    lengths.describe().to_csv(RES / "session_length_summary.csv")

    funnel.to_csv(RES / "conversion_funnel.csv", index=False)

    print("\nГрафики:")

    print("Гистограмма:", _save_session_length_histogram(lengths))
    print("Heatmap:", death_heatmap(df))
