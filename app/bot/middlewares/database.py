from aiogram import BaseMiddleware

from app.db.base import get_database


class DatabaseMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        database = get_database()
        async with database.session() as session:
            data["session"] = session
            return await handler(event, data)