import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.ext.asyncio import AsyncAttrs, create_async_engine, async_sessionmaker, AsyncSession
from functools import lru_cache

from app.settings import get_settings

logger = logging.getLogger(__name__)


class Base(AsyncAttrs, DeclarativeBase):
    FIELDS = []


class Database:
    def __init__(self):
        settings = get_settings()

        self._engine = create_async_engine(
            url=settings.database.async_url,
            echo=True,
            future=True,
        )
        self._factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    @property
    def engine(self):
        return self._engine

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._factory.begin() as session:
            yield session


@lru_cache()
def get_database():
    database = Database()
    return database
