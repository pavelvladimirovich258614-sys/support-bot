import asyncio
import html
import logging

from aiogram import Bot, F, Router, types
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext

from app.config import settings
from app.database.crud import (
    get_or_create_open_ticket,
    get_or_create_user,
    get_user_open_ticket_id,
    get_user_ticket,
    get_user_tickets,
    link_ticket_message,
    link_ticket_message_copy,
    save_ticket_rating,
)
from app.keyboards.admin_kb import get_close_ticket_button
from app.keyboards.user_kb import (
    get_back_to_user_menu,
    get_cancel_ticket_creation,
    get_faq_menu,
    get_user_menu,
    get_user_ticket_detail,
    get_user_ticket_list,
)
from app.message_sync import sync_ticket_message_edit
from app.states import UserTicketStates
from app.ui import answer_ui, edit_ui, send_with_button_fallback

user_router = Router(name="user")
logger = logging.getLogger(__name__)


def _main_screen(name: str, ticket_id: int | None = None) -> tuple[str, str]:
    safe_name = html.escape(name or "друг")
    if ticket_id is None:
        rich = (
            "<h2>Поддержка</h2>"
            f"<p>Здравствуйте, <b>{safe_name}</b>!</p>"
            "<p>Здесь можно найти ответ на частый вопрос или написать оператору.</p>"
        )
        fallback = (
            f"<b>Поддержка</b>\n\nЗдравствуйте, <b>{safe_name}</b>!\n"
            "Здесь можно найти ответ на частый вопрос или написать оператору."
        )
        return rich, fallback

    rich = (
        "<h2>Поддержка</h2>"
        f"<p>Здравствуйте, <b>{safe_name}</b>!</p>"
        f"<blockquote>У вас есть открытое обращение <b>#{ticket_id}</b>. "
        "Напишите сообщение в чат, чтобы продолжить диалог.</blockquote>"
    )
    fallback = (
        f"<b>Поддержка</b>\n\nЗдравствуйте, <b>{safe_name}</b>!\n"
        f"У вас есть открытое обращение <b>#{ticket_id}</b>. "
        "Напишите сообщение в чат, чтобы продолжить диалог."
    )
    return rich, fallback


def _ticket_status_label(status: str) -> str:
    return {
        "open": "Открыто",
        "closed": "Закрыто",
    }.get(status, status.capitalize())


def _ticket_date(value: object) -> str:
    if value is None:
        return "дата не указана"
    return str(value).replace("T", " ")[:16]


async def notify_admins(
    bot: Bot,
    ticket_id: int,
    message: types.Message,
    is_new: bool = True,
) -> None:
    """Send a ticket notice and persist the message IDs used for reply routing."""
    admin_ids = settings.get_admin_ids()
    if not admin_ids:
        logger.error("Не настроены ADMIN_IDS; тикет #%s некуда направить", ticket_id)
        return

    async def send_to_admin(admin_id: int) -> bool:
        try:
            if is_new:
                title = (
                    f"🆕 <b>Новое обращение #{ticket_id}</b> от "
                    f"{message.from_user.mention_html()}"
                )
            else:
                title = f"💬 <b>Новое сообщение по обращению #{ticket_id}</b>"

            header = await send_with_button_fallback(
                bot.send_message,
                chat_id=admin_id,
                text=title,
                reply_markup=get_close_ticket_button(ticket_id),
            )
            await link_ticket_message(ticket_id, admin_id, header.message_id)

            forwarded = await bot.forward_message(
                chat_id=admin_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            await link_ticket_message(ticket_id, admin_id, forwarded.message_id)
            await link_ticket_message_copy(
                ticket_id,
                message.chat.id,
                message.message_id,
                admin_id,
                forwarded.message_id,
                source_has_caption=message.caption is not None,
            )
            return True
        except TelegramAPIError as error:
            # Avoid logging request URLs, which may contain the bot token in older
            # aiogram releases. The exception class is enough to diagnose this path.
            logger.warning(
                "Не удалось отправить обращение #%s админу %s (%s)",
                ticket_id,
                admin_id,
                type(error).__name__,
            )
            return False

    results = await asyncio.gather(
        *(send_to_admin(admin_id) for admin_id in admin_ids),
        return_exceptions=True,
    )
    if not any(result is True for result in results):
        logger.error("Обращение #%s не доставлено ни одному администратору", ticket_id)


@user_router.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext) -> None:
    user = message.from_user
    if user is None:
        return

    await state.clear()
    await get_or_create_user(user.id, user.username, user.first_name, user.last_name)
    open_ticket_id = await get_user_open_ticket_id(user.id)
    rich, fallback = _main_screen(user.first_name, open_ticket_id)
    await answer_ui(
        message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_user_menu(),
    )


