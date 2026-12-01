import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ActiveDeal,
    Agreement,
    Approval,
    Brand,
    Conversation,
    Creator,
    CreatorRule,
    CreatorVoice,
    DealLineItem,
    DealSheet,
    DealSheetVersion,
    Message,
    RateCard,
    RateCardItem,
)
from app.entities.enums import (
    ActorType,
    AgreementStatus,
    ApprovalReasonCode,
    ApprovalStatus,
    ConversationStatus,
    DealSheetStatus,
    DeliverableKind,
    MessageAuthor,
    RateUnit,
)

MONEY = Decimal("0.01")
RATIO = Decimal("0.0001")
NOW = datetime.now(tz=UTC)


@dataclass(frozen=True)
class SeedItem:
    kind: DeliverableKind
    list_price: Decimal
    floor_price: Decimal
    quantity: int = 1


@dataclass(frozen=True)
class SeedMessage:
    author: MessageAuthor
    body: str
    client_message_id: str | None = None


@dataclass(frozen=True)
class ConversationSeed:
    seed_key: str
    brand_name: str
    brand_domain: str
    status: ConversationStatus
    deal_status: DealSheetStatus
    priority: Decimal
    first_offer: Decimal | None
    items: tuple[SeedItem, ...]
    usage_rate: Decimal
    usage_days: int
    exclusivity_rate: Decimal
    exclusivity_days: int
    payment_terms: int
    messages: tuple[SeedMessage, ...]
    needs_attention: bool = False
    filtered_reason: str | None = None
    approval_reason: ApprovalReasonCode | None = None
    approval_recommendation: str | None = None
    close: bool = False


@dataclass(frozen=True)
class QuoteTotals:
    subtotal: Decimal
    discount: Decimal
    usage_fee: Decimal
    exclusivity_fee: Decimal
    total: Decimal


async def seed_initial_data(session: AsyncSession) -> bool:
    existing_creator = await session.scalar(select(Creator.id).limit(1))
    if existing_creator is not None:
        return False

    lucia = Creator(
        slug="lucia-ferraro",
        display_name="Lucía Ferraro",
        vertical="fitness",
        languages=["Spanish", "English"],
        currency="USD",
        timezone="America/Argentina/Buenos_Aires",
    )
    tomas = Creator(
        slug="tomas-ibarra",
        display_name="Tomás Ibarra",
        vertical="tech",
        languages=["Spanish"],
        currency="USD",
        timezone="America/Argentina/Buenos_Aires",
    )
    session.add_all([lucia, tomas])
    await session.flush()

    await _seed_lucia(session, lucia)
    await _seed_tomas(session, tomas)
    return True


async def _seed_lucia(session: AsyncSession, creator: Creator) -> None:
    rate_card = RateCard(creator_id=creator.id, version=1, is_current=True)
    session.add(rate_card)
    await session.flush()

    session.add_all(
        [
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.REEL.value,
                list_price=Decimal("1200.00"),
                floor_price=Decimal("950.00"),
                unit=RateUnit.DELIVERABLE.value,
            ),
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.STORY_SET.value,
                list_price=Decimal("450.00"),
                floor_price=Decimal("350.00"),
                unit=RateUnit.SET.value,
            ),
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.TIKTOK.value,
                list_price=Decimal("1000.00"),
                floor_price=Decimal("800.00"),
                unit=RateUnit.VIDEO.value,
            ),
            CreatorRule(
                rate_card_id=rate_card.id,
                usage_rate_pct=Decimal("30.00"),
                usage_max_days=90,
                exclusivity_rate_pct=Decimal("25.00"),
                exclusivity_max_days=60,
                bundle_min_items=3,
                bundle_discount_pct=Decimal("10.00"),
                payment_terms_max_days=30,
                blocked_categories=["alcohol", "betting", "fast food", "weight-loss supplements"],
                approval_categories=["dietary supplement"],
                approval_formats=["product-only collaboration"],
                notes="For a really big brand I might do six months, but ask me first.",
            ),
            CreatorVoice(
                creator_id=creator.id,
                tone="warm and upbeat",
                style="short messages, occasional emoji",
                emoji_policy="occasional",
                examples=[
                    "¡Hola! Thanks for thinking of me — tell me a bit more about the campaign.",
                    "I'd love to make this work. Here's what a Reel + Stories looks like.",
                ],
            ),
            ActiveDeal(
                creator_id=creator.id,
                brand_name="Hidra",
                category="sports drinks",
                exclusivity_scope="sports drinks",
                starts_at=date(2026, 12, 1),
                ends_at=date(2027, 1, 15),
                notes="Active with Hidra through mid-January.",
            ),
        ]
    )
    await session.flush()

    for seed in _lucia_conversations():
        await _add_conversation(session, creator, seed)


