"""AI Advisor ORM models: conversations, messages, ai_tool_calls, conversation_embeddings."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

try:
    from pgvector.sqlalchemy import Vector
    PGVECTOR_AVAILABLE = True
except ImportError:
    PGVECTOR_AVAILABLE = False

from app.infrastructure.database.models.base import Base, TimestampMixin
from app.infrastructure.database.models.identity import UserORM
from app.infrastructure.database.models.portfolio import PortfolioORM


class ConversationORM(Base, TimestampMixin):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    llm_provider: Mapped[str] = mapped_column(String(20), nullable=False, server_default="ollama")
    llm_model: Mapped[str] = mapped_column(String(100), nullable=False, server_default="llama3.2")
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    total_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    user: Mapped[UserORM] = relationship("UserORM", back_populates="conversations", lazy="raise")
    portfolio: Mapped[PortfolioORM | None] = relationship(
        "PortfolioORM", back_populates="conversations", lazy="raise"
    )
    messages: Mapped[list["MessageORM"]] = relationship(
        "MessageORM", back_populates="conversation", cascade="all, delete-orphan",
        order_by="MessageORM.created_at", lazy="raise"
    )


class MessageORM(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_fabrication_flagged: Mapped[bool] = mapped_column(nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    conversation: Mapped[ConversationORM] = relationship(
        "ConversationORM", back_populates="messages", lazy="raise"
    )
    tool_calls: Mapped[list["AIToolCallORM"]] = relationship(
        "AIToolCallORM", back_populates="message", cascade="all, delete-orphan", lazy="raise"
    )


class AIToolCallORM(Base):
    __tablename__ = "ai_tool_calls"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(60), nullable=False)
    input_args: Mapped[dict] = mapped_column(JSONB, nullable=False)
    output_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    message: Mapped[MessageORM] = relationship("MessageORM", back_populates="tool_calls", lazy="raise")
