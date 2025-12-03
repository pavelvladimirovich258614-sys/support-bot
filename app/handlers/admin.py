import asyncio
import logging
from aiogram import Router, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext

from app.database.crud import (
    close_ticket,
    close_all_tickets,
    get_ticket_author,
    get_users_count,
    get_active_tickets_count,
    get_all_user_ids,
)
from app.config import settings
from app.keyboards.admin_kb import (
    get_admin_menu,
    get_broadcast_confirm_menu,
    get_close_all_tickets_confirm_menu,
    get_back_to_admin_menu,
)
from app.states import BroadcastStates

admin_router = Router()
logger = logging.getLogger(__name__)


def is_admin(user_id: int) -> bool:
    """Проверка, является ли пользователь администратором"""
    return user_id in settings.get_admin_ids()


# ==================== Команда /admin ====================

@admin_router.message(Command("admin"))
async def cmd_admin(message: types.Message):
    """Открыть админ-панель (только для админов)"""
    if not is_admin(message.from_user.id):
        await message.reply("Эта команда доступна только администраторам.")
        return

    await message.answer(
        "🔧 <b>Админ-панель</b>\n\nВыберите действие:",
        reply_markup=get_admin_menu()
    )


# ==================== Callback: Статистика ====================

@admin_router.callback_query(F.data == "admin_stats")
async def callback_admin_stats(callback: types.CallbackQuery):
    """Показать статистику"""
    await callback.answer()  # Мгновенный отклик!

    if not is_admin(callback.from_user.id):
        await callback.message.answer("Доступ запрещен!")
        return

    try:
        users_count = await get_users_count()
        active_tickets = await get_active_tickets_count()

        stats_text = (
            f"📊 <b>Статистика бота</b>\n\n"
            f"👥 Пользователей: {users_count}\n"
            f"🎫 Активных тикетов: {active_tickets}"
        )

        await callback.message.edit_text(
            stats_text,
            reply_markup=get_back_to_admin_menu()
        )
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        await callback.message.answer("Произошла ошибка при получении статистики")


# ==================== Callback: Начало рассылки ====================

@admin_router.callback_query(F.data == "admin_broadcast")
async def callback_admin_broadcast(callback: types.CallbackQuery, state: FSMContext):
    """Начать процесс рассылки"""
    await callback.answer()  # Мгновенный отклик!

    if not is_admin(callback.from_user.id):
        await callback.message.answer("Доступ запрещен!")
        return

    await state.set_state(BroadcastStates.waiting_for_message)
    await callback.message.edit_text(
        "📢 <b>Рассылка сообщений</b>\n\n"
        "Отправьте сообщение (текст или фото с подписью), которое хотите разослать всем пользователям.\n\n"
        "Для отмены отправьте /cancel"
    )


# ==================== FSM: Получение сообщения для рассылки ====================

@admin_router.message(BroadcastStates.waiting_for_message, Command("cancel"))
async def broadcast_cancel_command(message: types.Message, state: FSMContext):
    """Отмена рассылки через команду"""
    await state.clear()
    await message.answer("❌ Рассылка отменена.", reply_markup=get_admin_menu())


@admin_router.message(BroadcastStates.waiting_for_message)
async def broadcast_receive_message(message: types.Message, state: FSMContext):
    """Получение сообщения для рассылки и показ превью"""
    if not is_admin(message.from_user.id):
        return

    # Сохраняем данные сообщения
    await state.update_data(
        message_text=message.text or message.caption,
        message_photo=message.photo[-1].file_id if message.photo else None,
        message_html=message.html_text if message.text else (message.caption if message.caption else None),
    )

    # Показываем превью
    preview_text = "📢 <b>Превью рассылки:</b>\n\n"

    if message.photo:
        await message.answer_photo(
            photo=message.photo[-1].file_id,
            caption=preview_text + (message.html_text or ""),
            reply_markup=get_broadcast_confirm_menu()
        )
    else:
        await message.answer(
            preview_text + (message.html_text or ""),
            reply_markup=get_broadcast_confirm_menu()
        )

    await state.set_state(BroadcastStates.confirm)


# ==================== Callback: Подтверждение рассылки ====================