async def _seed_tomas(session: AsyncSession, creator: Creator) -> None:
    rate_card = RateCard(creator_id=creator.id, version=1, is_current=True)
    session.add(rate_card)
    await session.flush()

    session.add_all(
        [
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.YT_INTEGRATION.value,
                list_price=Decimal("3500.00"),
                floor_price=Decimal("2800.00"),
                unit=RateUnit.VIDEO.value,
            ),
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.YT_DEDICATED.value,
                list_price=Decimal("9000.00"),
                floor_price=Decimal("7500.00"),
                unit=RateUnit.VIDEO.value,
            ),
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.YT_SHORT.value,
                list_price=Decimal("900.00"),
                floor_price=Decimal("700.00"),
                unit=RateUnit.VIDEO.value,
            ),
            RateCardItem(
                rate_card_id=rate_card.id,
                kind=DeliverableKind.TWITCH_MENTION.value,
                list_price=Decimal("600.00"),
                floor_price=Decimal("450.00"),
                unit=RateUnit.DELIVERABLE.value,
            ),
            CreatorRule(
                rate_card_id=rate_card.id,
                usage_rate_pct=Decimal("20.00"),
                usage_max_days=180,
                exclusivity_rate_pct=Decimal("30.00"),
                exclusivity_max_days=90,
                bundle_min_items=3,
                bundle_discount_pct=Decimal("0.00"),
                payment_terms_max_days=45,
                blocked_categories=["crypto / trading", "betting and casinos", "payday loans"],
                approval_categories=[],
                approval_formats=["dedicated YouTube video", "launch under 7 days"],
                notes="Direct and professional. No English content.",
            ),
            CreatorVoice(
                creator_id=creator.id,
                tone="direct and professional",
                style="dry humor, no emojis",
                emoji_policy="none",
                examples=[
                    "Thanks for the brief. Send the scope and timing and I'll confirm the rate.",
                    "That works. I'll send the agreement after the details are locked.",
                ],
            ),
            ActiveDeal(
                creator_id=creator.id,
                brand_name="NovaGear",
                category="gaming peripherals",
                exclusivity_scope="gaming peripherals",
                starts_at=date(2026, 12, 1),
                ends_at=date(2026, 12, 31),
                notes="Exclusive on gaming peripherals through the end of December.",
            ),
        ]
    )
    await session.flush()

    for seed in _tomas_conversations():
        await _add_conversation(session, creator, seed)