@user_router.message(Command("help"))
async def cmd_help(message: types.Message) -> None:
    rich = (
        "<h2>Как связаться с поддержкой</h2>"
        "<ol><li>Нажмите «Создать обращение».</li>"
        "<li>Опишите вопрос и при необходимости приложите файл или скриншот.</li>"
        "<li>Продолжайте переписку здесь — сообщения попадут в вашу заявку.</li></ol>"
        "<p>Не отправляйте пароли и коды подтверждения.</p>"
    )
    fallback = (
        "<b>Как связаться с поддержкой</b>\n\n"
        "1. Нажмите «Создать обращение».\n"
        "2. Опишите вопрос и при необходимости приложите файл или скриншот.\n"
        "3. Продолжайте переписку здесь — сообщения попадут в вашу заявку.\n\n"
        "Не отправляйте пароли и коды подтверждения."
    )
    await answer_ui(message, rich_html=rich, fallback_html=fallback, reply_markup=get_user_menu())


@user_router.message(Command("cancel"))
async def user_cancel_command(message: types.Message, state: FSMContext) -> None:
    await state.clear()
    await answer_ui(
        message,
        rich_html="<h2>Действие отменено</h2><p>Вы вернулись в главное меню.</p>",
        fallback_html="<b>Действие отменено</b>\n\nВы вернулись в главное меню.",
        reply_markup=get_user_menu(),
    )