@admin_router.callback_query(F.data == "broadcast_confirm", BroadcastStates.confirm)
async def callback_broadcast_confirm(callback: types.CallbackQuery, state: FSMContext):
    """Подтверждение и запуск рассылки"""
    await callback.answer("Рассылка началась...")  # Мгновенный отклик!

    if not is_admin(callback.from_user.id):
        await callback.message.answer("Доступ запрещен!")
        return

    await callback.message.edit_reply_markup(reply_markup=None)

    data = await state.get_data()
    message_text = data.get("message_html")
    message_photo = data.get("message_photo")

    user_ids = await get_all_user_ids()
    total_users = len(user_ids)

    success_count = 0
    failed_count = 0

    status_message = await callback.message.answer(
        f"📢 Рассылка запущена...\n"
        f"Всего пользователей: {total_users}\n"
        f"Отправлено: 0\n"
        f"Ошибок: 0"
    )

    # Рассылка с обработкой ошибок и задержкой
    for i, user_id in enumerate(user_ids, 1):
        try:
            if message_photo:
                await callback.bot.send_photo(
                    chat_id=user_id,
                    photo=message_photo,
                    caption=message_text
                )
            else:
                await callback.bot.send_message(
                    chat_id=user_id,
                    text=message_text
                )
            success_count += 1
        except Exception as e:
            logger.error(f"Ошибка отправки рассылки пользователю {user_id}: {e}")
            failed_count += 1

        # Обновление статуса каждые 10 сообщений
        if i % 10 == 0 or i == total_users:
            try:
                await status_message.edit_text(
                    f"📢 Рассылка в процессе...\n"
                    f"Всего пользователей: {total_users}\n"
                    f"Отправлено: {success_count}\n"
                    f"Ошибок: {failed_count}"
                )
            except Exception:
                pass

        # Задержка для избежания лимитов Telegram (30 сообщений в секунду)
        await asyncio.sleep(0.05)

    await status_message.edit_text(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"Всего пользователей: {total_users}\n"
        f"✅ Успешно: {success_count}\n"
        f"❌ Ошибок: {failed_count}",
        reply_markup=get_admin_menu()
    )

    await state.clear()
    logger.info(f"Рассылка завершена: успешно={success_count}, ошибок={failed_count}")


@admin_router.callback_query(F.data == "broadcast_cancel", BroadcastStates.confirm)
async def callback_broadcast_cancel(callback: types.CallbackQuery, state: FSMContext):
    """Отмена рассылки"""
    await callback.answer()  # Мгновенный отклик!

    await state.clear()
    await callback.message.edit_text(
        "❌ Рассылка отменена.",
        reply_markup=get_admin_menu()
    )


# ==================== Callback: Возврат в меню / Закрыть ====================

@admin_router.callback_query(F.data == "admin_menu")
async def callback_admin_menu(callback: types.CallbackQuery, state: FSMContext):
    """Вернуться в главное меню админ-панели"""
    await callback.answer()  # Мгновенный отклик!

    await state.clear()
    await callback.message.edit_text(
        "🔧 <b>Админ-панель</b>\n\nВыберите действие:",
        reply_markup=get_admin_menu()
    )


@admin_router.callback_query(F.data == "admin_close")
async def callback_admin_close(callback: types.CallbackQuery, state: FSMContext):
    """Закрыть админ-панель"""
    await callback.answer()  # Мгновенный отклик!

    await state.clear()
    await callback.message.delete()


# ==================== Callback: Закрытие тикета по кнопке ====================

@admin_router.callback_query(F.data.startswith("close_ticket_"))
async def callback_close_ticket(callback: types.CallbackQuery):
    """Закрытие тикета по нажатию кнопки"""
    await callback.answer()  # Мгновенный отклик!

    if not is_admin(callback.from_user.id):
        await callback.message.answer("Доступ запрещен!")
        return

    try:
        # Извлекаем ticket_id из callback_data
        ticket_id = int(callback.data.split("_")[2])

        user_id = await get_ticket_author(ticket_id)
        if user_id:
            await close_ticket(ticket_id)

            # Обновляем сообщение с кнопкой (убираем кнопку, показываем статус)
            await callback.message.edit_text(
                callback.message.text + f"\n\n✅ <b>Тикет #{ticket_id} закрыт администратором {callback.from_user.mention_html()}</b>",
                reply_markup=None
            )

            # Уведомляем пользователя
            await callback.bot.send_message(
                user_id,
                f"✅ Ваш тикет #{ticket_id} был закрыт администратором.\n\nСпасибо за обращение!"
            )

            logger.info(f"Админ {callback.from_user.id} закрыл тикет #{ticket_id}")
        else:
            await callback.message.answer(f"❌ Тикет #{ticket_id} не найден в базе данных")

    except (ValueError, IndexError) as e:
        logger.error(f"Ошибка парсинга ticket_id из callback_data: {e}")
        await callback.message.answer("❌ Ошибка обработки запроса")
    except Exception as e:
        logger.error(f"Ошибка закрытия тикета через callback: {e}", exc_info=True)
        await callback.message.answer(f"❌ Ошибка: {str(e)}")


