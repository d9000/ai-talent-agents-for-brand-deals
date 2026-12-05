FALLBACK_STATUSES = {401, 402, 403, 404, 408, 409, 429, 500, 502, 503, 504, 529}


class ProviderError(Exception):
    def __init__(
        self,
        provider: str,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable

    @property
    def should_fallback(self) -> bool:
        return self.retryable or self.status_code in FALLBACK_STATUSES
