from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, sql_in
from app.entities.enums import (
    ActorType,
    AgreementStatus,
    ApprovalDecisionType,
    ApprovalReasonCode,
    ApprovalStatus,
    DealSheetStatus,
    DeliverableKind,
    values_of,
)


class DealSheet(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "deal_sheets"
    __table_args__ = (
        CheckConstraint(sql_in("status", values_of(DealSheetStatus)), name="status"),
        CheckConstraint("current_version > 0", name="version_positive"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    current_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    status: Mapped[str] = mapped_column(
        Text,
        default=DealSheetStatus.DRAFT.value,
        server_default=DealSheetStatus.DRAFT.value,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class DealSheetVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "deal_sheet_versions"
    __table_args__ = (
        UniqueConstraint(
            "deal_sheet_id", "version", name="uq_deal_sheet_versions_deal_sheet_version"
        ),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "subtotal >= 0 AND discount >= 0 AND usage_fee >= 0 "
            "AND exclusivity_fee >= 0 AND total >= 0",
            name="money_nonnegative",
        ),
        CheckConstraint("usage_days >= 0 AND exclusivity_days >= 0", name="days_nonnegative"),
        CheckConstraint(sql_in("created_by", values_of(ActorType)), name="created_by"),
    )

    deal_sheet_id: Mapped[UUID] = mapped_column(
        ForeignKey("deal_sheets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    usage_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    exclusivity_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    usage_days: Mapped[int] = mapped_column(Integer, nullable=False)
    exclusivity_days: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    rate_card_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str] = mapped_column(Text, nullable=False)


class DealLineItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "deal_line_items"
    __table_args__ = (
        UniqueConstraint(
            "deal_sheet_version_id", "position", name="uq_deal_line_items_version_position"
        ),
        CheckConstraint(sql_in("kind", values_of(DeliverableKind)), name="kind"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("position >= 0", name="position_nonnegative"),
        CheckConstraint(
            "list_price >= 0 AND floor_price >= 0 AND discount >= 0 AND line_total >= 0",
            name="money_nonnegative",
        ),
    )

    deal_sheet_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("deal_sheet_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    list_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    floor_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class Approval(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(sql_in("reason_code", values_of(ApprovalReasonCode)), name="reason_code"),
        CheckConstraint(sql_in("status", values_of(ApprovalStatus)), name="status"),
        Index("ix_approvals_conversation_status", "conversation_id", "status"),
        Index("ix_approvals_terms_hash", "terms_hash"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="RESTRICT"), nullable=False
    )
    reason_code: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_terms: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    terms_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        default=ApprovalStatus.PENDING.value,
        server_default=ApprovalStatus.PENDING.value,
        nullable=False,
    )
    agent_recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApprovalDecision(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "approval_decisions"
    __table_args__ = (
        CheckConstraint(sql_in("decision", values_of(ApprovalDecisionType)), name="decision"),
        CheckConstraint(sql_in("created_by", values_of(ActorType)), name="created_by"),
    )

    approval_id: Mapped[UUID] = mapped_column(
        ForeignKey("approvals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    free_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(Text, nullable=False)


class Agreement(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "agreements"
    __table_args__ = (
        UniqueConstraint("conversation_id", "version", name="uq_agreements_conversation_version"),
        CheckConstraint(sql_in("status", values_of(AgreementStatus)), name="status"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "total >= 0 AND first_offer_total >= 0 AND uplift_ratio >= 0",
            name="money_nonnegative",
        ),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    terms_hash: Mapped[str] = mapped_column(Text, nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    first_offer_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    uplift_ratio: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        default=AgreementStatus.ACTIVE.value,
        server_default=AgreementStatus.ACTIVE.value,
        nullable=False,
    )