# ==================== Callback: Массовое закрытие тикетов ====================

@admin_router.callback_query(F.data == "admin_close_all_tickets")
async def callback_admin_close_all_tickets(callback: types.CallbackQuery):
    """Показать подтверждение перед массовым закрытием тикетов"""
    await callback.answer()  # Мгновенный отклик!

    if not is_admin(callback.from_user.id):
        await callback.message.answer("Доступ запрещен!")
        return

    try:
        active_tickets = await get_active_tickets_count()

        if active_tickets == 0:
            await callback.message.edit_text(
                "ℹ️ Нет открытых тикетов для закрытия.",
                reply_markup=get_admin_menu()
            )
            return

        await callback.message.edit_text(
            f"⚠️ <b>Массовое закрытие тикетов</b>\n\n"
            f"Вы уверены, что хотите закрыть все открытые тикеты (<b>{active_tickets} шт</b>)?\n\n"
            f"<i>Это действие необратимо!</i>",
            reply_markup=get_close_all_tickets_confirm_menu()
        )
    except Exception as e:
        logger.error(f"Ошибка при подготовке массового закрытия: {e}")
        await callback.message.answer("Произошла ошибка при получении информации о тикетах")


@admin_router.callback_query(F.data == "close_all_tickets_confirm")
async def callback_close_all_tickets_confirm(callback: types.CallbackQuery):
    """Выполнить массовое закрытие всех тикетов"""
    await callback.answer("Закрываю все тикеты...")  # Мгновенный отклик!

    if not is_admin(callback.from_user.id):
        await callback.message.answer("Доступ запрещен!")
        return

    try:
        # Эффективное массовое закрытие за один SQL-запрос
        closed_count = await close_all_tickets()

        await callback.message.edit_text(
            f"✅ <b>Массовое закрытие завершено!</b>\n\n"
            f"Закрыто тикетов: <b>{closed_count}</b>",
            reply_markup=get_admin_menu()
        )

        logger.info(f"Админ {callback.from_user.id} закрыл все тикеты (всего: {closed_count})")
    except Exception as e:
        logger.error(f"Ошибка при массовом закрытии тикетов: {e}", exc_info=True)
        await callback.message.edit_text(
            f"❌ Произошла ошибка при закрытии тикетов:\n{str(e)}",
            reply_markup=get_admin_menu()
        )


@admin_router.callback_query(F.data == "close_all_tickets_cancel")
async def callback_close_all_tickets_cancel(callback: types.CallbackQuery):
    """Отменить массовое закрытие тикетов"""
    await callback.answer()  # Мгновенный отклик!

    await callback.message.edit_text(
        "❌ Массовое закрытие отменено.",
        reply_markup=get_admin_menu()
    )


# ==================== Команда /close (закрыть тикет) ====================

@admin_router.message(Command("close"))
async def cmd_close(message: types.Message, command: Command):
    """Закрыть тикет по ID"""
    if not is_admin(message.from_user.id):
        await message.reply("Эта команда доступна только администраторам.")
        return

    try:
        ticket_id = int(command.args)
    except (ValueError, TypeError):
        await message.reply("Используйте: /close <ticket_id>")
        return

    try:
        user_id = await get_ticket_author(ticket_id)
        if user_id:
            await close_ticket(ticket_id)
            await message.answer(f"✅ Тикет #{ticket_id} был закрыт.")
            await message.bot.send_message(user_id, f"✅ Ваш тикет #{ticket_id} был закрыт администратором.\n\nСпасибо за обращение!")
        else:
            await message.answer(f"❌ Тикет #{ticket_id} не найден.")
    except Exception as e:
        logger.error(f"Ошибка закрытия тикета {ticket_id}: {e}")
        await message.answer("Произошла ошибка при закрытии тикета.")


# ==================== Ответ на пересланное сообщение ====================

