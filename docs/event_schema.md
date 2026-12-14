
# Схема событий игровой телеметрии

## 1. Общая структура события

Все игровые события передаются серверу в формате JSON.

Каждое событие содержит следующие обязательные поля:

| Поле | Тип | Описание |
|---|---|---|
| session_id | string | Уникальный идентификатор игровой сессии |
| player_id | string | Идентификатор игрока |
| event_type | string | Тип игрового события |
| ts | number | Время регистрации события в формате Unix Timestamp (UTC) |
| level | string | Название игрового уровня |
| x | number | Координата X игрового объекта |
| y | number | Координата Y игрового объекта |
| payload | object | Дополнительные параметры события |

Поля level, x и y используются в зависимости от типа события. Для событий, не требующих координат, они могут отсутствовать.

## 2. Типы событий

### 2.1. session_start

Регистрируется при начале игровой сессии.

Обязательные поля:
- session_id;
- player_id;
- event_type;
- ts.

Дополнительное поле:
- level.

Пример:

```json
{
  "session_id": "a1f3",
  "player_id": "p5",
  "event_type": "session_start",
  "ts": 1727080000.0,
  "level": "L1"
}
```

### 2.2. death

Регистрируется при гибели игрока.

Дополнительные поля:
- level;
- x;
- y;
- cause — причина гибели.

Пример:

```json
{
  "session_id": "a1f3",
  "player_id": "p5",
  "event_type": "death",
  "ts": 1727080042.5,
  "level": "L1",
  "x": 12.4,
  "y": 3.1,
  "cause": "spikes"
}
```

### 2.3. checkpoint

Регистрируется при достижении игроком контрольной точки.

Дополнительные поля:
- level;
- x;
- y.

Пример:

```json
{
  "session_id": "a1f3",
  "player_id": "p5",
  "event_type": "checkpoint",
  "ts": 1727080090.1,
  "level": "L1",
  "x": 40.0,
  "y": 5.0
}
```

### 2.4. level_complete

Регистрируется при успешном завершении уровня.

Дополнительные поля:
- level;
- time_s — время прохождения уровня в секундах.

Пример:

```json
{
  "session_id": "a1f3",
  "player_id": "p5",
  "event_type": "level_complete",
  "ts": 1727080155.0,
  "level": "L1",
  "time_s": 155.0
}
```

### 2.5. session_end

Регистрируется при завершении игровой сессии.

Дополнительные поля:
- level;
- reason — причина завершения сессии.

Пример:

```json
{
  "session_id": "a1f3",
  "player_id": "p5",
  "event_type": "session_end",
  "ts": 1727080300.0,
  "level": "L2",
  "reason": "quit"
}
```

## 3. Хранение событий

Сервер принимает события через HTTP POST по адресу `/events`.

Для хранения используется SQLite.

Таблица events имеет следующую структуру:

| Поле | Тип SQLite | Назначение |
|---|---|---|
| id | INTEGER | Первичный ключ |
| session_id | TEXT | Идентификатор сессии |
| player_id | TEXT | Идентификатор игрока |
| event_type | TEXT | Тип события |
| ts | REAL | Время регистрации |
| level | TEXT | Игровой уровень |
| x | REAL | Координата X |
| y | REAL | Координата Y |
| payload | TEXT | Дополнительные данные в JSON |

Дополнительные параметры событий, например cause, time_s и reason, сохраняются в поле payload.

Идентификаторы игроков и сессий используются как логические связи между событиями. Отдельные таблицы игроков и сессий в текущей реализации не создаются.

## 4. Передача данных

Клиенты Unity и Python передают события серверу пакетами в формате JSON.

Endpoint:

`POST /events`

Заголовок:

`Content-Type: application/json`

Пример ответа сервера:

```json
{
  "accepted": 5
}
```

## 5. ER-диаграмма логической структуры

```mermaid
erDiagram
    PLAYER ||--o{ SESSION : has
    SESSION ||--o{ EVENT : contains

    PLAYER {
        string player_id
    }

    SESSION {
        string session_id
        string player_id
    }

    EVENT {
        int id
        string session_id
        string player_id
        string event_type
        float ts
        string level
        float x
        float y
        json payload
    }
```

Диаграмма отражает логические связи между игроками, сессиями и событиями. Фактически в SQLite они представлены одной таблицей events.
