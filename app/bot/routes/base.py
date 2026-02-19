from aiogram import Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.help import get_setup_commands, get_base_commands, get_admin_commands
from app.bot.services.user import update_user
from app.db.base import Database

base_router = Router()


@base_router.message(CommandStart())
async def base_message_handler(message: Message, session: AsyncSession):
    user_info = await update_user(
        session=session,
        user_id=message.from_user.id,
        login=message.from_user.username,
        name=message.from_user.full_name,
    )

    if user_info.is_blocked:
        return await message.answer("You are blocked!")

    return await message.answer(
        f"Hello {message.from_user.full_name}!\n"
        "Bot commands:\n"
        f"{get_setup_commands()}\n"
    )


@base_router.message(Command("help"))
async def help_message_handler(message: Message, session: AsyncSession):
    user_info = await update_user(
        session=session,
        user_id=message.from_user.id,
        login=message.from_user.username,
        name=message.from_user.full_name,
    )
    if user_info.is_blocked:
        return await message.answer("You are blocked!")



    if user_info.is_admin:
        return await message.answer(
            "Bot commands:\n"
            f"{get_admin_commands()}\n"
        )
    else:
        return await message.answer(
            "Bot commands:\n"
            f"{get_base_commands()}\n"
        )