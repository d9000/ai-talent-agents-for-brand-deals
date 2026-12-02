import pytest

from app.lib.rate_limit import InMemoryRateLimiter
from app.types.errors import AppError


def test_rate_limiter_allows_limit_then_returns_retry_after() -> None:
    now = 1000.0
    limiter = InMemoryRateLimiter(clock=lambda: now)

    for _ in range(2):
        limiter.hit("login:test", limit=2, window_seconds=60, detail="Too many attempts.")

    with pytest.raises(AppError) as caught:
        limiter.hit("login:test", limit=2, window_seconds=60, detail="Too many attempts.")

    assert caught.value.status_code == 429
    assert caught.value.code == "RATE_LIMITED"
    assert caught.value.headers == {"Retry-After": "60"}

    now += 61
    limiter.hit("login:test", limit=2, window_seconds=60, detail="Too many attempts.")

    limiter.reset()
    limiter.hit("login:test", limit=2, window_seconds=60, detail="Too many attempts.")
