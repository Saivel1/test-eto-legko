from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine, AsyncSession
from app.config import settings
from typing import AsyncGenerator



class Base(DeclarativeBase):
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

url = settings.DATABASE_URL

engine = create_async_engine(
    url=url,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    pool_recycle=3600,
    pool_pre_ping=True
)

session_maker = async_sessionmaker(
    bind=engine,
    expire_on_commit=False
)

async def provide_db() -> AsyncGenerator[AsyncSession, None]:
    """Provides a database session for a single request.

    FastAPI dependency; yields a session bound to the shared engine and
    closes it once the request completes.

    Yields:
      An `AsyncSession` for use during the request.
    """
    async with session_maker() as session:
        try:
            yield session
        finally:
            await session.close()
