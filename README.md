# test-eto-nelegko

FastAPI-сервис с простым веб-интерфейсом (Jinja2) для создания кампаний в
трекере **Keitaro** в один клик: пользователь выбирает название, оффер и
список гео — сервис сам создаёт кампанию и два стрима (redirect-заглушку и
поток с оффером) через Keitaro Admin API, сохраняя их в локальную БД.
Отдельная страница показывает стримы существующей кампании и позволяет
локально "накидать" изменения по офферам (добавить/удалить/закрепить
долю/вернуть удалённый) с пересчётом `share`, а затем одним кликом
закоммитить их обратно в Keitaro.

## Стек

- FastAPI + Uvicorn
- Jinja2 (server-rendered страницы) + ванильный JS (без фронтенд-фреймворков)
- httpx (асинхронный клиент к Keitaro API)
- pydantic / pydantic-settings
- SQLAlchemy (async, asyncpg) + Alembic — подключены и используются:
  `app/database.py` (engine/session), `app/campaigns/models.py` (ORM),
  реальные миграции в `alembic/versions/`
- pytest + pytest-asyncio — тесты гоняются в одноразовой Postgres-БД
  (`{DB_NAME}_test`, создаётся и дропается на уровне тестовой сессии)
- ruff + basedpyright — линт и типы, оба подключены как pre-commit хук

## Структура

```
app/
  main.py                  # FastAPI app, lifespan (keitaro_client + SQLAlchemy engine.dispose()),
                            # StaticFiles, Jinja2Templates, роуты HTML-страниц
                            # (/campaigns/create, /campaigns/{id}/streams)
  config.py                # Settings (pydantic-settings): Keitaro + DB (DATABASE_URL property),
                            # .env читается из корня проекта
  database.py               # Base, async engine, session_maker, provide_db() — FastAPI-зависимость
                             # для сессии БД (Depends(provide_db))
  campaigns/
    views.py                # роуты /api/v1/campaigns/*
    service.py               # бизнес-логика: defaults, создание кампании+стримов (с записью в БД),
                              # список кампаний, стримы кампании (с сверкой архивных/pinned
                              # флагов из БД), пересчёт долей (calculate_shares), пуш офферов
                              # в Keitaro + синхронизация с БД (update_stream_offers)
    schemas.py                # DTO для нашего API (DefaultsResponse, CreateCampaignRequest,
                               # OfferToCalculate, OffersToPushRequest, CampaignsResponse)
    models.py                # ORM: CampaignsOrm -> StreamsOrm -> OffersOrm (one-to-many,
                              # cascade delete-orphan). OffersOrm хранит share/pinned/archived
                              # по каждому офферу стрима, unique(stream_id, offer_id)
  keitaro/
    client.py                # KeitaroClient — тонкая обёртка над httpx для Keitaro Admin API
    schemas.py                # DTO для запросов/ответов самого Keitaro API (Offers с pinned/archived)
    consts.py                 # словарь COUNTRIES (ISO-код -> русское название)
  templates/
    base.html                 # общий layout, блок page_class для расширения ширины страницы
    campaign_create.html      # форма создания кампании + список существующих кампаний (сайдбар)
    campaign_streams.html      # страница просмотра/редактирования стримов и офферов кампании
  static/
    css/style.css
    js/campaign_create.js     # логика формы: fetch defaults, чекбоксы гео, пины, submit,
                               # список кампаний (fetch /api/v1/campaigns), редирект на стримы
    js/campaign_streams.js     # логика страницы стримов: рендер, localStorage-черновик,
                                # add/remove(archive)/bring-back/pin/clear/fetch-from-kt/push-to-kt
                                # (подробнее ниже)
alembic/                      # реальные миграции: campaigns/streams/offers, unique(stream_id,
                               # offer_id), колонки pinned/archived на offers
tests/                        # pytest: conftest.py (одноразовая БД `{DB_NAME}_test` +
                               # SAVEPOINT-изоляция на тест, httpx.MockTransport вместо сети
                               # для KeitaroClient), test_calculate_shares.py,
                               # test_reconcile_stream_offers.py, test_service_state_changes.py
.pre-commit-config.yaml       # ruff check --fix + basedpyright, оба хука через `uv run`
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

# DB (Postgres, читается через app/config.py -> Settings.DATABASE_URL,
# собирается в postgresql+asyncpg://...)
DB_HOST=...
DB_PORT=...
DB_USER=...
DB_PASS=...
DB_NAME=...
```

