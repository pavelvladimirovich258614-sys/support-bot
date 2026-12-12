"""Telegram message helpers: Rich Messages and safe button fallbacks."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, InputRichMessage, Message

logger = logging.getLogger(__name__)
T = TypeVar("T")


def without_advanced_button_features(
    markup: InlineKeyboardMarkup | None,
) -> InlineKeyboardMarkup | None:
    """Remove optional Bot API fields for older servers or ineligible IDs."""
    if markup is None:
        return None

    changed = False
    rows = []
    for row in markup.inline_keyboard:
        new_row = []
        for button in row:
            if button.icon_custom_emoji_id is not None or button.style is not None:
                button = button.model_copy(
                    update={"icon_custom_emoji_id": None, "style": None}
                )
                changed = True
            new_row.append(button)
        rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=rows) if changed else markup


async def send_with_button_fallback(
    method: Callable[..., Awaitable[T]],
    *,
    reply_markup: InlineKeyboardMarkup,
    **kwargs: Any,
) -> T:
    """Retry a send/copy request without custom icons and styles if rejected."""
    try:
        return await method(reply_markup=reply_markup, **kwargs)
    except TelegramBadRequest:
        safe_markup = without_advanced_button_features(reply_markup)
        if safe_markup is reply_markup:
            raise
        logger.info("Telegram rejected custom button fields; retrying without them")
        return await method(reply_markup=safe_markup, **kwargs)


def _is_not_modified(error: TelegramBadRequest) -> bool:
    return "message is not modified" in str(error).lower()


async def answer_ui(
    message: Message,
    *,
    rich_html: str,
    fallback_html: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    """Send a Rich Message, retrying without new button fields, then HTML.

    Only definite Bot API rejections trigger a fallback. Network errors are
    allowed to propagate, avoiding duplicate sends after an uncertain timeout.
    """
    try:
        return await message.answer_rich(
            InputRichMessage(html=rich_html),
            reply_markup=reply_markup,
        )
    except TelegramBadRequest:
        safe_markup = without_advanced_button_features(reply_markup)
        if safe_markup is not reply_markup:
            logger.info("Rich message/button features rejected; retrying without them")
            try:
                return await message.answer_rich(
                    InputRichMessage(html=rich_html),
                    reply_markup=safe_markup,
                )
            except TelegramBadRequest:
                pass
        logger.info("Rich message rejected by Telegram; falling back to standard HTML")
        return await message.answer(fallback_html, reply_markup=safe_markup)


async def edit_ui(
    message: Message,
    *,
    rich_html: str,
    fallback_html: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message | bool | None:
    """Edit the current screen in place using the same compatibility path."""
    try:
        return await message.edit_text(
            rich_message=InputRichMessage(html=rich_html),
            parse_mode=None,
            reply_markup=reply_markup,
        )
    except TelegramBadRequest as error:
        if _is_not_modified(error):
            return None

        safe_markup = without_advanced_button_features(reply_markup)
        if safe_markup is not reply_markup:
            logger.info("Rich edit/button features rejected; retrying without them")
            try:
                return await message.edit_text(
                    rich_message=InputRichMessage(html=rich_html),
                    parse_mode=None,
                    reply_markup=safe_markup,
                )
            except TelegramBadRequest as retry_error:
                if _is_not_modified(retry_error):
                    return None

        logger.info("Rich edit rejected by Telegram; falling back to standard HTML")
        try:
            return await message.edit_text(fallback_html, reply_markup=safe_markup)
        except TelegramBadRequest as fallback_error:
            if _is_not_modified(fallback_error):
                return None
            raise
