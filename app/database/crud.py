from typing import Any

import aiosqlite

from app.config import settings


async def add_user(
    user_id: int,
    username: str | None,
    first_name: str,
    last_name: str | None,
) -> None:
    await get_or_create_user(user_id, username, first_name, last_name)


async def get_or_create_user(
    user_id: int,
    username: str | None,
    first_name: str,
    last_name: str | None,
) -> None:
    """Insert a user once and keep their latest Telegram profile fields."""
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, username, first_name, last_name)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name
            """,
            (user_id, username, first_name, last_name),
        )
        await db.commit()


async def create_ticket(user_id: int) -> int:
    async with aiosqlite.connect(settings.db_path) as db:
        cursor = await db.execute(
            "INSERT INTO tickets (user_id, status) VALUES (?, ?)",
            (user_id, "open"),
        )
        await db.commit()
        return int(cursor.lastrowid or 0)


async def get_user_open_ticket_id(user_id: int) -> int | None:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            """
            SELECT id FROM tickets
            WHERE user_id = ? AND status = 'open'
            ORDER BY id DESC
            LIMIT 1
            """,
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else None


async def get_or_create_open_ticket(user_id: int) -> tuple[int, bool]:
    """Atomically reuse the active ticket or create exactly one for this user."""
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            """
            SELECT id FROM tickets
            WHERE user_id = ? AND status = 'open'
            ORDER BY id DESC
            LIMIT 1
            """,
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
        if row:
            await db.commit()
            return int(row[0]), False

        cursor = await db.execute(
            "INSERT INTO tickets (user_id, status) VALUES (?, 'open')",
            (user_id,),
        )
        await db.commit()
        return int(cursor.lastrowid or 0), True


async def get_ticket_author(ticket_id: int) -> int | None:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            "SELECT user_id FROM tickets WHERE id = ?",
            (ticket_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else None


async def get_user_ticket(ticket_id: int, user_id: int) -> dict[str, Any] | None:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            """
            SELECT id, status, created_at
            FROM tickets
            WHERE id = ? AND user_id = ?
            """,
            (ticket_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            return {"id": int(row[0]), "status": row[1], "created_at": row[2]}


async def get_user_tickets(user_id: int, limit: int = 10) -> list[dict[str, Any]]:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            """
            SELECT id, status, created_at
            FROM tickets
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, max(1, min(limit, 50))),
        ) as cursor:
            rows = await cursor.fetchall()
            return [
                {"id": int(row[0]), "status": row[1], "created_at": row[2]}
                for row in rows
            ]


async def save_ticket_rating(ticket_id: int, user_id: int, rating: int) -> bool:
    """Save or update a 1–5 rating for the owner's closed ticket only."""
    if not 1 <= rating <= 5:
        return False

    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            "SELECT status FROM tickets WHERE id = ? AND user_id = ?",
            (ticket_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
        if row is None or row[0] != "closed":
            return False

        await db.execute(
            """
            INSERT INTO ticket_ratings (ticket_id, user_id, rating)
            VALUES (?, ?, ?)
            ON CONFLICT(ticket_id) DO UPDATE SET
                user_id = excluded.user_id,
                rating = excluded.rating,
                created_at = CURRENT_TIMESTAMP
            """,
            (ticket_id, user_id, rating),
        )
        await db.commit()
        return True


async def get_ticket_rating_summary() -> tuple[float | None, int]:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            "SELECT AVG(rating), COUNT(*) FROM ticket_ratings"
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None, 0
            return (float(row[0]) if row[0] is not None else None, int(row[1]))


async def close_ticket(ticket_id: int) -> bool:
    async with aiosqlite.connect(settings.db_path) as db:
        cursor = await db.execute(
            "UPDATE tickets SET status = 'closed' WHERE id = ? AND status != 'closed'",
            (ticket_id,),
        )
        await db.commit()
        return cursor.rowcount > 0


async def close_all_tickets() -> int:
    """Close all active tickets and return the number changed."""
    async with aiosqlite.connect(settings.db_path) as db:
        cursor = await db.execute(
            "UPDATE tickets SET status = 'closed' WHERE status = 'open'"
        )
        await db.commit()
        return max(0, cursor.rowcount)


async def link_ticket_message(ticket_id: int, chat_id: int, message_id: int) -> None:
    """Persist message-to-ticket routing independently of forward metadata."""
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """
            INSERT OR IGNORE INTO ticket_message_links (ticket_id, chat_id, message_id)
            VALUES (?, ?, ?)
            """,
            (ticket_id, chat_id, message_id),
        )
        await db.commit()


async def link_ticket_message_copy(
    ticket_id: int,
    source_chat_id: int,
    source_message_id: int,
    copy_chat_id: int,
    copy_message_id: int,
    *,
    source_has_caption: bool = False,
) -> None:
    """Store a source-to-copy relationship for later edit synchronization."""
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """
            INSERT INTO ticket_message_copies (
                ticket_id,
                source_chat_id,
                source_message_id,
                copy_chat_id,
                copy_message_id,
                source_has_caption
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_chat_id, source_message_id, copy_chat_id) DO UPDATE SET
                ticket_id = excluded.ticket_id,
                copy_message_id = excluded.copy_message_id,
                source_has_caption = excluded.source_has_caption
            """,
            (
                ticket_id,
                source_chat_id,
                source_message_id,
                copy_chat_id,
                copy_message_id,
                int(source_has_caption),
            ),
        )
        await db.commit()


async def get_ticket_message_copies(
    source_chat_id: int,
    source_message_id: int,
) -> list[dict[str, Any]]:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            """
            SELECT ticket_id, copy_chat_id, copy_message_id, source_has_caption
            FROM ticket_message_copies
            WHERE source_chat_id = ? AND source_message_id = ?
            ORDER BY id
            """,
            (source_chat_id, source_message_id),
        ) as cursor:
            rows = await cursor.fetchall()
            return [
                {
                    "ticket_id": int(row[0]),
                    "copy_chat_id": int(row[1]),
                    "copy_message_id": int(row[2]),
                    "source_has_caption": bool(row[3]),
                }
                for row in rows
            ]


async def update_ticket_message_copy_caption_state(
    copy_chat_id: int,
    copy_message_id: int,
    source_has_caption: bool,
) -> None:
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """
            UPDATE ticket_message_copies
            SET source_has_caption = ?
            WHERE copy_chat_id = ? AND copy_message_id = ?
            """,
            (int(source_has_caption), copy_chat_id, copy_message_id),
        )
        await db.commit()


async def get_ticket_id_by_message(chat_id: int, message_id: int) -> int | None:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            """
            SELECT ticket_id FROM ticket_message_links
            WHERE chat_id = ? AND message_id = ?
            """,
            (chat_id, message_id),
        ) as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else None


async def get_users_count() -> int:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else 0


async def get_active_tickets_count() -> int:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM tickets WHERE status = 'open'"
        ) as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else 0


async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            rows = await cursor.fetchall()
            return [int(row[0]) for row in rows]
