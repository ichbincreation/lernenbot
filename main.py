import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from lexibot.config import Config
from lexibot.database import Database
from lexibot.handlers import admin, common, learning
from lexibot.services.reminders import ReminderService


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = Config.load()
    db = Database(config.database_path, default_reminder_times=config.reminder_times)
    await db.connect()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(common.router)
    dp.include_router(learning.router)
    dp.include_router(admin.router)

    reminders = ReminderService(bot=bot, db=db, config=config)
    reminders.start()

    try:
        await dp.start_polling(bot, config=config, db=db)
    finally:
        reminders.shutdown()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
