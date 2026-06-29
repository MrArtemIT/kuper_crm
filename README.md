# kuper_crm — интеграция hh.ru → Kuper CRM

Сервис автоматической передачи кандидатов с hh.ru в CRM Купера (Сбермаркет) через Partner Leads API. Непрерывно опрашивает hh.ru по нескольким аккаунтам, дедуплицирует кандидатов и отправляет новых лидов в Купер.

## Как работает

```
hh.ru (несколько аккаунтов)  →  дедупликация (SQLite)  →  Kuper Partner Leads API
```

`main.py` запускает бесконечный цикл:
1. Загружает аккаунты из `accounts.csv` и маппинг городов из `cities.txt`.
2. Каждые `POLL_INTERVAL_SECONDS` секунд опрашивает hh.ru по каждому аккаунту.
3. Отсеивает уже отправленных кандидатов через локальную БД дедупликации.
4. Маппит город кандидата в `city_id` Купера и вакансию в `VacancyId`.
5. Отправляет новых кандидатов в Купер (`POST /partner-candidate/v2/leads/import`).
6. Корректно завершается по `Ctrl+C` / `SIGTERM` после текущего цикла.

## Стек

Python 3.9+, `httpx`, `pydantic` / `pydantic-settings`, `aiosqlite`, `python-dotenv`. Асинхронный (`asyncio`).

## Структура

```
kuper_crm/
├── main.py              # точка входа: цикл опроса
├── migrate_csv.py       # миграция старого формата "login:pass.csv" → accounts.csv
├── accounts.csv         # аккаунты hh.ru + Kuper (НЕ в git — см. accounts.csv.example)
├── cities.txt           # маппинг названий городов → city_id Купера
├── .env                 # общие настройки (НЕ в git — см. .env.example)
└── src/
    ├── config.py        # Pydantic Settings (читает .env)
    ├── accounts.py      # загрузка аккаунтов из CSV
    ├── city_mapping.py  # загрузка маппинга городов
    ├── hh_client.py     # HTTP-клиент hh.ru API
    ├── hh_provider.py   # логика одного цикла опроса
    ├── kuper_client.py  # HTTP-клиент Kuper API (httpx, Basic Auth)
    ├── storage.py       # SQLite-дедупликация отправленных кандидатов
    └── models.py        # Pydantic-модели (Candidate, Utm, VacancyId, …)
```

## Установка и запуск

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env                     # заполните общие настройки
cp accounts.csv.example accounts.csv     # заполните аккаунты

python main.py
```

## Конфигурация

### `.env` (общие настройки)

| Переменная | Описание |
|------------|----------|
| `KUPER_BASE_URL` | `https://crm-gw.sbermarket.ru` (prod) или stage |
| `UTM_MEDIUM` | обычно `cpa` |
| `UTM_CAMPAIGN` / `UTM_TERM` / `UTM_CONTENT` | опционально |
| `ACCOUNTS_CSV` | путь к файлу аккаунтов (по умолчанию `accounts.csv`) |
| `DB_PATH` | путь к БД дедупликации (по умолчанию `data/sent.db`) |
| `CITIES_PATH` | путь к маппингу городов (по умолчанию `cities.txt`) |
| `POLL_INTERVAL_SECONDS` | интервал опроса hh.ru, сек (по умолчанию 300) |

> **Важно:** `utm_source` каждого кандидата должен совпадать с `kuper_username` аккаунта — иначе Купер вернёт `invalid utm_source`.

### `accounts.csv`

Колонки: `name, hh_login, hh_password, hh_client_id, hh_client_secret, kuper_username, kuper_password`. Шаблон — `accounts.csv.example`.

> ⚠️ `accounts.csv` содержит учётные данные и в репозиторий не коммитится (`.gitignore`).

## Kuper Partner Leads API

- Документация: https://docs.kuper.ru/api-products/other/partner-leads/swagger
- Аутентификация: HTTP Basic Auth
- Импорт кандидатов: `POST /partner-candidate/v2/leads/import` (до 300 за запрос)
- Проверка статуса: `POST /partner-candidate/v1/leads/check` (до 1000 за запрос)

### VacancyId (enum)

| Значение | ID | Описание |
|----------|----|----------|
| PICKER | 2 | Сборщик заказов |
| DRIVER_COURIER | 3 | Водитель-курьер |
| FOOT_COURIER | 13 | Пеший курьер |
| BIKE_COURIER | 15 | Велокурьер |
| CALL_CENTER | 17 | Оператор колл-центра |
| RESEARCHER_TK | 23 | Ресерчер ТК |
| RESEARCHER_SMZ | 24 | Ресерчер СМЗ |
