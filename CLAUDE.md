# kuper_crm — описание проекта

## Цель

Интеграция между hh.ru и CRM-системой Купера. Программа получает данные кандидатов с hh.ru и отправляет их в Купер CRM через Partner Leads API.

**Текущее состояние:** модуль hh.ru — заглушка с тестовыми данными. Реальный hh.ru API подключается позже, когда будет получен доступ.

## Структура

```
kuper_crm/
├── main.py                  # Точка входа: вызывает get_candidates() → import_candidates()
├── src/
│   ├── config.py            # Pydantic Settings, читает .env
│   ├── models.py            # Pydantic-модели для API (Candidate, ImportResponse, и др.)
│   ├── kuper_client.py      # HTTP-клиент для Купер API (httpx, Basic Auth)
│   └── hh_provider.py       # Заглушка hh.ru → get_candidates() возвращает тест-данные
├── .env                     # Секреты (не в git)
└── .env.example             # Шаблон для .env
```

## Окружение

- Python 3.9 (важно: синтаксис `str | None` не работает — использовать `Optional[str]` из `typing`)
- Зависимости: `httpx`, `pydantic`, `pydantic-settings`, `python-dotenv`
- Виртуальное окружение: `.venv/`
- Запуск: `python main.py`

## Конфигурация (.env)

| Переменная        | Описание                                                  |
|-------------------|-----------------------------------------------------------|
| `KUPER_USERNAME`  | Логин для Basic Auth (выдаётся Купером)                   |
| `KUPER_PASSWORD`  | Пароль для Basic Auth                                     |
| `KUPER_BASE_URL`  | `https://crm-gw.sbermarket.ru` (prod) или stage           |
| `UTM_SOURCE`      | Партнёрский идентификатор — **совпадает с KUPER_USERNAME** |
| `UTM_MEDIUM`      | Обычно `cpa`                                              |
| `UTM_CAMPAIGN`    | Опционально                                               |
| `UTM_TERM`        | Опционально                                               |
| `UTM_CONTENT`     | Опционально                                               |

**Важно:** `utm_source` должен совпадать с логином (`KUPER_USERNAME`). Любое другое значение возвращает `invalid utm_source`.

## Купер API

- Документация: https://docs.kuper.ru/api-products/other/partner-leads/swagger
- Base URL (prod): `https://crm-gw.sbermarket.ru`
- Аутентификация: HTTP Basic Auth
- Импорт кандидатов: `POST /partner-candidate/v2/leads/import` (до 300 за запрос)
- Проверка статуса: `POST /partner-candidate/v1/leads/check` (до 1000 за запрос)

### Модель кандидата (обязательные поля)

```python
Candidate(
    phone="79991234567",    # номер начиная с 7
    utm=Utm(...),
    vacancy_id=VacancyId.FOOT_COURIER,  # enum, см. models.py
    city_id=112,            # числовой ID города в системе Купера
)
```

### VacancyId (enum)

| Значение         | ID | Описание           |
|------------------|----|--------------------|
| PICKER           | 2  | Сборщик заказов    |
| DRIVER_COURIER   | 3  | Водитель-курьер    |
| FOOT_COURIER     | 13 | Пеший курьер       |
| BIKE_COURIER     | 15 | Велокурьер         |
| CALL_CENTER      | 17 | Оператор колл-центра |
| RESEARCHER_TK    | 23 | Ресерчер ТК        |
| RESEARCHER_SMZ   | 24 | Ресерчер СМЗ       |

## Что нужно сделать

- [ ] Получить доступ к hh.ru API
- [ ] Заменить тело `get_candidates()` в `src/hh_provider.py` на реальные запросы к hh.ru
- [ ] Определить логику маппинга вакансий hh.ru → `VacancyId` и городов → `city_id`
