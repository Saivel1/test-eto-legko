# test-eto-nelegko

FastAPI-сервис с простым веб-интерфейсом (Jinja2) для создания кампаний в
трекере **Keitaro** в один клик: пользователь выбирает название, оффер и
список гео — сервис сам создаёт кампанию и два стрима (redirect-заглушку и
поток с оффером) через Keitaro Admin API.

## Стек

- FastAPI + Uvicorn
- Jinja2 (server-rendered страницы) + ванильный JS (без фронтенд-фреймворков)
- httpx (асинхронный клиент к Keitaro API)
- pydantic / pydantic-settings
- SQLAlchemy (async) + Alembic — подключены в зависимостях, но **пока не
  используются** (см. "Что не сделано")

## Структура

```
app/
  main.py                  # FastAPI app, lifespan (keitaro_client), StaticFiles, Jinja2Templates
  config.py                # Settings (pydantic-settings), .env читается из корня проекта
  database.py               # пусто — SQLAlchemy engine/session ещё не заведены
  campaigns/
    views.py                # роуты /api/v1/campaigns/*
    service.py               # бизнес-логика: получение defaults, создание кампании+стримов
    schemas.py                # DTO для нашего API (DefaultsResponse, CreateCampaignRequest)
    models.py                # пусто — ORM-модели ещё не заведены
  keitaro/
    client.py                # KeitaroClient — тонкая обёртка над httpx для Keitaro Admin API
    schemas.py                # DTO для запросов/ответов самого Keitaro API
    consts.py                 # словарь COUNTRIES (ISO-код -> русское название)
  templates/
    base.html                 # общий layout
    campaign_create.html      # форма создания кампании
    campaign_edit.html         # пусто — страница редактирования ещё не сделана
  static/
    css/style.css
    js/campaign_create.js     # логика формы: fetch defaults, чекбоксы гео, пины, submit
    js/campaign_edit.js       # пусто
alembic/                      # инициализирован, но миграций и моделей ещё нет
```

## Как запустить

```bash
uv sync
uv run python main.py
# или
uv run uvicorn app.main:fastapi_app --reload
```

Открыть форму создания кампании: `http://127.0.0.1:8000/campaigns/create`

### .env

Файл `.env` лежит в **корне проекта** (не в `app/`). `app/config.py` явно
указывает на него через `BASE_DIR = Path(__file__).resolve().parent.parent`,
поэтому расположение рабочей директории при запуске роли не играет.

Нужные переменные:
```
KEITARO_API_KEY=...
KEITARO_API_URL=https://<ваш-домен-keitaro>/admin_api/v1
```

## API

- `GET /api/v1/campaigns/defaults` — офферы (`offers: [{id, name}]`) и гео
  (`geos: {"RU": "Россия", ...}`) для заполнения формы.
- `POST /api/v1/campaigns` — создать кампанию.
  Тело: `{"name": str, "offer_id": int, "geo": [str, ...]}`.
  Возвращает `id` созданной кампании в Keitaro.
  Валидация: `geo` проверяется на существующие ISO-коды из `COUNTRIES`,
  `offer_id` — на реально существующий оффер (тянется живым запросом к
  Keitaro, поэтому проверка не в pydantic-схеме, а в `service.py`).
- `GET /campaigns/create` — HTML-страница формы.

## Что сделано в этой сессии

1. **`.env` из корня проекта** — `app/config.py` теперь читает `.env` по
   абсолютному пути от расположения файла, а не от текущей рабочей директории.
2. **Форма создания кампании** (`campaign_create.html` + `campaign_create.js`):
   - подтягивает `offers`/`geos` с `/api/v1/campaigns/defaults`;
   - оффер — одиночный `<select>` (сейчас всегда один оффер);
   - гео — мультивыбор чекбоксами с живым поиском по названию/коду;
   - выбранные гео дублируются "пинами"-чипами под поиском, каждый со
     своим крестиком для снятия + кнопка "Очистить всё".
3. **Валидация `geo`** в `CreateCampaignRequest` (`app/campaigns/schemas.py`)
   через `field_validator` — отклоняет неизвестные ISO-коды.
4. **Валидация `offer_id`** — сделана не в pydantic-схеме (там нет доступа к
   асинхронному Keitaro API), а в `service.create_defaut_campaign`: тянем
   актуальный список офферов и сверяем id, иначе `HTTPException(422)`.
5. **Конфликт имени поля `schema`** в `CreateStreamRequestKeitaro`
   (`app/keitaro/schemas.py`) — оно перекрывало deprecated-метод
   `BaseModel.schema()` и кидало `UserWarning`. Исправлено через
   `schema_: str = Field(alias="schema", default="landings")` +
   `model_config = ConfigDict(populate_by_name=True)`. При сериализации для
   Keitaro обязательно вызывать `.model_dump(by_alias=True)`.
6. **Баг в роутинге**: `APIRouter(prefix="/campaigns")` + декоратор
   `@router.post("/campaigns")` давали дублирующийся путь
   `/api/v1/campaigns/campaigns`. Исправлено на `@router.post("")`.
7. **Фронт реально отправляет запрос** на `POST /api/v1/campaigns` по клику
   "Создать" (раньше был локальный превью в `<pre>` без реальной отправки).
   Заодно поправлено рассинхронизация полей: фронт слал `geos`/строковый
   `offer_id`, бэкенд ждёт `geo`/числовой `offer_id`.
8. **Найден и исправлен реальный 422 от Keitaro**: кампании в Keitaro
   обязателен уникальный `alias`, которого не было в
   `CreateCampaignRequestKeitaro`. Добавлено поле `alias: str` и генерация
   `uuid.uuid4().hex[:12]` в `service.create_defaut_campaign`.
9. Прогнан полный флоу end-to-end на реальном Keitaro (`tlgk.host`):
   кампания + два стрима (redirect-заглушка на google.com и поток с
   выбранным оффером, `share=100`) создаются успешно.

## Что не сделано / дальнейшие шаги

- **`campaign_edit.html` / `campaign_edit.js`** — пустые заглушки, страница
  редактирования кампании не реализована.
- **БД/Alembic не подключены** — `app/database.py`, `app/campaigns/models.py`,
  `alembic.ini`, миграции — всё пустое. Судя по зависимостям
  (`sqlalchemy[asyncio]`, `asyncpg`, `alembic`), планируется хранить
  созданные кампании локально (для истории/списка/редактирования), но это
  не начато.
- **Dockerfile / docker-compose.yml** — пустые, контейнеризация не сделана.
- **`name` в `/campaigns/defaults`** — на фронте поле "Название кампании"
  сейчас обычный текстовый инпут без значения по умолчанию с бэкенда;
  раньше обсуждалось, что бэкенд может начать отдавать дефолтное имя —
  на бэке этого пока нет (осознанное решение, чтобы не делать лишнего
  наперёд).
- Нет обработки ошибок Keitaro на фронте дальше базового вывода `detail`
  (например, retry, разбивка по полям формы).
- Нет тестов (unit/integration) — вся проверка до сих пор ручная
  (curl/e2e-запросы к реальному Keitaro).
