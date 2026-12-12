import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand

from app.config import settings
from app.database.models import create_tables
from app.handlers.admin import admin_router
from app.handlers.user import user_router

logger = logging.getLogger(__name__)


async def main() -> None:
    logger.info("Инициализация базы данных...")
    await create_tables(settings.db_path)
    logger.info("База данных готова")

    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(admin_router)
    dp.include_router(user_router)

    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Открыть меню поддержки"),
                BotCommand(command="help", description="Как связаться с поддержкой"),
                BotCommand(command="cancel", description="Отменить текущее действие"),
            ]
        )
    except TelegramAPIError as error:
        logger.warning("Не удалось обновить меню команд (%s)", type(error).__name__)

    logger.info("Запуск бота...")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    asyncio.run(main())