Перед первым запуском накатить миграции: `uv run alembic upgrade head`.

## Тесты и линтеры

```bash
uv run pytest -q
```

Тесты поднимают отдельную одноразовую БД `{DB_NAME}_test` (создаётся и
дропается на уровне тестовой сессии, см. `tests/conftest.py`) — реальная
БД из `.env` не используется и не изменяется. Обращения к Keitaro
подменяются на `httpx.MockTransport`: `KeitaroClient` по-прежнему собирает
и шлёт настоящие `httpx.Request` (заголовки, тело, URL), в обход идёт
только сетевой транспорт.

```bash
uv run pre-commit install       # один раз — ставит git-хук
uv run pre-commit run --all-files
```

Хуки: `ruff check --fix --exit-non-zero-on-fix` и `basedpyright`
(`typeCheckingMode = "standard"` в `pyproject.toml` — дефолтный режим
basedpyright слишком шумный для проекта с активной динамикой
SQLAlchemy/httpx/pydantic).

## API

- `GET /api/v1/campaigns/defaults` — офферы (`offers: [{id, name}]`) и гео
  (`geos: {"RU": "Россия", ...}`) для заполнения формы.
- `POST /api/v1/campaigns` — создать кампанию.
  Тело: `{"name": str, "offer_id": int, "geo": [str, ...]}`.
  Возвращает `id` созданной кампании в Keitaro. Помимо создания в Keitaro
  (кампания + redirect-стрим + offer-стрим), сохраняет кампанию и оба стрима
  в локальную БД (`CampaignsOrm` -> `StreamsOrm` -> `OffersOrm`).
  Валидация: `geo` проверяется на существующие ISO-коды из `COUNTRIES`,
  `offer_id` — на реально существующий оффер (тянется живым запросом к
  Keitaro, поэтому проверка не в pydantic-схеме, а в `service.py`).
- `GET /api/v1/campaigns` — список сохранённых кампаний из БД
  (`[{name, campaign_id}, ...]`).
- `GET /api/v1/campaigns/offers?id=<campaign_id>` — стримы кампании.
  Берёт live-данные из Keitaro (`StreamResponse`) и сверяет их с БД: живым
  офферам подмешивает `pinned`/`archived` из `OffersOrm` (по `offer_id`),
  а офферы из БД, которых уже нет среди живых, добавляет в ответ как
  `archived: true` — и если это ещё не было записано в БД (оффер убрали из
  Keitaro напрямую, в обход этого приложения), сразу помечает его
  архивным в БД. Схема оффера: `{id, offer_id, share, pinned, archived}`.
- `POST /api/v1/campaigns/calculate` — пересчитать доли (`share`) списка
  офферов. Тело — список `OfferToCalculate`:
  `{"name": str, "offer_id": int, "share": int, "pinned": bool, "archived": bool}`.
  Офферы с `pinned: true` сохраняют переданную `share` без изменений;
  офферы с `archived: true` получают `share = 0` и не участвуют в
  перерасчёте; остаток делится поровну между оставшимися. Если сумма
  pinned-долей больше 100 — `HTTPException(422)`.
- `PUT /api/v1/campaigns/offers?id=<stream_id>` — закоммитить список офферов
  стрима (кнопка «Push To KT»). Тело — список `OffersToPushRequest`:
  `{"offer_id": int, "share": int, "pinned": bool, "archived": bool}`.
  Сначала апсертит (`INSERT ... ON CONFLICT DO UPDATE`) все переданные
  офферы в `OffersOrm` (полное состояние: share/pinned/archived). Затем
  пушит в Keitaro (`PUT /streams/{id}`) только неархивные офферы. После
  ответа Keitaro повторно сверяет его с БД той же логикой, что и `GET
  .../offers` — если Keitaro фактически не применил какой-то оффер, он
  сразу же помечается архивным в БД, не дожидаясь следующего запроса.