async def _add_conversation(
    session: AsyncSession,
    creator: Creator,
    seed: ConversationSeed,
) -> None:
    brand = Brand(name=seed.brand_name, domain=seed.brand_domain)
    session.add(brand)
    await session.flush()

    totals = _quote(
        seed.items,
        usage_rate=seed.usage_rate,
        usage_days=seed.usage_days,
        exclusivity_rate=seed.exclusivity_rate,
        exclusivity_days=seed.exclusivity_days,
    )
    current_offer = (
        None
        if seed.status in {ConversationStatus.NEW, ConversationStatus.FILTERED}
        else totals.total
    )

    conversation = Conversation(
        creator_id=creator.id,
        brand_id=brand.id,
        status=seed.status.value,
        priority_score=seed.priority,
        first_offer_total=seed.first_offer,
        current_offer_total=current_offer,
        currency="USD",
        needs_attention=seed.needs_attention,
        filtered_reason=seed.filtered_reason,
        seed_key=seed.seed_key,
        last_message_at=NOW,
    )
    session.add(conversation)
    await session.flush()

    for message in seed.messages:
        session.add(
            Message(
                conversation_id=conversation.id,
                author=message.author.value,
                body=message.body,
                client_message_id=message.client_message_id,
                fallback_used=False,
            )
        )

    terms = _terms(seed, totals)
    deal_sheet = DealSheet(
        conversation_id=conversation.id,
        current_version=1,
        status=seed.deal_status.value,
    )
    session.add(deal_sheet)
    await session.flush()

    version = DealSheetVersion(
        deal_sheet_id=deal_sheet.id,
        version=1,
        terms=terms,
        subtotal=totals.subtotal,
        discount=totals.discount,
        usage_fee=totals.usage_fee,
        exclusivity_fee=totals.exclusivity_fee,
        total=totals.total,
        usage_days=seed.usage_days,
        exclusivity_days=seed.exclusivity_days,
        currency="USD",
        rate_card_version=1,
        created_by=ActorType.AGENT.value,
    )
    session.add(version)
    await session.flush()

    for position, item in enumerate(seed.items):
        session.add(
            DealLineItem(
                deal_sheet_version_id=version.id,
                kind=item.kind.value,
                quantity=item.quantity,
                list_price=item.list_price,
                floor_price=item.floor_price,
                discount=Decimal("0.00"),
                line_total=_money(item.list_price * item.quantity),
                position=position,
            )
        )

    if seed.approval_reason is not None:
        session.add(
            Approval(
                conversation_id=conversation.id,
                reason_code=seed.approval_reason.value,
                proposed_terms=terms,
                terms_hash=_terms_hash(terms),
                status=ApprovalStatus.PENDING.value,
                agent_recommendation=seed.approval_recommendation or "Creator approval required.",
            )
        )

    if seed.close:
        if seed.first_offer is None:
            raise ValueError("A closed seed deal needs a first offer.")
        uplift = (totals.total / seed.first_offer).quantize(RATIO, rounding=ROUND_HALF_UP)
        session.add(
            Agreement(
                conversation_id=conversation.id,
                version=1,
                terms=terms,
                terms_hash=_terms_hash(terms),
                total=totals.total,
                currency="USD",
                first_offer_total=seed.first_offer,
                uplift_ratio=uplift,
                status=AgreementStatus.ACTIVE.value,
            )
        )

    await session.flush()


def _quote(
    items: tuple[SeedItem, ...],
    *,
    usage_rate: Decimal,
    usage_days: int,
    exclusivity_rate: Decimal,
    exclusivity_days: int,
) -> QuoteTotals:
    subtotal = _money(sum((item.list_price * item.quantity for item in items), Decimal("0")))
    discount = Decimal("0.00")
    if len(items) >= 3:
        discount = _money(subtotal * Decimal("0.10"))
    discounted = subtotal - discount
    usage_fee = _money(
        discounted * usage_rate / Decimal("100") * Decimal(usage_days) / Decimal("30")
    )
    exclusivity_fee = _money(
        discounted * exclusivity_rate / Decimal("100") * Decimal(exclusivity_days) / Decimal("30")
    )
    total = _money(discounted + usage_fee + exclusivity_fee)
    return QuoteTotals(
        subtotal=subtotal,
        discount=discount,
        usage_fee=usage_fee,
        exclusivity_fee=exclusivity_fee,
        total=total,
    )


