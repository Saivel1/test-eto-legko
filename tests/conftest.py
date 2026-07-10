from collections.abc import Callable

import httpx
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import settings
from app.database import Base
from app.keitaro.client import keitaro_client

TEST_DB_NAME = f"{settings.DB_NAME}_test"


def _url_for(db_name: str) -> str:
    return f"postgresql+asyncpg://{settings.DB_USER}:{settings.DB_PASS}@{settings.DB_HOST}:{settings.DB_PORT}/{db_name}"


async def _drop_test_db() -> None:
    admin_engine = create_async_engine(_url_for("postgres"), isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)'))
    await admin_engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Creates a throwaway `{DB_NAME}_test` database for the whole test run,
    builds the schema from the current ORM models, and drops the database
    again afterwards. Tests never touch the real dev database."""
    await _drop_test_db()  # in case a previous crashed run left it behind

    admin_engine = create_async_engine(_url_for("postgres"), isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    await admin_engine.dispose()

    engine = create_async_engine(_url_for(TEST_DB_NAME))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    await engine.dispose()
    await _drop_test_db()


@pytest_asyncio.fixture
async def db_session(test_engine):
    """DB session bound to a single connection on the throwaway test database,
    wrapped in an outer transaction that is always rolled back. session.commit()
    only releases a SAVEPOINT (join_transaction_mode="create_savepoint"), so
    each test starts from a clean slate regardless of what earlier tests committed."""
    async with test_engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()


KeitaroRoute = httpx.Response | Callable[[httpx.Request], httpx.Response]


@pytest_asyncio.fixture
async def mock_keitaro():
    """Routes dict of (method, path) -> httpx.Response | callable(request) -> httpx.Response.
    Swaps the real network transport under keitaro_client for httpx.MockTransport,
    so KeitaroClient still builds and sends real httpx.Request objects (headers,
    JSON bodies, URLs) - only the wire transport is faked."""
    routes: dict[tuple[str, str], KeitaroRoute] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        key = (request.method, request.url.path)
        entry = routes.get(key)
        if entry is None:
            raise AssertionError(f"Unexpected Keitaro request: {request.method} {request.url.path}")
        return entry(request) if callable(entry) else entry

    original_client = keitaro_client._client
    keitaro_client._client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://kt.test",
    )
    try:
        yield routes
    finally:
        await keitaro_client._client.aclose()
        keitaro_client._client = original_client
