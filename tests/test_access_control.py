"""Access control checks: numeric admin IDs, admin-only actions, user delivery.

Synthetic Telegram IDs are used on purpose: real administrator IDs stay in the
server configuration and never reach the repository.
"""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

os.environ.setdefault("BOT_TOKEN", "123456:abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMN")
os.environ.setdefault("ADMIN_IDS", "1")
os.environ.setdefault("DB_PATH", "/tmp/support-bot-tests.db")

from app.config import settings
from app.database import crud
from app.database.models import create_tables
from app.handlers.admin import _authorized_callback, cmd_admin, cmd_close, is_admin
from app.handlers.user import user_message

ADMIN_IDS = "200001, 200002"
OUTSIDER_ID = 300001
REFUSAL = "Эта команда доступна только администраторам."


class AdminAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    """Administrative actions must be granted by numeric Telegram ID only."""

    def setUp(self) -> None:
        self.original_admin_ids = settings.admin_ids
        settings.admin_ids = ADMIN_IDS
        settings._cached_admin_ids = None

    def tearDown(self) -> None:
        settings.admin_ids = self.original_admin_ids
        settings._cached_admin_ids = None

    @staticmethod
    def _message(user_id: int) -> SimpleNamespace:
        return SimpleNamespace(
            from_user=SimpleNamespace(id=user_id, is_bot=False),
            answer=AsyncMock(),
            answer_rich=AsyncMock(),
            reply=AsyncMock(),
        )

    def test_admin_ids_are_parsed_as_numeric_telegram_ids(self) -> None:
        self.assertEqual([200001, 200002], settings.get_admin_ids())
        self.assertTrue(is_admin(200001))
        self.assertTrue(is_admin(200002))
        self.assertFalse(is_admin(OUTSIDER_ID))
        self.assertFalse(is_admin(0))
        self.assertFalse(is_admin(-200001))

    def test_username_in_admin_ids_fails_fast_instead_of_granting_access(self) -> None:
        settings.admin_ids = "@support_manager"
        settings._cached_admin_ids = None
        with self.assertRaises(ValueError):
            settings.get_admin_ids()

    async def test_admin_panel_is_refused_for_outsider(self) -> None:
        message = self._message(OUTSIDER_ID)
        await cmd_admin(message)
        message.answer.assert_awaited_once_with(REFUSAL)
        message.answer_rich.assert_not_awaited()

    async def test_admin_panel_is_sent_to_admin(self) -> None:
        message = self._message(200002)
        await cmd_admin(message)
        message.answer_rich.assert_awaited_once()
        message.answer.assert_not_awaited()

    async def test_close_command_is_refused_for_outsider(self) -> None:
        message = self._message(OUTSIDER_ID)
        await cmd_close(message, SimpleNamespace(args="1"))
        message.reply.assert_awaited_once_with(REFUSAL)
        message.answer.assert_not_awaited()

    async def test_admin_callback_is_refused_for_outsider(self) -> None:
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=OUTSIDER_ID),
            answer=AsyncMock(),
        )
        self.assertFalse(await _authorized_callback(callback))
        callback.answer.assert_awaited_once_with("Доступ запрещён", show_alert=True)

    async def test_admin_callback_is_allowed_for_admin(self) -> None:
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=200001),
            answer=AsyncMock(),
        )
        self.assertTrue(await _authorized_callback(callback))
        callback.answer.assert_awaited_once_with()


class UserTicketDeliveryTests(unittest.IsolatedAsyncioTestCase):
    """A regular user message must reach every configured admin and nobody else."""

    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "support.db")
        self.original_db_path = crud.settings.db_path
        self.original_admin_ids = settings.admin_ids
        crud.settings.db_path = self.db_path
        settings.admin_ids = ADMIN_IDS
        settings._cached_admin_ids = None
        await create_tables(self.db_path)

    async def asyncTearDown(self) -> None:
        crud.settings.db_path = self.original_db_path
        settings.admin_ids = self.original_admin_ids
        settings._cached_admin_ids = None
        self.temp_dir.cleanup()

    @staticmethod
    def _message(user_id: int, text: str = "Здравствуйте, нужна помощь") -> SimpleNamespace:
        return SimpleNamespace(
            bot=SimpleNamespace(
                send_message=AsyncMock(return_value=SimpleNamespace(message_id=101)),
                forward_message=AsyncMock(return_value=SimpleNamespace(message_id=102)),
            ),
            from_user=SimpleNamespace(
                id=user_id,
                is_bot=False,
                username="alice",
                first_name="Alice",
                last_name=None,
                mention_html=lambda: f'<a href="tg://user?id={user_id}">Alice</a>',
            ),
            chat=SimpleNamespace(id=user_id),
            message_id=50,
            text=text,
            caption=None,
            answer=AsyncMock(),
            answer_rich=AsyncMock(),
        )

    async def test_user_message_reaches_every_admin_and_no_outsider(self) -> None:
        message = self._message(OUTSIDER_ID)
        state = SimpleNamespace(clear=AsyncMock())

        await user_message(message, state)

        ticket_id = await crud.get_user_open_ticket_id(OUTSIDER_ID)
        self.assertIsNotNone(ticket_id)

        headers = [call.kwargs["chat_id"] for call in message.bot.send_message.await_args_list]
        forwards = [call.kwargs["chat_id"] for call in message.bot.forward_message.await_args_list]
        self.assertEqual(2, len(headers))
        self.assertEqual({200001, 200002}, set(headers))
        self.assertEqual(2, len(forwards))
        self.assertEqual({200001, 200002}, set(forwards))
        self.assertNotIn(OUTSIDER_ID, headers)

        self.assertGreater(message.answer_rich.await_count + message.answer.await_count, 0)
        state.clear.assert_awaited_once()

        # Reply routing: the admin notification and the forwarded copy are linked.
        self.assertEqual(ticket_id, await crud.get_ticket_id_by_message(200001, 101))
        self.assertEqual(ticket_id, await crud.get_ticket_id_by_message(200002, 102))

    async def test_admin_message_does_not_open_a_ticket(self) -> None:
        message = self._message(200001, text="ответ пользователю")
        state = SimpleNamespace(clear=AsyncMock())

        await user_message(message, state)

        self.assertIsNone(await crud.get_user_open_ticket_id(200001))
        message.bot.send_message.assert_not_awaited()
        state.clear.assert_not_awaited()
