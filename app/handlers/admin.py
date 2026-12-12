import asyncio
import logging
import re

from aiogram import Bot, F, Router, types
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.filters.command import CommandObject
from aiogram.fsm.context import FSMContext

from app.config import settings
from app.database.crud import (
    close_all_tickets,
    close_ticket,
    get_active_tickets_count,
    get_all_user_ids,
    get_ticket_author,
    get_ticket_id_by_message,
    get_ticket_rating_summary,
    get_user_open_ticket_id,
    get_user_ticket,
    get_users_count,
    link_ticket_message,
    link_ticket_message_copy,
)
from app.keyboards.admin_kb import (
    get_admin_menu,
    get_back_to_admin_menu,
    get_broadcast_confirm_menu,
    get_close_all_tickets_confirm_menu,
)
from app.keyboards.emojis import get_emoji_preview_markup
from app.keyboards.user_kb import get_ticket_rating_keyboard
from app.message_sync import sync_ticket_message_edit
from app.states import BroadcastStates
from app.ui import answer_ui, edit_ui, send_with_button_fallback

admin_router = Router(name="admin")
logger = logging.getLogger(__name__)


def is_admin(user_id: int) -> bool:
    return user_id in settings.get_admin_ids()


@admin_router.edited_message(F.from_user.id.in_(settings.get_admin_ids()))
async def admin_edited_message(message: types.Message) -> None:
    if message.from_user is None or not is_admin(message.from_user.id):
        return
    await sync_ticket_message_edit(message.bot, message)


def _admin_home_content() -> tuple[str, str]:
    return (
        "<h2>Панель поддержки</h2><p>Выберите нужный раздел.</p>",
        "<b>Панель поддержки</b>\n\nВыберите нужный раздел.",
    )


async def _authorized_callback(callback: types.CallbackQuery) -> bool:
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return False
    await callback.answer()
    return True


async def _notify_ticket_closed(bot: Bot, user_id: int, ticket_id: int) -> None:
    try:
        await bot.send_message(
            user_id,
            f"<b>Обращение #{ticket_id} закрыто</b>\n\n"
            "Если вопрос решён, оцените поддержку от 1 (не помогло) до 5 (всё отлично).",
            reply_markup=get_ticket_rating_keyboard(ticket_id),
        )
    except TelegramAPIError as error:
        logger.warning(
            "Не удалось отправить уведомление о закрытии #%s пользователю %s (%s)",
            ticket_id,
            user_id,
            type(error).__name__,
        )


@admin_router.message(Command("admin"))
async def cmd_admin(message: types.Message) -> None:
    if message.from_user is None or not is_admin(message.from_user.id):
        await message.answer("Эта команда доступна только администраторам.")
        return

    rich, fallback = _admin_home_content()
    await answer_ui(
        message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_admin_menu(),
    )


@admin_router.message(Command("emoji_preview"))
async def cmd_emoji_preview(message: types.Message) -> None:
    """Let an admin verify the supplied custom emoji IDs on the actual client."""
    if message.from_user is None or not is_admin(message.from_user.id):
        await message.answer("Эта команда доступна только администраторам.")
        return

    rich = (
        "<h2>Проверка иконок</h2>"
        "<p>Кнопки пронумерованы в порядке переданных ID. "
        "Нажатие покажет номер выбранной иконки.</p>"
        "<p>Привязка: 1 — новое обращение; 2 — FAQ; 3 — обращения; "
        "4 — назад; 5 — статистика; 6 — рассылка; 7 — опасное действие/отмена; "
        "8 — подтверждение.</p>"
        "<p>Если значки не отображаются, проверьте доступность ID для кнопок в Telegram.</p>"
    )
    fallback = (
        "<b>Проверка иконок</b>\n\n"
        "Кнопки пронумерованы в порядке переданных ID. "
        "Нажатие покажет номер выбранной иконки.\n"
        "Привязка: 1 — новое обращение; 2 — FAQ; 3 — обращения; 4 — назад; "
        "5 — статистика; 6 — рассылка; 7 — опасное действие/отмена; 8 — подтверждение.\n"
        "Если значки не отображаются, проверьте доступность ID для кнопок в Telegram."
    )
    await answer_ui(
        message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_emoji_preview_markup(),
    )