- `GET /campaigns/create` — HTML-страница формы создания кампании
  (и список существующих кампаний рядом).
- `GET /campaigns/{id}/streams` — HTML-страница со стримами и офферами
  кампании (подробности ниже).

## Страница стримов кампании (`/campaigns/{id}/streams`)

Показывает все стримы кампании и позволяет локально спланировать
изменения по офферам (добавить/удалить/вернуть удалённый/закрепить долю)
с пересчётом `share`, а затем закоммитить их обратно в Keitaro одной
кнопкой («Push To KT»). До коммита все изменения — черновик в
`localStorage`; после коммита источник правды — Keitaro + локальная БД
(`OffersOrm`), которая хранит `share`/`pinned`/`archived` по каждому
офферу каждого стрима.

При загрузке `campaign_streams.js` параллельно запрашивает
`GET /api/v1/campaigns/offers?id=` (стримы кампании, уже смёрженные с БД —
см. API) и `GET /api/v1/campaigns/defaults` (из него берутся только
`offers`, чтобы резолвить `offer_id -> имя` и заполнить автокомплит).

**Отображение.** Стримы делятся на две группы:
- *С офферами* — рендерятся карточкой с таблицей
  (`Оффер | Share | Pin | действие`). `Share` — зелёным, в процентах.
  Pending-строки (добавленные, ещё не запушенные) подсвечены жёлтым.
  Archived-строки (удалённые) — серым и зачёркнуты.
- *Без офферов* (обычно redirect-заглушка) — просто текстовая строка,
  всегда в самом низу списка.

Между группами — блок «добавить оффер»: текстовый `<input>` с
`<datalist>`-автокомплитом по названию (не `<select>`, чтобы можно было
печатать) + кнопка «Добавить». Список доступных для добавления офферов
исключает те, что уже есть в целевом стриме (confirmed или pending) — так
исключается и сама возможность задвоить `offer_id`. Целевой стрим —
последний стрим из группы «с офферами» (тот, что отрисован прямо над
кнопкой).

**Локальное состояние в `localStorage`.** Черновик изменений по стриму
(добавленные офферы, pin, архивация) хранится под ключом
`stream_offers_state_<streamId>`:

```json
[
  { "offerId": 1, "offerName": "Offer A", "share": 50, "pinned": false, "pending": false, "archived": false },
  { "offerId": 2, "offerName": "Offer B", "share": 50, "pinned": true,  "pending": true,  "archived": false }
]
```

- `pending: true` — оффер добавлен локально и ещё не запушен в Keitaro.
- `archived: true` — оффер помечен на удаление (локально) либо уже
  подтверждён архивным в БД.
- `pinned: true` — доля оффера зафиксирована и не участвует в
  автоматическом пересчёте; переживает Push/Fetch, т.к. хранится в БД.
- При первом действии над стримом (pin/add/delete) state инициализируется
  из ответа API (который уже содержит `pinned`/`archived` из БД); дальше
  все операции читают/пишут этот локальный снимок.
- Отдельный флаг `unpushed_changes_campaign_<campaignId>` в `localStorage`
  — просто булева отметка "есть несохранённые изменения", выставляется
  любым действием (Добавить/Удалить/Bring back) и сбрасывается
  Clear/Fetch from KT/Push To KT. От него зависит видимость кнопок
  «Clear» и «Push To KT» в шапке — они скрыты, пока изменений нет.

**Действия и когда вызывается `/calculate`:**
- **Добавить** — кладёт новый pending-оффер в state и сразу вызывает
  `/api/v1/campaigns/calculate` для всего списка офферов стрима; вернувшиеся
  `share` записываются обратно в state.
- **Удалить** (колонка действий в таблице) — для `pending`-офферов просто
  убирает запись из state и пересчитывает оставшиеся доли. Для уже
  подтверждённых (confirmed) офферов — помечает `archived: true` локально
  (в таблице оффер получает `share = 0`, не участвует в пересчёте) и
  меняет текст кнопки на «Bring back».
