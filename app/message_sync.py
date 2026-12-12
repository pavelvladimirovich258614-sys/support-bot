"""Synchronize edits to ticket messages copied by the bot."""

import logging

from aiogram import Bot, types
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import (
    InputMediaAnimation,
    InputMediaAudio,
    InputMediaDocument,
    InputMediaPhoto,
    InputMediaVideo,
)

from app.database.crud import (
    get_ticket_message_copies,
    update_ticket_message_copy_caption_state,
)

logger = logging.getLogger(__name__)


def _input_media_from_message(message: types.Message):
    """Build an edit-media payload for supported Telegram message media."""
    caption_fields = {
        "caption": message.caption,
        "caption_entities": message.caption_entities,
        "parse_mode": None,
    }
    if message.photo:
        return InputMediaPhoto(
            media=message.photo[-1].file_id,
            **caption_fields,
            show_caption_above_media=message.show_caption_above_media,
            has_spoiler=message.has_media_spoiler,
        )
    if message.video:
        return InputMediaVideo(
            media=message.video.file_id,
            **caption_fields,
            show_caption_above_media=message.show_caption_above_media,
            width=message.video.width,
            height=message.video.height,
            duration=message.video.duration,
            supports_streaming=message.video.supports_streaming,
            has_spoiler=message.has_media_spoiler,
        )
    if message.animation:
        return InputMediaAnimation(
            media=message.animation.file_id,
            **caption_fields,
            show_caption_above_media=message.show_caption_above_media,
            width=message.animation.width,
            height=message.animation.height,
            duration=message.animation.duration,
            has_spoiler=message.has_media_spoiler,
        )
    if message.audio:
        return InputMediaAudio(
            media=message.audio.file_id,
            **caption_fields,
            duration=message.audio.duration,
            performer=message.audio.performer,
            title=message.audio.title,
        )
    if message.document:
        return InputMediaDocument(
            media=message.document.file_id,
            **caption_fields,
        )
    return None


async def sync_ticket_message_edit(bot: Bot, message: types.Message) -> int:
    """Apply text, caption, or supported media edits to bot-created copies.

    Telegram does not allow bots to edit a message authored by a human. This
    function updates only copies sent by this bot. Unsupported media-only edits
    (for example stickers and video notes) are ignored without touching the
    original user/admin message.
    """
    copies = await get_ticket_message_copies(message.chat.id, message.message_id)
    if not copies:
        return 0

    is_text_edit = message.text is not None
    media = None if is_text_edit else _input_media_from_message(message)
    has_caption_edit = message.caption is not None or any(
        copy["source_has_caption"] for copy in copies
    )
    if not is_text_edit and media is None and not has_caption_edit:
        return 0

    synchronized = 0
    for copy in copies:
        try:
            if is_text_edit:
                await bot.edit_message_text(
                    chat_id=copy["copy_chat_id"],
                    message_id=copy["copy_message_id"],
                    text=message.text,
                    entities=message.entities,
                    parse_mode=None,
                )
            elif media is not None:
                try:
                    await bot.edit_message_media(
                        chat_id=copy["copy_chat_id"],
                        message_id=copy["copy_message_id"],
                        media=media,
                    )
                except TelegramBadRequest:
                    if message.caption is None and not copy["source_has_caption"]:
                        raise
                    await bot.edit_message_caption(
                        chat_id=copy["copy_chat_id"],
                        message_id=copy["copy_message_id"],
                        caption=message.caption,
                        caption_entities=message.caption_entities,
                        parse_mode=None,
                    )
                await update_ticket_message_copy_caption_state(
                    copy["copy_chat_id"],
                    copy["copy_message_id"],
                    message.caption is not None,
                )
            elif message.caption is not None or copy["source_has_caption"]:
                await bot.edit_message_caption(
                    chat_id=copy["copy_chat_id"],
                    message_id=copy["copy_message_id"],
                    caption=message.caption,
                    caption_entities=message.caption_entities,
                    parse_mode=None,
                )
                await update_ticket_message_copy_caption_state(
                    copy["copy_chat_id"],
                    copy["copy_message_id"],
                    message.caption is not None,
                )
            else:
                continue
            synchronized += 1
        except TelegramAPIError as error:
            logger.warning(
                "Не удалось применить правку обращения #%s к копии (%s)",
                copy["ticket_id"],
                type(error).__name__,
            )

    return synchronized
