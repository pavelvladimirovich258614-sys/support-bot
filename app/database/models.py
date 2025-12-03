import sqlalchemy
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    MetaData,
    Index,
)
from sqlalchemy.ext.asyncio import create_async_engine
from datetime import datetime

metadata = MetaData()

users = sqlalchemy.Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, unique=True, nullable=False, index=True),
    Column("username", String),
    Column("first_name", String),
    Column("last_name", String),
    Column("created_at", DateTime, default=datetime.utcnow),
)

tickets = sqlalchemy.Table(
    "tickets",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.user_id"), nullable=False, index=True),
    Column("status", String, default="open", index=True),  # open, closed
    Column("created_at", DateTime, default=datetime.utcnow),
    # Составной индекс для частого запроса: WHERE user_id = ? AND status = 'open'
    Index("idx_user_status", "user_id", "status"),
)

async def create_tables(db_path: str):
    """Асинхронное создание таблиц БД"""
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
    await engine.dispose()

if __name__ == "__main__":
    import asyncio
    from app.config import settings
    asyncio.run(create_tables(settings.db_path))