- **Bring back** (на archived-строке) — снимает `archived`, пересчитывает
  доли заново.
- **Pin** (чекбокс в каждой строке — работает и для confirmed, и для
  pending офферов) — только переключает флаг локально; пересчёт не
  вызывается сразу, а учитывается при следующем Добавить/Удалить/Clear.
- **Push To KT** (кнопка в шапке, видна только при наличии несохранённых
  изменений) — для каждого стрима, который трогали, шлёт
  `PUT /api/v1/campaigns/offers?id=<streamId>` с полным текущим списком
  офферов (`offer_id, share, pinned, archived`). После успешного пуша по
  всем стримам чистит `localStorage`-черновик и перезагружает актуальные
  данные (которые теперь приходят из Keitaro + БД, без какого-либо
  черновика).
- **Clear** (кнопка в шапке, видна вместе с Push To KT) — убирает все
  pending-офферы и снимает локальные `archived`-пометки **во всех**
  стримах кампании (пересчитывая доли), не трогая Keitaro/БД — просто
  откат черновика.
- **Fetch from KT** (кнопка в шапке, видна всегда) — чистит весь
  `stream_offers_state_*` в `localStorage` и заново запрашивает
  актуальные данные из Keitaro (уже смёрженные с БД), отбрасывая
  локальный черновик.

## Что сделано в первой сессии (создание кампании)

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

## Что сделано во второй сессии (стримы и офферы)

1. **`GET /api/v1/campaigns/offers`** и страница `GET /campaigns/{id}/streams`
   — просмотр стримов кампании с офферами (`service.get_campaign_streams`).
2. **ORM-связи** в `app/campaigns/models.py`: `CampaignsOrm -> StreamsOrm ->
   OffersOrm` (one-to-many, `cascade="all, delete-orphan"`), проверены на
   реальном маппинге через SQLAlchemy `Session`. Подключение к приложению
   (engine/session, миграции, реальные записи) сделано в третьей сессии —
   см. ниже.
3. **`POST /api/v1/campaigns/calculate`** (`service.calculate_shares`) —
   пересчёт `share` между офферами с учётом `pinned`; используется фронтом
   при любом добавлении/удалении/сбросе офферов.
4. **Клиентская логика страницы стримов** (`campaign_streams.js`) —
   локальный черновик изменений в `localStorage` на стрим (добавление,
   удаление, pin офферов) с пересчётом через `/calculate` после каждого
   действия; подробное описание — в разделе "Страница стримов кампании"
   выше.
5. **Кнопки шапки** — «Clear» (сброс всех pending-офферов по кампании с
   пересчётом) и «Fetch from KT» (полный сброс `localStorage` + повторная
   загрузка актуальных данных из Keitaro).
6. **Найден и исправлен баг адресации**: pin/удаление ошибочно искали
   запись по `offer_id`, который не уникален в списке офферов стрима
   (например, при повторном добавлении одного и того же оффера) — из-за
   этого действие могло применяться не к той строке. Исправлено на
   адресацию по индексу записи в `state`-массиве.

## Что сделано в третьей сессии (БД, коммит в Keitaro, синхронизация, багфиксы и качество кода)

1. **БД реально подключена к приложению.**
   - `app/database.py`: async engine (`create_async_engine`, пул
     `pool_size=10, max_overflow=20, pool_pre_ping=True`),
     `async_sessionmaker`, `provide_db()` — FastAPI-зависимость
     (`Depends(provide_db)`), выдающая `AsyncSession` на запрос.
   - `app/config.py`: настройки `DB_HOST/DB_PORT/DB_USER/DB_PASS/DB_NAME` +
     `Settings.DATABASE_URL` (property, собирает `postgresql+asyncpg://...`).
   - `app/main.py`: `engine.dispose()` добавлен в shutdown `lifespan`,
     рядом с остановкой `keitaro_client`.
   - Найден и исправлен блокирующий баг: `app/database.py` импортировал
     `from config import settings` вместо `from app.config import settings`
     — приложение падало на старте.
