import asyncio
import logging
import datetime

from aiogram import Bot, Dispatcher

from app.bot.middlewares.database import DatabaseMiddleware
from app.bot.routes.base import base_router
from app.bot.routes.note import note_router
from app.bot.services.note import send_day_notes
from app.settings import get_settings
from app.scheduler import AsyncScheduler, Job, DailyTrigger

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


async def run_schedule(bot: Bot):
    logger.info("Init schedule")

    stop_event = asyncio.Event()
    scheduler = AsyncScheduler()

    trigger = DailyTrigger(
        at=datetime.time(hour=22, minute=00),
        every_days=1
    )

    send_day_notes_job = Job(
        id="send_day_notes",
        func=send_day_notes,
        kwargs={"bot": bot},
        trigger=trigger,
    )

    scheduler.add_job(send_day_notes_job)

    await scheduler.start()

    logger.info("Schedule inited")

    try:
        await stop_event.wait()
    finally:
        await scheduler.shutdown()


async def main():
    logger.info("Starting bot")
    settings = get_settings()

    bot = Bot(token=settings.telegram.token)
    dispatcher = Dispatcher()

    asyncio.create_task(run_schedule(bot=bot))

    dispatcher.update.outer_middleware(DatabaseMiddleware())

    dispatcher.include_router(base_router)
    dispatcher.include_router(note_router)

    logger.info("Bot started")
    await dispatcher.start_polling(bot)
    logger.info("Bot stopped")


if __name__ == '__main__':
    asyncio.run(main=main())
