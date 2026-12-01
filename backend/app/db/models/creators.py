from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, sql_in
from app.entities.enums import DeliverableKind, RateUnit, values_of


class Creator(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "creators"

    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    vertical: Mapped[str] = mapped_column(Text, nullable=False)
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), default="USD", server_default="USD", nullable=False
    )
    timezone: Mapped[str] = mapped_column(Text, nullable=False)


class RateCard(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "rate_cards"
    __table_args__ = (
        UniqueConstraint("creator_id", "version", name="uq_rate_cards_creator_version"),
        Index(
            "uq_rate_cards_current_creator",
            "creator_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        CheckConstraint("version > 0", name="version_positive"),
    )

    creator_id: Mapped[UUID] = mapped_column(
        ForeignKey("creators.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    is_current: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )


class RateCardItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "rate_card_items"
    __table_args__ = (
        UniqueConstraint("rate_card_id", "kind", name="uq_rate_card_items_rate_card_kind"),
        CheckConstraint(sql_in("kind", values_of(DeliverableKind)), name="kind"),
        CheckConstraint(sql_in("unit", values_of(RateUnit)), name="unit"),
        CheckConstraint("list_price >= 0 AND floor_price >= 0", name="money_nonnegative"),
        CheckConstraint("floor_price <= list_price", name="floor_not_above_list"),
    )

    rate_card_id: Mapped[UUID] = mapped_column(
        ForeignKey("rate_cards.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    list_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    floor_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit: Mapped[str] = mapped_column(Text, nullable=False)


class CreatorRule(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "creator_rules"
    __table_args__ = (
        CheckConstraint("usage_rate_pct >= 0 AND usage_rate_pct <= 100", name="usage_rate"),
        CheckConstraint(
            "exclusivity_rate_pct >= 0 AND exclusivity_rate_pct <= 100",
            name="exclusivity_rate",
        ),
        CheckConstraint(
            "bundle_discount_pct >= 0 AND bundle_discount_pct <= 100",
            name="bundle_discount",
        ),
        CheckConstraint(
            "usage_max_days >= 0 AND exclusivity_max_days >= 0 "
            "AND bundle_min_items >= 0 AND payment_terms_max_days >= 0",
            name="days_nonnegative",
        ),
    )

    rate_card_id: Mapped[UUID] = mapped_column(
        ForeignKey("rate_cards.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    usage_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    usage_max_days: Mapped[int] = mapped_column(Integer, nullable=False)
    exclusivity_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    exclusivity_max_days: Mapped[int] = mapped_column(Integer, nullable=False)
    bundle_min_items: Mapped[int] = mapped_column(Integer, nullable=False)
    bundle_discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    payment_terms_max_days: Mapped[int] = mapped_column(Integer, nullable=False)
    blocked_categories: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    approval_categories: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, nullable=False
    )
    approval_formats: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CreatorVoice(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "creator_voices"

    creator_id: Mapped[UUID] = mapped_column(
        ForeignKey("creators.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    tone: Mapped[str] = mapped_column(Text, nullable=False)
    style: Mapped[str] = mapped_column(Text, nullable=False)
    emoji_policy: Mapped[str] = mapped_column(Text, nullable=False)
    examples: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ActiveDeal(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "active_deals"
    __table_args__ = (CheckConstraint("ends_at >= starts_at", name="date_order"),)

    creator_id: Mapped[UUID] = mapped_column(
        ForeignKey("creators.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    brand_name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    exclusivity_scope: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[date] = mapped_column(Date, nullable=False)
    ends_at: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