@admin_router.callback_query(F.data.startswith("emoji_preview:"))
async def callback_emoji_preview(callback: types.CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return
    try:
        index = int((callback.data or "").rsplit(":", 1)[1])
        await callback.answer(f"Иконка №{index}", show_alert=True)
    except (ValueError, IndexError):
        await callback.answer("Не удалось определить иконку", show_alert=True)


@admin_router.callback_query(F.data == "admin_stats")
async def callback_admin_stats(callback: types.CallbackQuery) -> None:
    if not await _authorized_callback(callback):
        return
    if callback.message is None:
        return

    try:
        users_count = await get_users_count()
        active_tickets = await get_active_tickets_count()
        average_rating, ratings_count = await get_ticket_rating_summary()
        rating_label = (
            f"{average_rating:.1f}/5 ({ratings_count})"
            if average_rating is not None
            else "пока нет оценок"
        )
        rich = (
            "<h2>Статистика</h2>"
            f"<ul><li>Пользователей: <b>{users_count}</b></li>"
            f"<li>Открытых обращений: <b>{active_tickets}</b></li>"
            f"<li>Оценка поддержки: <b>{rating_label}</b></li></ul>"
        )
        fallback = (
            "<b>Статистика</b>\n\n"
            f"Пользователей: <b>{users_count}</b>\n"
            f"Открытых обращений: <b>{active_tickets}</b>\n"
            f"Оценка поддержки: <b>{rating_label}</b>"
        )
        await edit_ui(
            callback.message,
            rich_html=rich,
            fallback_html=fallback,
            reply_markup=get_back_to_admin_menu(),
        )
    except Exception as error:
        logger.error("Не удалось получить статистику (%s)", type(error).__name__)
        await callback.message.answer("Не удалось получить статистику. Попробуйте позже.")


@admin_router.callback_query(F.data == "admin_broadcast")
async def callback_admin_broadcast(
    callback: types.CallbackQuery,
    state: FSMContext,
) -> None:
    if not await _authorized_callback(callback):
        return
    if callback.message is None:
        return

    await state.set_state(BroadcastStates.waiting_for_message)
    await edit_ui(
        callback.message,
        rich_html=(
            "<h2>Рассылка</h2>"
            "<p>Отправьте сообщение, которое хотите разослать. "
            "Поддерживаются текст и обычные медиа Telegram.</p>"
            "<p>Перед отправкой будет показано превью. Для отмены используйте /cancel.</p>"
        ),
        fallback_html=(
            "<b>Рассылка</b>\n\n"
            "Отправьте сообщение, которое хотите разослать. Поддерживаются текст и обычные медиа Telegram.\n"
            "Перед отправкой будет показано превью. Для отмены используйте /cancel."
        ),
        reply_markup=None,
    )


@admin_router.message(BroadcastStates.waiting_for_message, Command("cancel"))
@admin_router.message(BroadcastStates.confirm, Command("cancel"))
async def broadcast_cancel_command(
    message: types.Message,
    state: FSMContext,
) -> None:
    if message.from_user is None or not is_admin(message.from_user.id):
        return

    data = await state.get_data()
    preview_message_id = data.get("preview_message_id")
    source_chat_id = data.get("source_chat_id")
    if isinstance(source_chat_id, int) and isinstance(preview_message_id, int):
        try:
            await message.bot.edit_message_reply_markup(
                chat_id=source_chat_id,
                message_id=preview_message_id,
                reply_markup=None,
            )
        except TelegramAPIError as error:
            logger.info("Не удалось убрать кнопки превью рассылки (%s)", type(error).__name__)

    await state.clear()
    await answer_ui(
        message,
        rich_html="<h2>Рассылка отменена</h2><p>Вы вернулись в панель поддержки.</p>",
        fallback_html="<b>Рассылка отменена</b>\n\nВы вернулись в панель поддержки.",
        reply_markup=get_admin_menu(),
    )


@admin_router.message(BroadcastStates.sending, Command("cancel"))
async def broadcast_cancel_during_send(message: types.Message) -> None:
    if message.from_user is None or not is_admin(message.from_user.id):
        return
    await message.answer("Рассылка уже запущена и будет завершена. /cancel не остановит отправку.")


@admin_router.message(BroadcastStates.waiting_for_message)
async def broadcast_receive_message(
    message: types.Message,
    state: FSMContext,
) -> None:
    if message.from_user is None or not is_admin(message.from_user.id):
        return
    if message.text and message.text.startswith("/"):
        await message.answer("Отправьте сообщение для превью или используйте /cancel.")
        return

    await state.update_data(
        source_chat_id=message.chat.id,
        source_message_id=message.message_id,
    )
    await message.answer(
        "Превью рассылки — ниже копия исходного сообщения. Подтвердите или отмените отправку."
    )
    try:
        preview = await send_with_button_fallback(
            message.bot.copy_message,
            chat_id=message.chat.id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            parse_mode=None,
            reply_markup=get_broadcast_confirm_menu(),
        )
    except TelegramAPIError as error:
        logger.warning("Не удалось показать превью рассылки (%s)", type(error).__name__)
        await message.answer(
            "Не удалось создать превью этого типа сообщения. Попробуйте отправить другой формат."
        )
        return

    await state.update_data(preview_message_id=preview.message_id)
    await state.set_state(BroadcastStates.confirm)


@admin_router.callback_query(F.data == "broadcast_confirm", BroadcastStates.confirm)
async def callback_broadcast_confirm(
    callback: types.CallbackQuery,
    state: FSMContext,
) -> None:
    if not await _authorized_callback(callback):
        return
    if callback.message is None:
        return

    await callback.message.edit_reply_markup(reply_markup=None)
    data = await state.get_data()
    source_chat_id = data.get("source_chat_id")
    source_message_id = data.get("source_message_id")
    if not isinstance(source_chat_id, int) or not isinstance(source_message_id, int):
        await state.clear()
        await callback.message.answer("Превью рассылки устарело. Запустите рассылку заново.")
        return

    # Consume confirmation before sending to prevent duplicate campaigns.
    await state.set_state(BroadcastStates.sending)
    user_ids = await get_all_user_ids()
    total_users = len(user_ids)
    success_count = 0
    failed_count = 0

    status_message = await callback.message.answer(
        f"Рассылка запущена. Всего получателей: {total_users}.\nОтправлено: 0 · Ошибок: 0"
    )

    for index, user_id in enumerate(user_ids, start=1):
        try:
            await callback.bot.copy_message(
                chat_id=user_id,
                from_chat_id=source_chat_id,
                message_id=source_message_id,
                parse_mode=None,
            )
            success_count += 1
        except TelegramAPIError as error:
            logger.warning(
                "Не удалось отправить рассылку пользователю %s (%s)",
                user_id,
                type(error).__name__,
            )
            failed_count += 1

        if index % 10 == 0 or index == total_users:
            try:
                await status_message.edit_text(
                    f"Рассылка выполняется. Всего: {total_users}.\n"
                    f"Отправлено: {success_count} · Ошибок: {failed_count}"
                )
            except TelegramAPIError:
                pass
        await asyncio.sleep(0.05)

    completed_rich = (
        "<h2>Рассылка завершена</h2>"
        f"<ul><li>Всего получателей: {total_users}</li>"
        f"<li>Доставлено: {success_count}</li><li>Ошибок: {failed_count}</li></ul>"
    )
    completed_fallback = (
        "<b>Рассылка завершена</b>\n\n"
        f"Всего получателей: {total_users}\n"
        f"Доставлено: {success_count}\nОшибок: {failed_count}"
    )
    await edit_ui(
        status_message,
        rich_html=completed_rich,
        fallback_html=completed_fallback,
        reply_markup=get_admin_menu(),
    )
    await state.clear()
    logger.info(
        "Рассылка завершена: доставлено=%s, ошибок=%s",
        success_count,
        failed_count,
    )


@admin_router.callback_query(F.data == "broadcast_cancel", BroadcastStates.confirm)
async def callback_broadcast_cancel(
    callback: types.CallbackQuery,
    state: FSMContext,
) -> None:
    if not await _authorized_callback(callback):
        return
    await state.clear()
    if callback.message is None:
        return

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except TelegramAPIError as error:
        logger.info("Не удалось убрать кнопки превью рассылки (%s)", type(error).__name__)
    await answer_ui(
        callback.message,
        rich_html="<h2>Рассылка отменена</h2><p>Вы вернулись в панель поддержки.</p>",
        fallback_html="<b>Рассылка отменена</b>\n\nВы вернулись в панель поддержки.",
        reply_markup=get_admin_menu(),
    )


@admin_router.callback_query(F.data == "admin_menu")
async def callback_admin_menu(
    callback: types.CallbackQuery,
    state: FSMContext,
) -> None:
    if not await _authorized_callback(callback):
        return
    await state.clear()
    if callback.message is None:
        return
    rich, fallback = _admin_home_content()
    await edit_ui(
        callback.message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_admin_menu(),
    )


@admin_router.callback_query(F.data == "admin_close")
async def callback_admin_close(
    callback: types.CallbackQuery,
    state: FSMContext,
) -> None:
    if not await _authorized_callback(callback):
        return
    await state.clear()
    if callback.message is not None:
        await callback.message.delete()


@admin_router.callback_query(F.data.startswith("close_ticket_"))
async def callback_close_ticket(callback: types.CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return
    await callback.answer()
    if callback.message is None:
        return

    try:
        ticket_id = int((callback.data or "").rsplit("_", 1)[1])
        user_id = await get_ticket_author(ticket_id)
        if user_id is None:
            await callback.message.answer(f"Обращение #{ticket_id} не найдено.")
            return

        if not await close_ticket(ticket_id):
            await edit_ui(
                callback.message,
                rich_html=f"<h2>Обращение #{ticket_id} уже закрыто</h2>",
                fallback_html=f"<b>Обращение #{ticket_id} уже закрыто</b>",
                reply_markup=None,
            )
            return

        rich = (
            f"<h2>Обращение #{ticket_id} закрыто</h2>"
            f"<p>Закрыл оператор {callback.from_user.mention_html()}.</p>"
        )
        fallback = (
            f"<b>Обращение #{ticket_id} закрыто</b>\n"
            f"Закрыл оператор {callback.from_user.mention_html()}."
        )
        await edit_ui(callback.message, rich_html=rich, fallback_html=fallback, reply_markup=None)
        await _notify_ticket_closed(callback.bot, user_id, ticket_id)
    except (ValueError, IndexError):
        await callback.message.answer("Не удалось определить номер обращения.")
    except TelegramAPIError as error:
        logger.warning("Не удалось закрыть обращение через кнопку (%s)", type(error).__name__)
        await callback.message.answer("Не удалось закрыть обращение. Попробуйте ещё раз.")


@admin_router.callback_query(F.data == "admin_close_all_tickets")
async def callback_admin_close_all_tickets(callback: types.CallbackQuery) -> None:
    if not await _authorized_callback(callback):
        return
    if callback.message is None:
        return

    try:
        active_tickets = await get_active_tickets_count()
        if active_tickets == 0:
            await edit_ui(
                callback.message,
                rich_html="<h2>Открытых обращений нет</h2>",
                fallback_html="<b>Открытых обращений нет</b>",
                reply_markup=get_admin_menu(),
            )
            return

        await edit_ui(
            callback.message,
            rich_html=(
                "<h2>Закрыть все обращения?</h2>"
                f"<p>Будут закрыты <b>{active_tickets}</b> открытых обращений.</p>"
                "<blockquote>Это действие нельзя отменить.</blockquote>"
            ),
            fallback_html=(
                "<b>Закрыть все обращения?</b>\n\n"
                f"Будут закрыты <b>{active_tickets}</b> открытых обращений.\n"
                "Это действие нельзя отменить."
            ),
            reply_markup=get_close_all_tickets_confirm_menu(),
        )
    except Exception as error:
        logger.error("Не удалось подготовить массовое закрытие (%s)", type(error).__name__)
        await callback.message.answer("Не удалось загрузить список открытых обращений.")


@admin_router.callback_query(F.data == "close_all_tickets_confirm")
async def callback_close_all_tickets_confirm(callback: types.CallbackQuery) -> None:
    if not await _authorized_callback(callback):
        return
    if callback.message is None:
        return

    try:
        closed_count = await close_all_tickets()
        await edit_ui(
            callback.message,
            rich_html=(
                "<h2>Массовое закрытие завершено</h2>"
                f"<p>Закрыто обращений: <b>{closed_count}</b></p>"
            ),
            fallback_html=(
                "<b>Массовое закрытие завершено</b>\n\n"
                f"Закрыто обращений: <b>{closed_count}</b>"
            ),
            reply_markup=get_admin_menu(),
        )
    except Exception as error:
        logger.error("Не удалось закрыть все обращения (%s)", type(error).__name__)
        await callback.message.answer("Не удалось закрыть обращения. Попробуйте позже.")


@admin_router.callback_query(F.data == "close_all_tickets_cancel")
async def callback_close_all_tickets_cancel(callback: types.CallbackQuery) -> None:
    if not await _authorized_callback(callback):
        return
    if callback.message is not None:
        await edit_ui(
            callback.message,
            rich_html="<h2>Массовое закрытие отменено</h2>",
            fallback_html="<b>Массовое закрытие отменено</b>",
            reply_markup=get_admin_menu(),
        )


@admin_router.message(Command("close"))
async def cmd_close(message: types.Message, command: CommandObject) -> None:
    if message.from_user is None or not is_admin(message.from_user.id):
        await message.reply("Эта команда доступна только администраторам.")
        return

    try:
        ticket_id = int(command.args or "")
    except (ValueError, TypeError):
        await message.reply("Используйте: /close <номер обращения>")
        return

    user_id = await get_ticket_author(ticket_id)
    if user_id is None:
        await message.answer(f"Обращение #{ticket_id} не найдено.")
        return

    if not await close_ticket(ticket_id):
        await message.answer(f"Обращение #{ticket_id} уже закрыто.")
        return
    await message.answer(f"Обращение #{ticket_id} закрыто.")
    await _notify_ticket_closed(message.bot, user_id, ticket_id)


@admin_router.message(F.reply_to_message)
async def admin_reply(message: types.Message) -> None:
    """Deliver an operator reply by copying any supported Telegram message."""
    if message.from_user is None or not is_admin(message.from_user.id):
        return
    replied_message = message.reply_to_message
    if replied_message is None:
        return

    ticket_id = await get_ticket_id_by_message(
        replied_message.chat.id,
        replied_message.message_id,
    )

    # Compatibility for replies to notifications sent before message-link storage
    # was introduced. New notifications always use the persistent lookup above.
    if ticket_id is None:
        source_text = replied_message.text or replied_message.caption or ""
        match = re.search(r"(?:обращение|тикет)\s*#(\d+)", source_text, re.IGNORECASE)
        if match:
            ticket_id = int(match.group(1))
        elif replied_message.forward_origin and replied_message.forward_origin.type == "user":
            ticket_id = await get_user_open_ticket_id(
                replied_message.forward_origin.sender_user.id
            )

    if ticket_id is None:
        await message.reply(
            "Не удалось определить обращение. Ответьте на сообщение пользователя "
            "или на уведомление бота о тикете."
        )
        return

    user_id = await get_ticket_author(ticket_id)
    if user_id is None:
        await message.reply(f"Обращение #{ticket_id} не найдено.")
        return
    ticket = await get_user_ticket(ticket_id, user_id)
    if ticket is None or ticket["status"] != "open":
        await message.reply(f"Обращение #{ticket_id} уже закрыто. Создайте новое для продолжения.")
        return

    try:
        copied = await message.bot.copy_message(
            chat_id=user_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            parse_mode=None,
        )
        await link_ticket_message(ticket_id, user_id, copied.message_id)
        await link_ticket_message(ticket_id, message.chat.id, message.message_id)
        await link_ticket_message_copy(
            ticket_id,
            message.chat.id,
            message.message_id,
            user_id,
            copied.message_id,
            source_has_caption=message.caption is not None,
        )
        await message.answer(f"Ответ по обращению #{ticket_id} отправлен пользователю.")
    except TelegramAPIError as error:
        logger.warning(
            "Не удалось доставить ответ по обращению #%s (%s)",
            ticket_id,
            type(error).__name__,
        )
        await message.reply(
            "Не удалось доставить ответ. Возможно, пользователь заблокировал бота "
            "или этот тип сообщения нельзя скопировать."
        )