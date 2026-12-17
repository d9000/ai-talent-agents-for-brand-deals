from enum import StrEnum


class ConversationStatus(StrEnum):
    NEW = "new"
    QUALIFYING = "qualifying"
    NEGOTIATING = "negotiating"
    AWAITING_CREATOR = "awaiting_creator"
    AWAITING_BRAND = "awaiting_brand"
    CLOSED = "closed"
    DECLINED = "declined"
    FILTERED = "filtered"
    STALLED = "stalled"


class DealSheetStatus(StrEnum):
    DRAFT = "draft"
    QUOTED = "quoted"
    NEGOTIATING = "negotiating"
    AGREEING = "agreeing"
    CLOSED = "closed"
    DECLINED = "declined"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"


class AgreementStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"


class MessageAuthor(StrEnum):
    BRAND = "brand"
    CREATOR = "creator"
    AGENT = "agent"
    SYSTEM = "system"


class AgentRunStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ApprovalReasonCode(StrEnum):
    BELOW_FLOOR = "BELOW_FLOOR"
    USAGE_CAP = "USAGE_CAP"
    EXCLUSIVITY_CAP = "EXCLUSIVITY_CAP"
    PAYMENT_TERMS = "PAYMENT_TERMS"
    APPROVAL_ITEM = "APPROVAL_ITEM"
    AMBIGUOUS = "AMBIGUOUS"
    POST_CLOSE_CHANGE = "POST_CLOSE_CHANGE"


class ApprovalDecisionType(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    INSTRUCT = "instruct"


class DeliverableKind(StrEnum):
    REEL = "reel"
    STORY_SET = "story_set"
    TIKTOK = "tiktok"
    YT_INTEGRATION = "yt_integration"
    YT_DEDICATED = "yt_dedicated"
    YT_SHORT = "yt_short"
    TWITCH_MENTION = "twitch_mention"


class RateUnit(StrEnum):
    DELIVERABLE = "deliverable"
    SET = "set"
    VIDEO = "video"


class ActorType(StrEnum):
    BRAND = "brand"
    CREATOR = "creator"
    AGENT = "agent"
    SYSTEM = "system"


class ModelProvider(StrEnum):
    OPENAI = "openai"
    GOOGLE = "google"
    DEEPSEEK = "deepseek"


class EffortLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"
    MAX = "max"


def values_of(enum_type: type[StrEnum]) -> tuple[str, ...]:
    return tuple(member.value for member in enum_type)


class Intent(StrEnum):
    OFFER = "offer"
    COUNTER_OFFER = "counter_offer"
    ACCEPT = "accept"
    DECLINE = "decline"
    QUESTION = "question"
    SPAM = "spam"
    BLOCKED_CATEGORY = "blocked_category"
    OTHER = "other"
