from typing import Any, cast

import sentry_sdk

from app.config import Settings

SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "csrf",
    "csrf_token",
    "gemini_api_key",
    "openai_api_key",
    "password",
    "prompt",
    "secret",
    "session",
    "session_token",
    "token",
    "token_hash",
}


def redact_sentry_event(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    return cast(dict[str, Any], _redact(event))


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if str(key).lower() in SENSITIVE_KEYS else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str) and len(value) > 2000:
        return value[:2000] + "…[truncated]"
    return value


def init_sentry(settings: Settings) -> None:
    if not settings.sentry_dsn:
        return

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.app_version,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,  # type: ignore[call-arg]
        before_send=redact_sentry_event,  # type: ignore[arg-type]
    )


def capture_llm_fallback(
    *,
    primary_provider: str,
    fallback_provider: str,
    error_class: str,
) -> None:
    if not sentry_sdk.get_client().is_active():
        return
    sentry_sdk.capture_message(
        "llm.primary_failed_fallback_used",
        level="warning",
        tags={
            "llm.provider.primary": primary_provider,
            "llm.provider.fallback": fallback_provider,
            "llm.error_class": error_class,
        },
        extras={"retryable": True},
    )
