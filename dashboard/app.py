
"""Интерактивный дашборд игровой телеметрии."""

import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import streamlit as st

from analysis.analyze import (
    available_levels,
    conversion_funnel,
    death_heatmap,
    load,
    retention,
    session_length,
)

st.set_page_config(
    page_title="Игровая телеметрия",
    page_icon="📊",
    layout="wide",
)

ROOT = Path(__file__).resolve().parents[1]

st.title("Аналитика игровой телеметрии")
st.caption("Сбор, анализ и визуализация игровых событий")


# --------------------------------------------------
# Загрузка данных
# --------------------------------------------------

try:
    df = load()
except (sqlite3.Error, OSError) as exc:
    st.error(f"Не удалось загрузить базу данных: {exc}")
    st.stop()

if df.empty:
    st.warning(
        "База данных пока не содержит событий. "
        "Сначала запустите генерацию или сбор телеметрии."
    )
    st.stop()

if "player_id" not in df.columns or "level" not in df.columns:
    st.error("В базе данных отсутствуют необходимые поля.")
    st.stop()


# --------------------------------------------------
# Фильтр
# --------------------------------------------------

st.sidebar.header("Фильтры")

levels = available_levels(df)

selected_level = st.sidebar.selectbox(
    "Игровой уровень",
    options=["Все уровни", *levels],
)

st.sidebar.caption(
    "Фильтр уровня применяется к тепловой карте смертей. "
    "Остальные метрики рассчитываются по всем сессиям."
)


# --------------------------------------------------
# Основные показатели
# --------------------------------------------------

lengths = session_length(df)
funnel = conversion_funnel(df)
d1_retention = retention(df)

total_sessions = df["session_id"].nunique()
total_players = df["player_id"].nunique()
total_events = len(df)

median_length = lengths.median() if not lengths.empty else 0
completion = (
    float(funnel.iloc[-1]["conversion_from_start"])
    if not funnel.empty
    else 0
)

st.subheader("Основные показатели")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Игровые сессии", total_sessions)
c2.metric("Игроки", total_players)
c3.metric("D1 Retention", f"{d1_retention:.1%}")
c4.metric("Завершение уровней", f"{completion:.1%}")

c5, c6 = st.columns(2)

c5.metric("Всего событий", total_events)
c6.metric("Медианная длина сессии", f"{median_length:.1f} сек.")

st.divider()


# --------------------------------------------------
# 1. Длительность игровых сессий
# --------------------------------------------------

st.subheader("1. Распределение длительности сессий")

if lengths.empty:
    st.info("Недостаточно данных о завершённых игровых сессиях.")
else:
    fig, ax = plt.subplots(figsize=(10, 4))

    ax.hist(lengths, bins="auto", edgecolor="black")

    ax.set_xlabel("Длительность, секунд")
    ax.set_ylabel("Количество сессий")
    ax.set_title("Гистограмма длительности игровых сессий")

    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    statistics = lengths.describe()

    stat1, stat2, stat3 = st.columns(3)
    stat1.metric("Среднее", f"{statistics['mean']:.1f} сек.")
    stat2.metric("Медиана", f"{statistics['50%']:.1f} сек.")
    stat3.metric("Максимум", f"{statistics['max']:.1f} сек.")


st.divider()


# --------------------------------------------------
# 2. D1 Retention
# --------------------------------------------------

st.subheader("2. Удержание игроков (D1 Retention)")

returned_players = round(d1_retention * total_players)

ret_col1, ret_col2 = st.columns(2)

with ret_col1:
    st.metric(
        "Вернувшиеся игроки",
        f"{returned_players} из {total_players}",
    )

with ret_col2:
    st.metric(
        "D1 Retention",
        f"{d1_retention:.2%}",
    )

st.caption(
    "D1 Retention показывает долю игроков, которые начали "
    "новую игровую сессию на следующий календарный день "
    "после своей первой сессии."
)


st.divider()


# --------------------------------------------------
# 3. Тепловая карта смертей
# --------------------------------------------------

st.subheader("3. Тепловая карта смертей")

level_argument = None if selected_level == "Все уровни" else selected_level

heatmap_path = death_heatmap(
    df,
    level=level_argument,
)

if heatmap_path.exists():
    st.image(
        str(heatmap_path),
        caption=(
            "Распределение смертей по координатам "
            f"({selected_level})"
        ),
        use_container_width=True,
    )

death_events = df[df["event_type"] == "death"].copy()

if selected_level != "Все уровни":
    death_events = death_events[
        death_events["level"].astype(str) == selected_level
    ]

st.metric("Количество смертей в выборке", len(death_events))

st.caption(
    "Чем больше концентрация событий в определённой области, "
    "тем чаще игроки погибают в соответствующей части уровня."
)


st.divider()


# --------------------------------------------------
# 4. Воронка конверсии
# --------------------------------------------------

st.subheader("4. Воронка прохождения уровня")

st.caption(
    "Отображает переходы между началом сессии, "
    "достижением контрольной точки и завершением уровня."
)

chart_data = funnel.set_index("stage")["sessions"]

st.bar_chart(
    chart_data,
    horizontal=False,
)

display_funnel = funnel[
    [
        "stage",
        "sessions",
        "conversion_from_previous",
        "conversion_from_start",
    ]
].copy()

display_funnel.columns = [
    "Этап",
    "Количество сессий",
    "Конверсия от предыдущего этапа",
    "Конверсия от начала",
]

display_funnel["Конверсия от предыдущего этапа"] = (
    display_funnel["Конверсия от предыдущего этапа"].map(
        lambda value: f"{value:.2%}"
    )
)

display_funnel["Конверсия от начала"] = (
    display_funnel["Конверсия от начала"].map(
        lambda value: f"{value:.2%}"
    )
)

st.dataframe(
    display_funnel,
    use_container_width=True,
    hide_index=True,
)


st.divider()

st.caption(
    "Источник данных: SQLite / data/telemetry.db. "
    "Дашборд отображает результаты обработки игровой телеметрии."
)
