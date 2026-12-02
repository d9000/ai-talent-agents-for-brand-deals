from typing import Any

import structlog

logger = structlog.get_logger(__name__)


def audit(
    action: str,
    *,
    actor: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    conversation_id: str | None = None,
    **fields: Any,
) -> None:
    logger.info(
        "audit",
        action=action,
        actor=actor,
        entity_type=entity_type,
        entity_id=entity_id,
        conversation_id=conversation_id,
        **fields,
    )