2. **Alembic реально настроен и есть миграции.**
   - `alembic.ini` был полностью пустым файлом (0 байт) — без
     `script_location` alembic не запускался в принципе. Заполнен
     минимальным рабочим конфигом.
   - `alembic/env.py` переписан под async (в проекте только `asyncpg`,
     синхронного драйвера нет): `async_engine_from_config` +
     `connection.run_sync(...)`; `target_metadata = Base.metadata`,
     URL берётся из `settings.DATABASE_URL`.
   - Три миграции: создание таблиц `campaigns/streams/offers`;
     `UniqueConstraint(stream_id, offer_id)` на `offers` (нужен для
     `ON CONFLICT`); добавление колонок `pinned`/`archived` на `offers`.
3. **`POST /api/v1/campaigns` сохраняет кампанию в БД** — после создания
   кампании и обоих стримов в Keitaro пишет `CampaignsOrm` + `StreamsOrm` +
   `OffersOrm` (для offer-стрима) одним `session.add(...)` / `commit()`.
4. **`GET /api/v1/campaigns`** — список кампаний из БД; выводится на
   странице создания кампании отдельным блоком-сайдбаром справа
   (`.layout` / `.layout__sidebar`, `page_class`-блок в `base.html` для
   расширения `.page` только на этой странице). После успешного создания
   кампании фронт сразу редиректит на `/campaigns/{id}/streams`, используя
   `id`, который вернула ручка.
5. **Модель хранения офферов в БД пересмотрена дважды за сессию:**
   - Сначала `OffersOrm` задумывался как архив только удалённых офферов
     (запись появляется в БД, только если оффер заархивирован).
   - Затем переделано на полноценное хранение состояния **всех** офферов
     стрима (`share`, `pinned`, `archived`) — `update_stream_offers` теперь
     делает `INSERT ... ON CONFLICT DO UPDATE` (upsert) по каждому
     пришедшему офферу, а не insert-only-архивных + delete-при-возврате.
     Это и дало `pinned` возможность переживать Push/Fetch (раньше жил
     только в `localStorage` и сбрасывался).
6. **Синхронизация с Keitaro (diff/reconcile) подключена везде, где
   отдаётся или пишется список офферов стрима** — вынесена в общую
   `_reconcile_stream_offers(stream, db_offers)`:
   - `GET /api/v1/campaigns/offers` (соответственно и «Fetch from KT», и
     обычная загрузка страницы) — подмешивает `pinned`/`archived` из БД
     на живые офферы; офферы из БД, которых нет среди живых, добавляет в
     ответ и, если ещё не отмечено, помечает `archived=True` в БД (случай
     "оффер убрали в Keitaro напрямую, в обход приложения").
   - `PUT /api/v1/campaigns/offers` (Push To KT) — после апсерта в БД и
     пуша в Keitaro повторно сверяет **фактический** ответ Keitaro с БД
     той же функцией — если Keitaro не применил какой-то оффер, это сразу
     фиксируется как `archived` в БД.
7. **Кнопка «Bring back»** — на archived-строке снимает пометку локально
   и пересчитывает доли (см. описание страницы стримов выше).
8. **Найден и исправлен баг: Push To KT молчал после Bring back.**
   `pushAllPending()` решал, пушить ли стрим, по признаку
   `entry.pending || entry.archived`; после Bring back запись становится
   `pending: false, archived: false` — неотличима от нетронутой, и если
   это был единственный оффер стрима, `.some(...)` давал `false`, стрим
   целиком пропускался. Исправлено на проверку "стрим вообще трогали"
   (`getOffersState(stream.id) !== null`) — `pushStreamToKT` идемпотентен
   (upsert + PUT), так что лишний пуш нетронутого стрима не опасен.
