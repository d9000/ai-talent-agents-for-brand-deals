from app.agent.llm_gateway import ModelGateway
from app.agent.providers.circuit_breaker import CircuitBreaker
from app.agent.providers.deepseek import DeepSeekGateway
from app.agent.providers.fallback import FallbackGateway
from app.config import Settings

_BREAKERS: dict[str, CircuitBreaker] = {}


def _breaker(name: str, settings: Settings) -> CircuitBreaker:
    key = f"{name}:{settings.llm_circuit_failures}:{settings.llm_circuit_cooldown_seconds}"
    breaker = _BREAKERS.get(key)
    if breaker is None:
        breaker = CircuitBreaker(
            failure_threshold=settings.llm_circuit_failures,
            cooldown_seconds=settings.llm_circuit_cooldown_seconds,
        )
        _BREAKERS[key] = breaker
    return breaker


def build_gateway(settings: Settings) -> ModelGateway | None:
    primary = _deepseek_primary(settings)
    fallback = _deepseek_fallback(settings)

    if primary is not None and fallback is not None:
        return FallbackGateway(
            primary,
            fallback,
            primary_retries=settings.llm_primary_retries,
            primary_ttft_timeout_seconds=settings.llm_primary_ttft_timeout_seconds,
            fallback_ttft_timeout_seconds=settings.llm_fallback_ttft_timeout_seconds,
            circuit_failures=settings.llm_circuit_failures,
            circuit_cooldown_seconds=settings.llm_circuit_cooldown_seconds,
            fallback_effort=settings.llm_fallback_effort,
            primary_breaker=_breaker(f"deepseek:{settings.llm_primary_model}", settings),
            fallback_breaker=_breaker(f"deepseek:{settings.llm_fallback_model}", settings),
        )
    return primary or fallback


def _deepseek_key(settings: Settings) -> str:
    return settings.deepseek_api_key.get_secret_value() if settings.deepseek_api_key else ""


def _deepseek_primary(settings: Settings) -> DeepSeekGateway | None:
    key = _deepseek_key(settings)
    if settings.llm_primary_provider != "deepseek" or not key or not settings.llm_primary_model:
        return None
    return DeepSeekGateway(
        api_key=key,
        model=settings.llm_primary_model,
        base_url=settings.deepseek_base_url,
        timeout_seconds=settings.llm_primary_timeout_seconds,
        input_price=settings.llm_primary_input_price,
        cached_input_price=settings.llm_primary_cached_input_price,
        output_price=settings.llm_primary_output_price,
    )


def _deepseek_fallback(settings: Settings) -> DeepSeekGateway | None:
    key = _deepseek_key(settings)
    if (
        settings.llm_fallback_provider != "deepseek"
        or not key
        or not settings.llm_fallback_model
        or not settings.llm_fallback_enabled
    ):
        return None
    return DeepSeekGateway(
        api_key=key,
        model=settings.llm_fallback_model,
        base_url=settings.deepseek_base_url,
        timeout_seconds=settings.llm_fallback_timeout_seconds,
        input_price=settings.llm_fallback_input_price,
        cached_input_price=settings.llm_fallback_cached_input_price,
        output_price=settings.llm_fallback_output_price,
    )
