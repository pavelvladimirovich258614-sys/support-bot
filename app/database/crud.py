import aiosqlite
from typing import Optional

from app.config import settings


async def add_user(user_id: int, username: str, first_name: str, last_name: Optional[str]):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, last_name) VALUES (?, ?, ?, ?)",
            (user_id, username, first_name, last_name),
        )
        await db.commit()


async def create_ticket(user_id: int) -> int:
    async with aiosqlite.connect(settings.db_path) as db:
        cursor = await db.execute(
            "INSERT INTO tickets (user_id, status) VALUES (?, ?)", (user_id, "open")
        )
        await db.commit()
        return cursor.lastrowid


async def get_user_open_ticket_id(user_id: int) -> Optional[int]:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            "SELECT id FROM tickets WHERE user_id = ? AND status = 'open'", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None
            
async def get_ticket_author(ticket_id: int) -> Optional[int]:
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute(
            "SELECT user_id FROM tickets WHERE id = ?", (ticket_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None


async def close_ticket(ticket_id: int):
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "UPDATE tickets SET status = 'closed' WHERE id = ?", (ticket_id,)
        )
        await db.commit()


async def close_all_tickets() -> int:
    """Закрыть ВСЕ открытые тикеты (массовое закрытие за один SQL-запрос)

    Returns:
        int: Количество закрытых тикетов
    """
    async with aiosqlite.connect(settings.db_path) as db:
        cursor = await db.execute(
            "UPDATE tickets SET status = 'closed' WHERE status = 'open'"
        )
        await db.commit()
        return cursor.rowcount


async def get_or_create_user(user_id: int, username: str, first_name: str, last_name: Optional[str]):
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            user = await cursor.fetchone()
        if user is None:
            await db.execute(
                "INSERT INTO users (user_id, username, first_name, last_name) VALUES (?, ?, ?, ?)",
                (user_id, username, first_name, last_name),
            )
            await db.commit()


# ==================== CRUD для статистики ====================

async def get_users_count() -> int:
    """Получить общее количество пользователей"""
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_active_tickets_count() -> int:
    """Получить количество активных (открытых) тикетов"""
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT COUNT(*) FROM tickets WHERE status = 'open'") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_all_user_ids() -> list[int]:
    """Получить список всех user_id для рассылки"""
    async with aiosqlite.connect(settings.db_path) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]
