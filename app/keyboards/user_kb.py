from aiogram.enums import ButtonStyle
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.keyboards.emojis import action_button


def get_user_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Создать обращение",
                    callback_data="user:new_ticket",
                    emoji="new_ticket",
                    style=ButtonStyle.PRIMARY,
                )
            ],
            [
                action_button(
                    text="Частые вопросы",
                    callback_data="user:faq",
                    emoji="faq",
                )
            ],
            [
                action_button(
                    text="Мои обращения",
                    callback_data="user:tickets",
                    emoji="my_tickets",
                )
            ],
        ]
    )


def get_back_to_user_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="В меню",
                    callback_data="user:menu",
                    emoji="back",
                )
            ]
        ]
    )


def get_faq_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Создать обращение",
                    callback_data="user:new_ticket",
                    emoji="new_ticket",
                    style=ButtonStyle.PRIMARY,
                )
            ],
            [
                action_button(
                    text="В меню",
                    callback_data="user:menu",
                    emoji="back",
                )
            ],
        ]
    )


def get_cancel_ticket_creation() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="Отмена",
                    callback_data="user:cancel_ticket",
                    emoji="danger",
                    style=ButtonStyle.DANGER,
                )
            ]
        ]
    )


def get_user_ticket_list(tickets: list[dict[str, object]]) -> InlineKeyboardMarkup:
    rows = [
        [
            action_button(
                text=f"Обращение #{ticket['id']} · {ticket['status_label']}",
                callback_data=f"user:ticket:{ticket['id']}",
                emoji="my_tickets",
            )
        ]
        for ticket in tickets
    ]
    rows.append(
        [
            action_button(
                text="Новое обращение",
                callback_data="user:new_ticket",
                emoji="new_ticket",
                style=ButtonStyle.PRIMARY,
            )
        ]
    )
    rows.append(
        [
            action_button(
                text="В меню",
                callback_data="user:menu",
                emoji="back",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_user_ticket_detail() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                action_button(
                    text="К списку обращений",
                    callback_data="user:tickets",
                    emoji="my_tickets",
                )
            ],
            [
                action_button(
                    text="В меню",
                    callback_data="user:menu",
                    emoji="back",
                )
            ],
        ]
    )


def get_ticket_rating_keyboard(ticket_id: int) -> InlineKeyboardMarkup:
    """Collect a straightforward one-to-five post-resolution rating."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=str(rating),
                    callback_data=f"ticket_rating:{ticket_id}:{rating}",
                )
                for rating in range(1, 6)
            ]
        ]
    )