@admin_router.message(F.reply_to_message)
async def admin_reply(message: types.Message):
    """Ответ администратора на сообщение пользователя"""
    if not is_admin(message.from_user.id):
        return

    try:
        replied_msg = message.reply_to_message
        user_id = None
        ticket_id = None

        # Способ 1: Ответ на пересланное сообщение от пользователя (forward_from)
        if replied_msg.forward_from:
            user_id = replied_msg.forward_from.id
            logger.info(f"Определен user_id через forward_from: {user_id}")

        # Способ 2: Ответ на пересланное сообщение (forward_origin для Telegram Bot API 6.0+)
        elif replied_msg.forward_origin:
            if replied_msg.forward_origin.type == "user":
                user_id = replied_msg.forward_origin.sender_user.id
                logger.info(f"Определен user_id через forward_origin: {user_id}")
            elif replied_msg.forward_origin.type == "hidden_user":
                logger.warning("Пользователь скрыл свой аккаунт при пересылке")

        # Способ 3: Парсинг ticket_id из текста уведомления бота
        if not user_id:
            text = replied_msg.text or replied_msg.caption

            if text and "Новый тикет #" in text:
                ticket_id_str = text.split('#')[1].split()[0]
                ticket_id = int(ticket_id_str)
                logger.info(f"Извлечен ticket_id из 'Новый тикет': {ticket_id}")

            elif text and "Сообщение по тикету #" in text:
                ticket_id_str = text.split('#')[1].split(':')[0]
                ticket_id = int(ticket_id_str)
                logger.info(f"Извлечен ticket_id из 'Сообщение по тикету': {ticket_id}")

            # Получаем user_id по ticket_id
            if ticket_id:
                user_id = await get_ticket_author(ticket_id)
                if not user_id:
                    await message.reply(f"❌ Тикет #{ticket_id} не найден в базе данных.")
                    return

        # Отправка ответа пользователю
        if user_id:
            # Экранируем HTML в тексте сообщения админа
            import html
            from aiogram.exceptions import TelegramAPIError, TelegramNetworkError

            admin_text = message.text or message.caption or '[Медиа без текста]'
            admin_text_escaped = html.escape(admin_text)

            if ticket_id:
                response_text = f"📩 <b>Ответ от администратора по тикету #{ticket_id}:</b>\n{admin_text_escaped}"
            else:
                response_text = f"📩 <b>Ответ от администратора:</b>\n{admin_text_escaped}"

            try:
                await message.bot.send_message(user_id, response_text)
                await message.answer("✅ Ответ успешно отправлен пользователю!")
                logger.info(f"Админ {message.from_user.id} отправил ответ пользователю {user_id}")
            except TelegramNetworkError as e:
                logger.error(f"Ошибка сети при отправке ответа пользователю {user_id}: {e}")
                await message.reply(
                    "❌ Не удалось отправить сообщение из-за проблем с подключением к Telegram.\n\n"
                    "Возможные причины:\n"
                    "• Проблемы с интернет-соединением\n"
                    "• Временные проблемы с Telegram API\n"
                    "• Блокировка Telegram в вашей сети\n\n"
                    "💡 Попробуйте отправить ответ позже."
                )
            except TelegramAPIError as e:
                if "bot was blocked by the user" in str(e).lower():
                    logger.warning(f"Пользователь {user_id} заблокировал бота")
                    await message.reply("❌ Пользователь заблокировал бота. Невозможно отправить сообщение.")
                elif "chat not found" in str(e).lower():
                    logger.warning(f"Чат с пользователем {user_id} не найден")
                    await message.reply("❌ Чат с пользователем не найден. Возможно, он удалил переписку.")
                else:
                    logger.error(f"Telegram API ошибка при отправке пользователю {user_id}: {e}")
                    await message.reply(f"❌ Ошибка Telegram API: {str(e)}")
        else:
            await message.reply(
                "❌ Не удалось определить получателя.\n\n"
                "💡 Убедитесь, что вы отвечаете на:\n"
                "• Пересланное сообщение пользователя\n"
                "• Уведомление бота 'Новый тикет #...'\n"
                "• Уведомление бота 'Сообщение по тикету #...'"
            )

    except (ValueError, IndexError) as e:
        logger.error(f"Ошибка парсинга тикета: {e}")
        await message.reply("❌ Ошибка парсинга номера тикета. Проверьте формат сообщения.")
    except Exception as e:
        logger.error(f"Ошибка отправки ответа пользователю: {e}", exc_info=True)
        await message.reply(f"❌ Произошла ошибка при отправке ответа:\n{str(e)}")
