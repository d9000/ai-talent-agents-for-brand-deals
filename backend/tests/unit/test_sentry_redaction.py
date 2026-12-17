from app.lib import sentry
from app.lib.sentry import capture_llm_fallback, redact_sentry_event


def test_sentry_redacts_credentials_and_prompts() -> None:
    event = {
        "message": "provider failed",
        "extra": {
            "deepseek_api_key": "sk-secret",
            "prompt": "brand message body",
            "conversation_id": "safe-id",
        },
        "request": {"headers": {"Authorization": "Bearer secret", "Accept": "application/json"}},
    }

    redacted = redact_sentry_event(event, {})

    assert redacted["message"] == "provider failed"
    assert redacted["extra"]["deepseek_api_key"] == "[REDACTED]"
    assert redacted["extra"]["prompt"] == "[REDACTED]"
    assert redacted["extra"]["conversation_id"] == "safe-id"
    assert redacted["request"]["headers"]["Authorization"] == "[REDACTED]"
    assert redacted["request"]["headers"]["Accept"] == "application/json"


def test_sentry_truncates_unexpected_long_values() -> None:
    redacted = redact_sentry_event({"extra": {"detail": "x" * 3000}}, {})

    assert redacted["extra"]["detail"].endswith("…[truncated]")
    assert len(redacted["extra"]["detail"]) == 2012


def test_fallback_capture_includes_metadata_only(monkeypatch) -> None:
    captured = {}

    class Client:
        @staticmethod
        def is_active() -> bool:
            return True

    def capture_message(message, **kwargs):
        captured["message"] = message
        captured.update(kwargs)

    monkeypatch.setattr(sentry.sentry_sdk, "get_client", lambda: Client())
    monkeypatch.setattr(sentry.sentry_sdk, "capture_message", capture_message)

    capture_llm_fallback(
        primary_provider="deepseek",
        fallback_provider="deepseek",
        error_class="ProviderError",
    )

    assert captured["message"] == "llm.primary_failed_fallback_used"
    assert captured["tags"]["llm.provider.primary"] == "deepseek"
    assert "prompt" not in str(captured["extras"])
