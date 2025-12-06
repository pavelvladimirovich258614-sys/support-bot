import asyncio
import logging
from aiogram import Router, types, F
from aiogram.filters import CommandStart
from aiogram.utils.markdown import hbold

from app.database.crud import get_or_create_user, create_ticket, get_user_open_ticket_id
from app.config import settings
from app.keyboards.admin_kb import get_close_ticket_button

user_router = Router()
logger = logging.getLogger(__name__)


async def notify_admins(bot, ticket_id: int, message: types.Message, is_new: bool = True):
    """
    Отправка уведомлений админам параллельно (оптимизация!)

    Args:
        bot: Объект бота
        ticket_id: ID тикета
        message: Сообщение пользователя
        is_new: Новый тикет (True) или продолжение диалога (False)
    """
    admin_ids = settings.get_admin_ids()

    async def send_to_admin(admin_id: int):
        """Отправка уведомления одному админу с обработкой ошибок"""
        try:
            if is_new:
                await bot.send_message(
                    admin_id,
                    f"Новый тикет #{ticket_id} от пользователя {message.from_user.mention_html()}",
                    reply_markup=get_close_ticket_button(ticket_id)
                )
            else:
                await bot.send_message(
                    admin_id,
                    f"Сообщение по тикету #{ticket_id}:",
                    reply_markup=get_close_ticket_button(ticket_id)
                )

            await bot.forward_message(admin_id, message.chat.id, message.message_id)
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления админу {admin_id}: {e}")

    # ПАРАЛЛЕЛЬНАЯ отправка всем админам одновременно!
    await asyncio.gather(*[send_to_admin(admin_id) for admin_id in admin_ids], return_exceptions=True)


@user_router.message(CommandStart())
async def cmd_start(message: types.Message):
    await get_or_create_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name,
    )
    await message.answer(
        f"Здравствуйте, {hbold(message.from_user.first_name)}! 👋\n"
        "Отправьте свой вопрос, и я передам его администратору."
    )


@user_router.message(F.text & ~F.text.startswith('/'))
async def user_message(message: types.Message):
    user_id = message.from_user.id
    ticket_id = await get_user_open_ticket_id(user_id)

    if ticket_id is None:
        ticket_id = await create_ticket(user_id)
        await message.answer(f"Ваш тикет #{ticket_id} создан. Ожидайте ответа администратора.")

        # Уведомление для админов (ПАРАЛЛЕЛЬНО!)
        await notify_admins(message.bot, ticket_id, message, is_new=True)
    else:
        # Пересылка сообщения админам в рамках существующего тикета (ПАРАЛЛЕЛЬНО!)
        await notify_admins(message.bot, ticket_id, message, is_new=False)


@user_router.message(F.photo | F.video | F.document | F.voice | F.audio | F.sticker | F.video_note)
async def user_media_message(message: types.Message):
    """Обработка медиа-сообщений от пользователей (фото, видео, документы и т.д.)"""
    user_id = message.from_user.id
    ticket_id = await get_user_open_ticket_id(user_id)

    if ticket_id is None:
        ticket_id = await create_ticket(user_id)
        await message.answer(f"Ваш тикет #{ticket_id} создан. Ожидайте ответа администратора.")

        # Уведомление для админов (ПАРАЛЛЕЛЬНО!)
        await notify_admins(message.bot, ticket_id, message, is_new=True)
    else:
        # Пересылка медиа админам в рамках существующего тикета (ПАРАЛЛЕЛЬНО!)
        await notify_admins(message.bot, ticket_id, message, is_new=False)