@user_router.callback_query(F.data == "user:menu")
async def callback_user_menu(callback: types.CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.clear()
    if callback.message is None:
        return
    open_ticket_id = await get_user_open_ticket_id(callback.from_user.id)
    rich, fallback = _main_screen(callback.from_user.first_name, open_ticket_id)
    await edit_ui(
        callback.message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_user_menu(),
    )


@user_router.callback_query(F.data == "user:new_ticket")
async def callback_user_new_ticket(callback: types.CallbackQuery, state: FSMContext) -> None:
    if callback.message is None:
        await callback.answer()
        return

    open_ticket_id = await get_user_open_ticket_id(callback.from_user.id)
    if open_ticket_id is not None:
        await callback.answer("У вас уже есть открытое обращение", show_alert=True)
        rich, fallback = _main_screen(callback.from_user.first_name, open_ticket_id)
        await edit_ui(
            callback.message,
            rich_html=rich,
            fallback_html=fallback,
            reply_markup=get_user_menu(),
        )
        return

    await callback.answer()
    await state.set_state(UserTicketStates.waiting_for_message)
    await edit_ui(
        callback.message,
        rich_html=(
            "<h2>Новое обращение</h2>"
            "<p>Опишите вопрос одним сообщением. Можно приложить фото, видео или документ.</p>"
            "<p>Для отмены нажмите кнопку ниже или отправьте /cancel.</p>"
        ),
        fallback_html=(
            "<b>Новое обращение</b>\n\n"
            "Опишите вопрос одним сообщением. Можно приложить фото, видео или документ.\n\n"
            "Для отмены нажмите кнопку ниже или отправьте /cancel."
        ),
        reply_markup=get_cancel_ticket_creation(),
    )


@user_router.callback_query(F.data == "user:cancel_ticket")
async def callback_user_cancel_ticket(
    callback: types.CallbackQuery,
    state: FSMContext,
) -> None:
    await callback.answer("Создание обращения отменено")
    await state.clear()
    if callback.message is None:
        return
    rich, fallback = _main_screen(callback.from_user.first_name)
    await edit_ui(
        callback.message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_user_menu(),
    )


@user_router.callback_query(F.data == "user:faq")
async def callback_user_faq(callback: types.CallbackQuery) -> None:
    await callback.answer()
    if callback.message is None:
        return
    rich = (
        "<h2>Частые вопросы</h2>"
        "<details><summary>Как отправить обращение?</summary>"
        "<p>Нажмите «Создать обращение», напишите вопрос и приложите файл, если он поможет разобраться.</p></details>"
        "<details><summary>Как узнать статус?</summary>"
        "<p>Откройте раздел «Мои обращения». Новые сообщения по активной заявке отправляйте прямо в этот чат.</p></details>"
        "<details><summary>Какие данные не нужно отправлять?</summary>"
        "<p>Не отправляйте пароли, коды подтверждения и данные банковских карт.</p></details>"
    )
    fallback = (
        "<b>Частые вопросы</b>\n\n"
        "<b>Как отправить обращение?</b>\nНажмите «Создать обращение», напишите вопрос и при необходимости приложите файл.\n\n"
        "<b>Как узнать статус?</b>\nОткройте раздел «Мои обращения». По активной заявке можно писать прямо в этот чат.\n\n"
        "<b>Какие данные не отправлять?</b>\nНе отправляйте пароли, коды подтверждения и данные банковских карт."
    )
    await edit_ui(
        callback.message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_faq_menu(),
    )


@user_router.callback_query(F.data == "user:tickets")
async def callback_user_tickets(callback: types.CallbackQuery) -> None:
    await callback.answer()
    if callback.message is None:
        return

    tickets = await get_user_tickets(callback.from_user.id)
    prepared = [
        {
            **ticket,
            "status_label": _ticket_status_label(str(ticket["status"])),
        }
        for ticket in tickets
    ]
    if not prepared:
        rich = "<h2>Мои обращения</h2><p>Пока у вас нет обращений.</p>"
        fallback = "<b>Мои обращения</b>\n\nПока у вас нет обращений."
    else:
        items = "".join(
            "<li><b>#{id}</b> — {status} · {date}</li>".format(
                id=ticket["id"],
                status=html.escape(str(ticket["status_label"])),
                date=html.escape(_ticket_date(ticket["created_at"])),
            )
            for ticket in prepared
        )
        rich = f"<h2>Мои обращения</h2><ul>{items}</ul>"
        fallback_lines = "\n".join(
            "• <b>#{}</b> — {} · {}".format(
                ticket["id"],
                html.escape(str(ticket["status_label"])),
                html.escape(_ticket_date(ticket["created_at"])),
            )
            for ticket in prepared
        )
        fallback = f"<b>Мои обращения</b>\n\n{fallback_lines}"

    await edit_ui(
        callback.message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_user_ticket_list(prepared),
    )


@user_router.callback_query(F.data.startswith("ticket_rating:"))
async def callback_ticket_rating(callback: types.CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    try:
        if len(parts) != 3:
            raise ValueError
        ticket_id = int(parts[1])
        rating = int(parts[2])
        if not 1 <= rating <= 5:
            raise ValueError
    except ValueError:
        await callback.answer("Некорректная оценка", show_alert=True)
        return

    ticket = await get_user_ticket(ticket_id, callback.from_user.id)
    if ticket is None or ticket["status"] != "closed":
        await callback.answer("Это обращение нельзя оценить", show_alert=True)
        return
    if not await save_ticket_rating(ticket_id, callback.from_user.id, rating):
        await callback.answer("Не удалось сохранить оценку", show_alert=True)
        return

    await callback.answer("Спасибо за оценку!")
    if callback.message is not None:
        await edit_ui(
            callback.message,
            rich_html=(
                f"<h2>Спасибо за отзыв</h2>"
                f"<p>Вы оценили решение обращения #{ticket_id} на <b>{rating}/5</b>.</p>"
            ),
            fallback_html=(
                f"<b>Спасибо за отзыв</b>\n\n"
                f"Вы оценили решение обращения #{ticket_id} на <b>{rating}/5</b>."
            ),
            reply_markup=get_back_to_user_menu(),
        )


@user_router.callback_query(F.data.startswith("user:ticket:"))
async def callback_user_ticket_detail(callback: types.CallbackQuery) -> None:
    if callback.message is None:
        await callback.answer()
        return
    if callback.message.chat.type != ChatType.PRIVATE:
        await callback.answer("Откройте бота в личном чате", show_alert=True)
        return

    try:
        ticket_id = int(callback.data.rsplit(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Не удалось найти обращение", show_alert=True)
        return

    ticket = await get_user_ticket(ticket_id, callback.from_user.id)
    if ticket is None:
        await callback.answer("Обращение не найдено", show_alert=True)
        return
    await callback.answer()

    status = _ticket_status_label(str(ticket["status"]))
    date = html.escape(_ticket_date(ticket["created_at"]))
    if ticket["status"] == "open":
        next_step = "Чтобы продолжить открытое обращение, отправьте сообщение в этот чат."
    else:
        next_step = "Это обращение закрыто. Для нового вопроса создайте новое обращение из меню."
    rich = (
        f"<h2>Обращение #{ticket_id}</h2>"
        f"<p>Статус: <b>{html.escape(status)}</b></p>"
        f"<p>Создано: {date}</p>"
        f"<p>{html.escape(next_step)}</p>"
    )
    fallback = (
        f"<b>Обращение #{ticket_id}</b>\n\n"
        f"Статус: <b>{html.escape(status)}</b>\n"
        f"Создано: {date}\n\n"
        f"{html.escape(next_step)}"
    )
    await edit_ui(
        callback.message,
        rich_html=rich,
        fallback_html=fallback,
        reply_markup=get_user_ticket_detail(),
    )


@user_router.edited_message(F.chat.type == ChatType.PRIVATE)
async def user_edited_message(message: types.Message) -> None:
    user = message.from_user
    if user is None or user.is_bot or user.id in settings.get_admin_ids():
        return
    await sync_ticket_message_edit(message.bot, message)


@user_router.message(F.chat.type == ChatType.PRIVATE)
async def user_message(message: types.Message, state: FSMContext) -> None:
    """Route user text and media into an open ticket, creating one as needed."""
    user = message.from_user
    if user is None or user.is_bot or user.id in settings.get_admin_ids():
        return
    if message.text and message.text.startswith("/"):
        return

    await get_or_create_user(user.id, user.username, user.first_name, user.last_name)
    ticket_id, is_new = await get_or_create_open_ticket(user.id)
    await link_ticket_message(ticket_id, message.chat.id, message.message_id)

    await notify_admins(message.bot, ticket_id, message, is_new=is_new)
    await state.clear()

    if is_new:
        await answer_ui(
            message,
            rich_html=(
                f"<h2>Обращение #{ticket_id} создано</h2>"
                "<p>Сообщение передано оператору. Ответ придёт в этот чат.</p>"
                "<p>Дополнительные детали и файлы можно присылать сюда же.</p>"
            ),
            fallback_html=(
                f"<b>Обращение #{ticket_id} создано</b>\n\n"
                "Сообщение передано оператору. Ответ придёт в этот чат.\n"
                "Дополнительные детали и файлы можно присылать сюда же."
            ),
            reply_markup=get_back_to_user_menu(),
        )
