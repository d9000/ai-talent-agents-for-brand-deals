from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, sql_in
from app.entities.enums import ConversationStatus, MessageAuthor, ModelProvider, values_of


class Brand(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "brands"

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    domain: Mapped[str | None] = mapped_column(Text, nullable=True)


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(sql_in("status", values_of(ConversationStatus)), name="status"),
        CheckConstraint("priority_score >= 0 AND priority_score <= 100", name="priority"),
        CheckConstraint(
            "(first_offer_total IS NULL OR first_offer_total >= 0) "
            "AND (current_offer_total IS NULL OR current_offer_total >= 0)",
            name="money_nonnegative",
        ),
        Index("ix_conversations_creator_status_priority", "creator_id", "status", "priority_score"),
        Index("ix_conversations_creator_last_message", "creator_id", "last_message_at"),
    )

    creator_id: Mapped[UUID] = mapped_column(
        ForeignKey("creators.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    brand_id: Mapped[UUID] = mapped_column(
        ForeignKey("brands.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        Text,
        default=ConversationStatus.NEW.value,
        server_default=ConversationStatus.NEW.value,
        nullable=False,
    )
    priority_score: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0"), server_default="0", nullable=False
    )
    first_offer_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    current_offer_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(3), default="USD", server_default="USD", nullable=False
    )
    needs_attention: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    filtered_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    seed_key: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(sql_in("author", values_of(MessageAuthor)), name="author"),
        CheckConstraint(
            "provider IS NULL OR " + sql_in("provider", values_of(ModelProvider)),
            name="provider",
        ),
        CheckConstraint("char_length(body) > 0", name="body_not_empty"),
        Index(
            "uq_messages_conversation_client",
            "conversation_id",
            "client_message_id",
            unique=True,
            postgresql_where=text("client_message_id IS NOT NULL"),
        ),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    client_message_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str | None] = mapped_column(Text, nullable=True)
    fallback_used: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
