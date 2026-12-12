from datetime import datetime

import sqlalchemy
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    UniqueConstraint,
)
from sqlalchemy.ext.asyncio import create_async_engine

metadata = MetaData()

users = sqlalchemy.Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", BigInteger, unique=True, nullable=False, index=True),
    Column("username", String),
    Column("first_name", String),
    Column("last_name", String),
    Column("created_at", DateTime, default=datetime.utcnow),
)

tickets = sqlalchemy.Table(
    "tickets",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.user_id"), nullable=False, index=True),
    Column("status", String, default="open", index=True),  # open, closed
    Column("created_at", DateTime, default=datetime.utcnow),
    Index("idx_user_status", "user_id", "status"),
)

ticket_message_links = sqlalchemy.Table(
    "ticket_message_links",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "ticket_id",
        Integer,
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("chat_id", BigInteger, nullable=False),
    Column("message_id", Integer, nullable=False),
    Column("created_at", DateTime, default=datetime.utcnow),
    UniqueConstraint("chat_id", "message_id", name="uq_ticket_message_chat_message"),
)

ticket_message_copies = sqlalchemy.Table(
    "ticket_message_copies",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "ticket_id",
        Integer,
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("source_chat_id", BigInteger, nullable=False),
    Column("source_message_id", Integer, nullable=False),
    Column("copy_chat_id", BigInteger, nullable=False),
    Column("copy_message_id", Integer, nullable=False),
    Column("source_has_caption", Boolean, nullable=False, default=False),
    Column("created_at", DateTime, default=datetime.utcnow),
    UniqueConstraint(
        "source_chat_id",
        "source_message_id",
        "copy_chat_id",
        name="uq_ticket_copy_source_destination",
    ),
    UniqueConstraint(
        "copy_chat_id",
        "copy_message_id",
        name="uq_ticket_copy_message",
    ),
)

ticket_ratings = sqlalchemy.Table(
    "ticket_ratings",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "ticket_id",
        Integer,
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    ),
    Column(
        "user_id",
        BigInteger,
        ForeignKey("users.user_id"),
        nullable=False,
    ),
    Column("rating", Integer, nullable=False),
    Column("created_at", DateTime, default=datetime.utcnow),
    CheckConstraint("rating BETWEEN 1 AND 5", name="ck_ticket_rating_range"),
)


async def create_tables(db_path: str) -> None:
    """Create any missing SQLite tables without altering existing ticket data."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    from app.config import settings

    asyncio.run(create_tables(settings.db_path))
