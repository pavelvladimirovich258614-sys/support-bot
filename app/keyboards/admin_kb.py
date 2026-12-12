from aiogram.enums import ButtonStyle
from aiogram.types import InlineKeyboardMarkup

from app.keyboards.emojis import action_button


def get_admin_menu() -> InlineKeyboardMarkup:
    """Главное меню админ-панели."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Статистика",
                    callback_data="admin_stats",
                    emoji="statistics",
                )
            ],
            [
                action_button(
                    text="Рассылка",
                    callback_data="admin_broadcast",
                    emoji="broadcast",
                )
            ],
            [
                action_button(
                    text="Закрыть все обращения",
                    callback_data="admin_close_all_tickets",
                    emoji="danger",
                    style=ButtonStyle.DANGER,
                )
            ],
            [
                action_button(
                    text="Закрыть панель",
                    callback_data="admin_close",
                    emoji="back",
                )
            ],
        ]
    )


def get_broadcast_confirm_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Подтвердить",
                    callback_data="broadcast_confirm",
                    emoji="confirm",
                    style=ButtonStyle.SUCCESS,
                ),
                action_button(
                    text="Отмена",
                    callback_data="broadcast_cancel",
                    emoji="danger",
                    style=ButtonStyle.DANGER,
                ),
            ],
        ]
    )


def get_close_all_tickets_confirm_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Да, закрыть",
                    callback_data="close_all_tickets_confirm",
                    emoji="confirm",
                    style=ButtonStyle.SUCCESS,
                ),
                action_button(
                    text="Отмена",
                    callback_data="close_all_tickets_cancel",
                    emoji="danger",
                    style=ButtonStyle.DANGER,
                ),
            ],
        ]
    )


def get_back_to_admin_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Назад в меню",
                    callback_data="admin_menu",
                    emoji="back",
                )
            ],
        ]
    )


def get_close_ticket_button(ticket_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text=f"Закрыть обращение #{ticket_id}",
                    callback_data=f"close_ticket_{ticket_id}",
                    emoji="danger",
                    style=ButtonStyle.DANGER,
                )
            ],
        ]
    )