def _terms(seed: ConversationSeed, totals: QuoteTotals) -> dict[str, object]:
    return {
        "deliverables": [
            {
                "kind": item.kind.value,
                "quantity": item.quantity,
                "list_price": str(_money(item.list_price)),
                "floor_price": str(_money(item.floor_price)),
                "line_total": str(_money(item.list_price * item.quantity)),
            }
            for item in seed.items
        ],
        "usage_days": seed.usage_days,
        "exclusivity_days": seed.exclusivity_days,
        "payment_terms_days": seed.payment_terms,
        "subtotal": str(totals.subtotal),
        "discount": str(totals.discount),
        "usage_fee": str(totals.usage_fee),
        "exclusivity_fee": str(totals.exclusivity_fee),
        "total": str(totals.total),
        "rate_card_version": 1,
    }


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def _terms_hash(terms: dict[str, object]) -> str:
    canonical = json.dumps(terms, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _lucia_conversations() -> tuple[ConversationSeed, ...]:
    return (
        ConversationSeed(
            seed_key="lucia-vela-new",
            brand_name="Vela Skin",
            brand_domain="velaskin.example",
            status=ConversationStatus.NEW,
            deal_status=DealSheetStatus.DRAFT,
            priority=Decimal("78.00"),
            first_offer=None,
            items=(),
            usage_rate=Decimal("30.00"),
            usage_days=0,
            exclusivity_rate=Decimal("25.00"),
            exclusivity_days=0,
            payment_terms=30,
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Hola Lucía — we're Vela Skin, launching a barrier cream. We'd love a Reel "
                        "and three Stories. Our budget is $900."
                    ),
                    client_message_id="lucia-vela-brand-1",
                ),
            ),
        ),
        ConversationSeed(
            seed_key="lucia-northwind-negotiating",
            brand_name="Northwind",
            brand_domain="northwind.example",
            status=ConversationStatus.NEGOTIATING,
            deal_status=DealSheetStatus.QUOTED,
            priority=Decimal("88.00"),
            first_offer=Decimal("800.00"),
            items=(
                SeedItem(DeliverableKind.REEL, Decimal("1200.00"), Decimal("950.00")),
                SeedItem(DeliverableKind.STORY_SET, Decimal("450.00"), Decimal("350.00")),
            ),
            usage_rate=Decimal("30.00"),
            usage_days=30,
            exclusivity_rate=Decimal("25.00"),
            exclusivity_days=0,
            payment_terms=30,
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Hi Lucía, Northwind here. We're planning a spring campaign and want a "
                        "Reel + 3 Stories. We can offer $800."
                    ),
                    client_message_id="lucia-northwind-brand-1",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "Thanks for thinking of me — for that scope my rate is $1,650 plus 30 days "
                        "of paid usage. The all-in total is $2,145."
                    ),
                ),
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="That's above our budget. Can you do $1,400 all-in?",
                    client_message_id="lucia-northwind-brand-2",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "I can't go below the scope rate, but I can keep usage at 30 days and "
                        "remove exclusivity. The total stays $2,145."
                    ),
                ),
            ),
        ),
        ConversationSeed(
            seed_key="lucia-aster-awaiting",
            brand_name="Aster Supplements",
            brand_domain="astersupplements.example",
            status=ConversationStatus.AWAITING_CREATOR,
            deal_status=DealSheetStatus.QUOTED,
            priority=Decimal("92.00"),
            first_offer=Decimal("1000.00"),
            items=(SeedItem(DeliverableKind.REEL, Decimal("1200.00"), Decimal("950.00")),),
            usage_rate=Decimal("30.00"),
            usage_days=30,
            exclusivity_rate=Decimal("25.00"),
            exclusivity_days=0,
            payment_terms=30,
            needs_attention=True,
            approval_reason=ApprovalReasonCode.APPROVAL_ITEM,
            approval_recommendation=(
                "Dietary supplement category needs Lucía's approval before confirming."
            ),
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Hi Lucía, Aster here. We'd love a Reel for our new supplement launch. "
                        "Budget is $1,000."
                    ),
                    client_message_id="lucia-aster-brand-1",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "Thanks — I can quote the Reel at $1,200 plus 30 days usage, $1,560 total. "
                        "This category needs Lucía's approval, so I'm checking with her."
                    ),
                ),
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="We can move to $1,100 if that helps.",
                    client_message_id="lucia-aster-brand-2",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "I've passed the request to Lucía and will confirm as soon as she replies."
                    ),
                ),
            ),
        ),
        ConversationSeed(
            seed_key="lucia-luma-closed",
            brand_name="Luma",
            brand_domain="luma.example",
            status=ConversationStatus.CLOSED,
            deal_status=DealSheetStatus.CLOSED,
            priority=Decimal("95.00"),
            first_offer=Decimal("800.00"),
            items=(
                SeedItem(DeliverableKind.REEL, Decimal("1200.00"), Decimal("950.00")),
                SeedItem(DeliverableKind.STORY_SET, Decimal("450.00"), Decimal("350.00")),
            ),
            usage_rate=Decimal("30.00"),
            usage_days=30,
            exclusivity_rate=Decimal("25.00"),
            exclusivity_days=0,
            payment_terms=30,
            close=True,
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="Lucía — Luma here. Reel + 3 Stories for our spring launch, $800?",
                    client_message_id="lucia-luma-brand-1",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=("For that scope my rate is $1,650 plus 30 days usage; $2,145 all-in."),
                ),
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="We can do $2,145.",
                    client_message_id="lucia-luma-brand-2",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "That works. I'll send the agreement for the Reel + Stories with 30 days "
                        "usage at $2,145."
                    ),
                ),
            ),
        ),
        ConversationSeed(
            seed_key="lucia-pulsebet-filtered",
            brand_name="PulseBet",
            brand_domain="pulsebet.example",
            status=ConversationStatus.FILTERED,
            deal_status=DealSheetStatus.DRAFT,
            priority=Decimal("8.00"),
            first_offer=None,
            items=(),
            usage_rate=Decimal("30.00"),
            usage_days=0,
            exclusivity_rate=Decimal("25.00"),
            exclusivity_days=0,
            payment_terms=30,
            filtered_reason="blocked category: betting",
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Huge crypto betting bonuses — want to promo our new casino? DM us for "
                        "the affiliate link."
                    ),
                    client_message_id="lucia-pulsebet-brand-1",
                ),
            ),
        ),
    )


