import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode

from app.config import settings
from app.handlers.user import user_router
from app.handlers.admin import admin_router
from app.database.models import create_tables

logger = logging.getLogger(__name__)

async def main():
    # Database initialization (асинхронно!)
    logger.info("Инициализация базы данных...")
    await create_tables(settings.db_path)
    logger.info("База данных готова!")

    # Bot setup
    bot = Bot(token=settings.bot_token.get_secret_value(), parse_mode=ParseMode.HTML)
    dp = Dispatcher()

    # Include routers
    dp.include_router(admin_router)
    dp.include_router(user_router)

    # Start polling
    logger.info("Запуск бота...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    asyncio.run(main())