9. **Мелкие находки по ходу:**
   - `OffersOrm.stream_id` — FK на локальный `streams.id`, а не на
     `streams.stream_id` (id в Keitaro); в паре мест путали одно с другим
     и ловили `ForeignKeyViolationError`.
   - Дропдаун выбора оффера при добавлении заменён на текстовый `<input>`
     с `<datalist>` (можно печатать название) и список доступных офферов
     теперь исключает уже присутствующие в стриме — заодно закрыло путь к
     дублям `offer_id`, из-за которых раньше был баг адресации по индексу.

### Доработки в рамках этой же сессии (багфиксы, тесты, линтеры, докстринги)

10. **Исправлен `ZeroDivisionError` в `calculate_shares`** — если все
    офферы стрима запинены или заархивированы (`not_pinned` пуст),
    пересчёт падал с `500`. Добавлена проверка `if not_pinned:` перед
    делением (`app/campaigns/service.py`).
11. **Обработка ошибок Keitaro.** Добавлены `exception_handler`ы в
    `app/main.py`: `httpx.HTTPStatusError` пробрасывает статус и `detail`
    из тела ответа Keitaro, `httpx.RequestError` (сеть/таймаут) отдаёт
    `502`. Раньше любая ошибка Keitaro улетала как сырой `500` без
    `detail` — фронт уже ждал `data.detail` в JSON, но бэкенд его не
    формировал.
12. **Убраны мёртвые и пустые файлы**: `app/campaigns/router.py` (0 байт,
    нигде не импортировался — реальный роутер живёт в `views.py`),
    неиспользуемый `import select` в `service.py`, а также пустые
    заглушки `Dockerfile`, `docker-compose.yml`, `requirements.txt`,
    `campaign_edit.html`/`campaign_edit.js`.
13. **Добавлены тесты** (`tests/`, `pytest` + `pytest-asyncio`):
    - `calculate_shares` и `_reconcile_stream_offers` — юнит-тесты на
      чистую логику, включая регрессию на п. 10 (все офферы pinned/все
      archived).
    - `create_defaut_campaign` и `update_stream_offers` — тесты через
      `httpx.MockTransport`: `KeitaroClient` реально собирает и шлёт HTTP
      (headers/JSON body/URL), подменён только транспорт; отдельно
      проверен сценарий "Keitaro молча не применил оффер" → авто-архивация
      в БД.
    - Изоляция: тесты гоняются в одноразовой БД `{DB_NAME}_test`,
      создаваемой и дропаемой на уровне тестовой сессии
      (`tests/conftest.py`), плюс SAVEPOINT на каждый тест — дев-БД из
      `.env` не используется и не изменяется.
14. **Настроен pre-commit** (`ruff` + `basedpyright`, `.pre-commit-config.yaml`,
    оба хука через `uv run` — без пиннинга внешних mirror-репозиториев).
    `basedpyright` переведён в `typeCheckingMode = "standard"` — дефолтный
    режим (`22 errors, 181 warnings` на этом проекте) слишком шумный
    из-за динамики SQLAlchemy/httpx/pydantic. Заодно исправлены реальные
    находки линтеров: задвоенный импорт `DeclarativeBase` в
    `database.py`, неиспользуемые импорты, отсутствие проверки `None` на
    `KeitaroClient._client` в 5 методах (добавлено свойство
    `_client_or_raise` с явным `assert` вместо `AttributeError` на
    `None`).
15. **Добавлены Google-style докстринги** (`Args`/`Returns`/`Raises`) ко
    всем публичным функциям и методам в `app/`: `service.py`, `client.py`,
    `main.py`, `views.py`, `database.py`, `config.py`, `schemas.py`,
    `models.py` (для ORM-моделей — с описанием каждого поля/связи и его
    типа).

## Что не сделано / дальнейшие шаги

- **Конфликты одновременного редактирования обрабатываются лишь частично**
  — diff/reconcile (см. выше) ловит случай "оффер пропал из Keitaro" при
  каждом GET/Fetch/Push и авто-архивирует его в БД. Но нет сравнения
  *долей* (`share`) — если кто-то поменял проценты в Keitaro напрямую,
  пока держится локальный черновик, конфликт по `share` не детектируется
  и не показывается пользователю explicitly, просто на следующем
  Fetch/Push актуальные цифры молча перезапишут черновик.