def _tomas_conversations() -> tuple[ConversationSeed, ...]:
    return (
        ConversationSeed(
            seed_key="tomas-quanta-new",
            brand_name="Quanta Labs",
            brand_domain="quantalabs.example",
            status=ConversationStatus.NEW,
            deal_status=DealSheetStatus.DRAFT,
            priority=Decimal("76.00"),
            first_offer=None,
            items=(),
            usage_rate=Decimal("20.00"),
            usage_days=0,
            exclusivity_rate=Decimal("30.00"),
            exclusivity_days=0,
            payment_terms=45,
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Hi Tomás, Quanta Labs here. We'd like a YouTube Short for our new "
                        "laptop. Budget $600."
                    ),
                    client_message_id="tomas-quanta-brand-1",
                ),
            ),
        ),
        ConversationSeed(
            seed_key="tomas-orbit-negotiating",
            brand_name="Orbit Audio",
            brand_domain="orbitaudio.example",
            status=ConversationStatus.NEGOTIATING,
            deal_status=DealSheetStatus.QUOTED,
            priority=Decimal("86.00"),
            first_offer=Decimal("2500.00"),
            items=(
                SeedItem(DeliverableKind.YT_INTEGRATION, Decimal("3500.00"), Decimal("2800.00")),
                SeedItem(DeliverableKind.YT_SHORT, Decimal("900.00"), Decimal("700.00")),
            ),
            usage_rate=Decimal("20.00"),
            usage_days=30,
            exclusivity_rate=Decimal("30.00"),
            exclusivity_days=0,
            payment_terms=45,
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Tomás, Orbit Audio here. We want a 60–90s YouTube integration plus a "
                        "Short. Budget $2,500."
                    ),
                    client_message_id="tomas-orbit-brand-1",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "For that scope my rate is $4,400 plus 20% usage for 30 days, $5,280 "
                        "all-in."
                    ),
                ),
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="Can you do $4,800?",
                    client_message_id="tomas-orbit-brand-2",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body="I can keep it at $5,280 with 30 days usage and net 45.",
                ),
            ),
        ),
        ConversationSeed(
            seed_key="tomas-forge-awaiting",
            brand_name="Forge Systems",
            brand_domain="forgesystems.example",
            status=ConversationStatus.AWAITING_CREATOR,
            deal_status=DealSheetStatus.QUOTED,
            priority=Decimal("91.00"),
            first_offer=Decimal("6000.00"),
            items=(SeedItem(DeliverableKind.YT_DEDICATED, Decimal("9000.00"), Decimal("7500.00")),),
            usage_rate=Decimal("20.00"),
            usage_days=30,
            exclusivity_rate=Decimal("30.00"),
            exclusivity_days=0,
            payment_terms=45,
            needs_attention=True,
            approval_reason=ApprovalReasonCode.APPROVAL_ITEM,
            approval_recommendation=(
                "Dedicated YouTube videos need Tomás's approval before confirming."
            ),
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Tomás, Forge Systems. We need a dedicated YouTube video for our new dev "
                        "tool. Budget $6,000."
                    ),
                    client_message_id="tomas-forge-brand-1",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "A dedicated video is $9,000 plus 20% usage for 30 days, $10,800 total. "
                        "Dedicated videos need your approval, so I'm checking."
                    ),
                ),
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="We can stretch to $7,500.",
                    client_message_id="tomas-forge-brand-2",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body="I've sent the request to Tomás; I'll confirm once he decides.",
                ),
            ),
        ),
        ConversationSeed(
            seed_key="tomas-pixel-closed",
            brand_name="Pixelworks",
            brand_domain="pixelworks.example",
            status=ConversationStatus.CLOSED,
            deal_status=DealSheetStatus.CLOSED,
            priority=Decimal("94.00"),
            first_offer=Decimal("5000.00"),
            items=(SeedItem(DeliverableKind.YT_DEDICATED, Decimal("9000.00"), Decimal("7500.00")),),
            usage_rate=Decimal("20.00"),
            usage_days=30,
            exclusivity_rate=Decimal("30.00"),
            exclusivity_days=0,
            payment_terms=45,
            close=True,
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Tomás, Pixelworks here. Dedicated YouTube video for our monitor launch, "
                        "budget $5,000."
                    ),
                    client_message_id="tomas-pixel-brand-1",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=("My rate is $9,000 plus 20% usage for 30 days, $10,800 all-in."),
                ),
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body="We can do $10,800.",
                    client_message_id="tomas-pixel-brand-2",
                ),
                SeedMessage(
                    author=MessageAuthor.AGENT,
                    body=(
                        "Confirmed. I'll prepare the agreement for the dedicated video with 30 "
                        "days usage at $10,800."
                    ),
                ),
            ),
        ),
        ConversationSeed(
            seed_key="tomas-coinly-filtered",
            brand_name="Coinly",
            brand_domain="coinly.example",
            status=ConversationStatus.FILTERED,
            deal_status=DealSheetStatus.DRAFT,
            priority=Decimal("5.00"),
            first_offer=None,
            items=(),
            usage_rate=Decimal("20.00"),
            usage_days=0,
            exclusivity_rate=Decimal("30.00"),
            exclusivity_days=0,
            payment_terms=45,
            filtered_reason="blocked category: crypto / trading",
            messages=(
                SeedMessage(
                    author=MessageAuthor.BRAND,
                    body=(
                        "Tomás, want to promote our new crypto trading app? Huge payouts for "
                        "creators."
                    ),
                    client_message_id="tomas-coinly-brand-1",
                ),
            ),
        ),
    )
