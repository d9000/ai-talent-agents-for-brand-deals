from app.agent.providers.circuit_breaker import CircuitBreaker, CircuitState


def test_circuit_opens_after_threshold_and_half_open_probe() -> None:
    now = 0.0
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=60, clock=lambda: now)

    assert breaker.allow_request() is True
    for _ in range(3):
        breaker.record_failure()

    assert breaker.state is CircuitState.OPEN
    assert breaker.allow_request() is False

    now = 61
    assert breaker.allow_request() is True
    assert breaker.state is CircuitState.HALF_OPEN
    assert breaker.allow_request() is False

    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN

    now = 122
    assert breaker.allow_request() is True
    breaker.record_success()
    assert breaker.state is CircuitState.CLOSED


def test_circuit_success_resets_failure_count() -> None:
    breaker = CircuitBreaker(failure_threshold=2, clock=lambda: 0.0)

    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()

    assert breaker.state is CircuitState.CLOSED
    assert breaker.allow_request() is True
