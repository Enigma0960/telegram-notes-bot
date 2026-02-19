from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import User

async def get_user(session: AsyncSession, user_id: int) -> Optional[User]:
    return await session.get(User, user_id)

async def update_user(
        session: AsyncSession,
        user_id: int,
        login: Optional[str] = None,
        name: Optional[str] = None,
        is_blocked: Optional[bool] = None,
        is_admin: Optional[bool] = None,
):
    user = await get_user(session=session, user_id=user_id)

    if user is None:
        user = User(id=user_id)
        session.add(user)

    user.login = login if login is not None else user.login
    user.name = name if name is not None else user.name
    user.is_blocked = is_blocked if is_blocked is not None else user.is_blocked
    user.is_admin = is_admin if is_admin is not None else user.is_admin

    await session.flush()

    return user
