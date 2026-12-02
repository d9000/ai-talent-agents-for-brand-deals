import math
import time
from collections import defaultdict, deque
from collections.abc import Callable

from app.types.errors import AppError

LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60
MESSAGE_SENDS = 30
MESSAGE_WINDOW_SECONDS = 60
AGENT_RUNS = 10
AGENT_WINDOW_SECONDS = 60
CONVERSATION_CREATES = 10
CONVERSATION_WINDOW_SECONDS = 3600


class InMemoryRateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        detail: str,
    ) -> None:
        now = self._clock()
        hits = self._hits[key]
        while hits and hits[0] <= now - window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            retry_after = max(1, math.ceil(window_seconds - (now - hits[0])))
            raise AppError(
                status_code=429,
                code="RATE_LIMITED",
                title="Too many requests",
                detail=detail,
                headers={"Retry-After": str(retry_after)},
            )
        hits.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = InMemoryRateLimiter()
