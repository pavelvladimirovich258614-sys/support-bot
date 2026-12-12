import asyncio
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

os.environ.setdefault("BOT_TOKEN", "123456:abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMN")
os.environ.setdefault("ADMIN_IDS", "1")
os.environ.setdefault("DB_PATH", "/tmp/support-bot-tests.db")

from aiogram.enums import ButtonStyle
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendRichMessage
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, InputRichMessage

from app.database import crud
from app.database.models import create_tables
from app.message_sync import sync_ticket_message_edit
from app.keyboards.emojis import (
    CUSTOM_EMOJI_BY_ACTION,
    CUSTOM_EMOJI_IDS,
    get_emoji_preview_markup,
)
from app.keyboards.admin_kb import get_admin_menu, get_broadcast_confirm_menu
from app.keyboards.user_kb import get_ticket_rating_keyboard, get_user_menu
from app.ui import (
    answer_ui,
    send_with_button_fallback,
    without_advanced_button_features,
)


class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "support.db")
        self.original_db_path = crud.settings.db_path
        crud.settings.db_path = self.db_path
        await create_tables(self.db_path)

    async def asyncTearDown(self) -> None:
        crud.settings.db_path = self.original_db_path
        self.temp_dir.cleanup()

    async def test_ticket_creation_routing_and_closing(self) -> None:
        await crud.get_or_create_user(1001, "alice", "Alice", "Example")

        first_ticket, created = await crud.get_or_create_open_ticket(1001)
        self.assertTrue(created)
        reused_ticket, created_again = await crud.get_or_create_open_ticket(1001)
        self.assertFalse(created_again)
        self.assertEqual(first_ticket, reused_ticket)
        self.assertEqual(first_ticket, await crud.get_user_open_ticket_id(1001))

        await crud.link_ticket_message(first_ticket, 1001, 50)
        await crud.link_ticket_message(first_ticket, 1001, 50)  # duplicate is ignored
        self.assertEqual(first_ticket, await crud.get_ticket_id_by_message(1001, 50))
        self.assertIsNone(await crud.get_ticket_id_by_message(1001, 51))

        await crud.link_ticket_message_copy(
            first_ticket,
            1001,
            50,
            9001,
            75,
            source_has_caption=True,
        )
        copies = await crud.get_ticket_message_copies(1001, 50)
        self.assertEqual(1, len(copies))
        self.assertEqual(9001, copies[0]["copy_chat_id"])
        self.assertTrue(copies[0]["source_has_caption"])

        self.assertTrue(await crud.close_ticket(first_ticket))
        self.assertFalse(await crud.close_ticket(first_ticket))
        self.assertIsNone(await crud.get_user_open_ticket_id(1001))
        details = await crud.get_user_ticket(first_ticket, 1001)
        self.assertIsNotNone(details)
        self.assertEqual("closed", details["status"])

        second_ticket, second_created = await crud.get_or_create_open_ticket(1001)
        self.assertTrue(second_created)
        self.assertNotEqual(first_ticket, second_ticket)
        self.assertEqual(1, await crud.get_active_tickets_count())
        self.assertEqual(1, await crud.close_all_tickets())
        self.assertEqual(0, await crud.get_active_tickets_count())
        self.assertEqual(2, len(await crud.get_user_tickets(1001)))

    async def test_concurrent_messages_reuse_one_open_ticket(self) -> None:
        await crud.get_or_create_user(1002, None, "Bob", None)
        results = await asyncio.gather(
            *(crud.get_or_create_open_ticket(1002) for _ in range(6))
        )
        ticket_ids = {ticket_id for ticket_id, _ in results}
        created_count = sum(created for _, created in results)
        self.assertEqual(1, len(ticket_ids))
        self.assertEqual(1, created_count)

    async def test_ratings_require_closed_ticket_owner_and_stay_in_range(self) -> None:
        await crud.get_or_create_user(1006, None, "Finn", None)
        ticket_id, _ = await crud.get_or_create_open_ticket(1006)

        self.assertFalse(await crud.save_ticket_rating(ticket_id, 1006, 5))
        self.assertTrue(await crud.close_ticket(ticket_id))
        self.assertFalse(await crud.save_ticket_rating(ticket_id, 9999, 5))
        self.assertFalse(await crud.save_ticket_rating(ticket_id, 1006, 6))
        self.assertTrue(await crud.save_ticket_rating(ticket_id, 1006, 4))
        self.assertEqual((4.0, 1), await crud.get_ticket_rating_summary())
        self.assertTrue(await crud.save_ticket_rating(ticket_id, 1006, 2))
        self.assertEqual((2.0, 1), await crud.get_ticket_rating_summary())

    async def test_text_edit_synchronizes_to_every_linked_copy(self) -> None:
        await crud.get_or_create_user(1003, None, "Carol", None)
        ticket_id, _ = await crud.get_or_create_open_ticket(1003)
        await crud.link_ticket_message_copy(ticket_id, 1003, 60, 9002, 76)
        await crud.link_ticket_message_copy(ticket_id, 1003, 60, 9003, 77)
        bot = SimpleNamespace(edit_message_text=AsyncMock(return_value=True))
        edited_message = SimpleNamespace(
            chat=SimpleNamespace(id=1003),
            message_id=60,
            text="Updated issue",
            entities=None,
            caption=None,
            caption_entities=None,
        )

        count = await sync_ticket_message_edit(bot, edited_message)

        self.assertEqual(2, count)
        self.assertEqual(2, bot.edit_message_text.await_count)
        self.assertEqual("Updated issue", bot.edit_message_text.await_args.kwargs["text"])
        self.assertIsNone(bot.edit_message_text.await_args.kwargs["parse_mode"])

    async def test_removed_caption_is_synced_and_caption_state_is_updated(self) -> None:
        await crud.get_or_create_user(1004, None, "Dana", None)
        ticket_id, _ = await crud.get_or_create_open_ticket(1004)
        await crud.link_ticket_message_copy(
            ticket_id,
            1004,
            61,
            9004,
            78,
            source_has_caption=True,
        )
        bot = SimpleNamespace(edit_message_caption=AsyncMock(return_value=True))
        edited_message = SimpleNamespace(
            chat=SimpleNamespace(id=1004),
            message_id=61,
            text=None,
            caption=None,
            caption_entities=None,
            photo=None,
            video=None,
            animation=None,
            audio=None,
            document=None,
            show_caption_above_media=None,
            has_media_spoiler=None,
        )

        count = await sync_ticket_message_edit(bot, edited_message)

        self.assertEqual(1, count)
        self.assertIsNone(bot.edit_message_caption.await_args.kwargs["caption"])
        copies = await crud.get_ticket_message_copies(1004, 61)
        self.assertFalse(copies[0]["source_has_caption"])

    async def test_photo_edit_replaces_media_and_keeps_caption_entities(self) -> None:
        await crud.get_or_create_user(1005, None, "Evan", None)
        ticket_id, _ = await crud.get_or_create_open_ticket(1005)
        await crud.link_ticket_message_copy(ticket_id, 1005, 62, 9005, 79)
        photo = SimpleNamespace(file_id="new-photo-file")
        edited_message = SimpleNamespace(
            chat=SimpleNamespace(id=1005),
            message_id=62,
            text=None,
            caption="Updated screenshot",
            caption_entities=None,
            photo=[photo],
            video=None,
            animation=None,
            audio=None,
            document=None,
            show_caption_above_media=False,
            has_media_spoiler=False,
        )
        bot = SimpleNamespace(edit_message_media=AsyncMock(return_value=True))

        count = await sync_ticket_message_edit(bot, edited_message)

        self.assertEqual(1, count)
        media = bot.edit_message_media.await_args.kwargs["media"]
        self.assertEqual("new-photo-file", media.media)
        self.assertEqual("Updated screenshot", media.caption)
        self.assertIsNone(media.parse_mode)

    async def test_create_tables_upgrades_existing_database_without_losing_rows(self) -> None:
        legacy_path = str(Path(self.temp_dir.name) / "legacy.db")
        with sqlite3.connect(legacy_path) as db:
            db.executescript(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL UNIQUE,
                    username VARCHAR,
                    first_name VARCHAR,
                    last_name VARCHAR,
                    created_at DATETIME
                );
                CREATE TABLE tickets (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    status VARCHAR,
                    created_at DATETIME
                );
                INSERT INTO users (user_id, username, first_name, last_name)
                VALUES (2001, 'legacy', 'Legacy', 'User');
                INSERT INTO tickets (user_id, status) VALUES (2001, 'open');
                """
            )

        await create_tables(legacy_path)
        crud.settings.db_path = legacy_path
        self.assertEqual(1, await crud.get_users_count())
        self.assertEqual((None, 0), await crud.get_ticket_rating_summary())
        self.assertEqual(1, await crud.get_active_tickets_count())
        self.assertEqual(1, await crud.get_user_open_ticket_id(2001))
        await crud.link_ticket_message(1, 2001, 90)
        self.assertEqual(1, await crud.get_ticket_id_by_message(2001, 90))
        await crud.link_ticket_message_copy(1, 2001, 90, 3001, 91)
        copies = await crud.get_ticket_message_copies(2001, 90)
        self.assertEqual(1, len(copies))
        self.assertEqual(3001, copies[0]["copy_chat_id"])


class KeyboardAndUiTests(unittest.IsolatedAsyncioTestCase):
    def test_custom_emoji_preview_preserves_all_supplied_ids_in_order(self) -> None:
        expected = (
            "5372917041193828849",
            "5382026293166489702",
            "5289650686319929628",
            "5355051922862653659",
            "5206318837489743801",
            "5289722755871162900",
            "5337037846475720165",
            "5382224089295365367",
        )
        self.assertEqual(expected, CUSTOM_EMOJI_IDS)
        preview = get_emoji_preview_markup()
        actual = [button.icon_custom_emoji_id for row in preview.inline_keyboard for button in row]
        self.assertEqual(list(expected), actual)
        self.assertEqual([str(i) for i in range(1, 9)], [
            button.text for row in preview.inline_keyboard for button in row
        ])

    def test_approved_semantic_mapping_is_used_in_working_keyboards(self) -> None:
        self.assertEqual(
            {
                "new_ticket": CUSTOM_EMOJI_IDS[0],
                "faq": CUSTOM_EMOJI_IDS[1],
                "my_tickets": CUSTOM_EMOJI_IDS[2],
                "back": CUSTOM_EMOJI_IDS[3],
                "statistics": CUSTOM_EMOJI_IDS[4],
                "broadcast": CUSTOM_EMOJI_IDS[5],
                "danger": CUSTOM_EMOJI_IDS[6],
                "confirm": CUSTOM_EMOJI_IDS[7],
            },
            CUSTOM_EMOJI_BY_ACTION,
        )
        user_menu = get_user_menu()
        self.assertEqual(
            list(CUSTOM_EMOJI_IDS[:3]),
            [button.icon_custom_emoji_id for button in [row[0] for row in user_menu.inline_keyboard]],
        )

        admin_menu = get_admin_menu()
        self.assertEqual(CUSTOM_EMOJI_IDS[4], admin_menu.inline_keyboard[0][0].icon_custom_emoji_id)
        self.assertEqual(CUSTOM_EMOJI_IDS[5], admin_menu.inline_keyboard[1][0].icon_custom_emoji_id)
        self.assertEqual(ButtonStyle.DANGER, admin_menu.inline_keyboard[2][0].style)
        confirm, cancel = get_broadcast_confirm_menu().inline_keyboard[0]
        self.assertEqual(CUSTOM_EMOJI_IDS[7], confirm.icon_custom_emoji_id)
        self.assertEqual(CUSTOM_EMOJI_IDS[6], cancel.icon_custom_emoji_id)
        self.assertEqual(ButtonStyle.SUCCESS, confirm.style)
        self.assertEqual(ButtonStyle.DANGER, cancel.style)

    def test_ticket_rating_keyboard_has_five_callback_values(self) -> None:
        buttons = get_ticket_rating_keyboard(42).inline_keyboard[0]
        self.assertEqual(["1", "2", "3", "4", "5"], [button.text for button in buttons])
        self.assertEqual(
            [f"ticket_rating:42:{rating}" for rating in range(1, 6)],
            [button.callback_data for button in buttons],
        )

    def test_user_primary_action_uses_native_style(self) -> None:
        create_ticket = get_user_menu().inline_keyboard[0][0]
        self.assertEqual(ButtonStyle.PRIMARY, create_ticket.style)
        self.assertEqual("user:new_ticket", create_ticket.callback_data)
        self.assertEqual(CUSTOM_EMOJI_IDS[0], create_ticket.icon_custom_emoji_id)

    def test_old_server_fallback_removes_only_advanced_button_fields(self) -> None:
        original = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Open",
                        callback_data="open",
                        icon_custom_emoji_id=CUSTOM_EMOJI_IDS[0],
                        style=ButtonStyle.PRIMARY,
                    )
                ]
            ]
        )
        fallback = without_advanced_button_features(original)
        self.assertIsNot(fallback, original)
        button = fallback.inline_keyboard[0][0]
        self.assertIsNone(button.icon_custom_emoji_id)
        self.assertIsNone(button.style)
        self.assertEqual("open", button.callback_data)
        self.assertEqual(CUSTOM_EMOJI_IDS[0], original.inline_keyboard[0][0].icon_custom_emoji_id)

    async def test_raw_send_retries_without_optional_fields_after_rejection(self) -> None:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Open",
                        callback_data="open",
                        icon_custom_emoji_id=CUSTOM_EMOJI_IDS[0],
                        style=ButtonStyle.PRIMARY,
                    )
                ]
            ]
        )
        rejection = TelegramBadRequest(
            method=SendRichMessage(
                chat_id=1,
                rich_message=InputRichMessage(html="<p>copy</p>"),
            ),
            message="unsupported button fields",
        )
        sender = AsyncMock(side_effect=[rejection, SimpleNamespace(message_id=5)])

        response = await send_with_button_fallback(
            sender,
            chat_id=1,
            text="message",
            reply_markup=keyboard,
        )

        self.assertEqual(5, response.message_id)
        self.assertEqual(2, sender.await_count)
        safe_markup = sender.await_args_list[1].kwargs["reply_markup"]
        self.assertIsNone(safe_markup.inline_keyboard[0][0].icon_custom_emoji_id)
        self.assertIsNone(safe_markup.inline_keyboard[0][0].style)

    async def test_answer_ui_retries_with_safe_markup_after_bot_api_rejection(self) -> None:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Open",
                        callback_data="open",
                        icon_custom_emoji_id=CUSTOM_EMOJI_IDS[0],
                        style=ButtonStyle.PRIMARY,
                    )
                ]
            ]
        )
        rejection = TelegramBadRequest(
            method=SendRichMessage(
                chat_id=1,
                rich_message=InputRichMessage(html="<h2>Test</h2>"),
            ),
            message="unsupported optional fields",
        )
        rich_sender = AsyncMock(side_effect=[rejection, SimpleNamespace(message_id=1)])
        message = SimpleNamespace(
            answer_rich=rich_sender,
            answer=AsyncMock(),
        )

        result = await answer_ui(
            message,
            rich_html="<h2>Test</h2>",
            fallback_html="<b>Test</b>",
            reply_markup=keyboard,
        )

        self.assertEqual(1, result.message_id)
        self.assertEqual(2, rich_sender.await_count)
        safe_markup = rich_sender.await_args_list[1].kwargs["reply_markup"]
        self.assertIsNone(safe_markup.inline_keyboard[0][0].icon_custom_emoji_id)
        self.assertIsNone(safe_markup.inline_keyboard[0][0].style)
        message.answer.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
