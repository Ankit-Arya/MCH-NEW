"""Small security and operations tables; schema is installed by Alembic 0005."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class UserSecurityState(Base):
    __tablename__ = "user_security_states"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    password_changed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class UserPresence(Base):
    __tablename__ = "user_presence"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    route: Mapped[str] = mapped_column(String(200), nullable=False, default="/")
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class DbChangeEvent(Base):
    __tablename__ = "db_change_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    table_name: Mapped[str] = mapped_column(String(128), nullable=False)
    operation: Mapped[str] = mapped_column(String(12), nullable=False)
    record_key: Mapped[str | None] = mapped_column(Text)
    changed_fields: Mapped[list] = mapped_column(JSON, nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
