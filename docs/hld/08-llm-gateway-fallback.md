# 08 — LLM Gateway and Model Fallback

**Status:** Draft v0.3 · 2026-12-01

---

**Implementation status:** the OpenAI Responses and Gemini adapters, jittered retry/fallback wrapper, first-token and total timeouts, per-process circuit breakers, partial-stream reset and fallback retry, background agent worker, conversation event bus, and idempotency replay are implemented. Fallback failures are reported as metadata-only Sentry events. Live provider calls require the two API keys; tool-calling parity remains a later slice.

## 8.1 Summary

All model calls go through one gateway. OpenAI GPT-6.2 Sol is the primary model. If it fails for a retryable reason, the gateway reports the failure to Sentry and retries the same request on Gemini 4 Hydrogen. The fallback is an added reliability feature, not a challenge requirement.

This design keeps the provider choice out of the graph and tools. A node asks the gateway for a completion or a stream; it does not know which provider answered.

## 8.2 Model selection

| Role | Provider | Model | Why |
|---|---|---|---|
| Primary | OpenAI | `gpt-6.2-sol` at `high` | Matches Claude Sonnet 5.5 max on the AA index (55) at a fraction of the measured task cost; concise and fast per task |
| Fallback | Google | `gemini-4-hydrogen` at `xhigh` | 54 AA index, lower token price, 1M context, and multimodal input; independent provider |
| Primary latency option | OpenAI | `gpt-6.2-sol` at `medium` | 52 AA index and 3.6s TTFT; config-only if high effort feels slow |
| Fallback latency option | Google | `gemini-4-hydrogen` at `high` | 51 AA index and 17.6s TTFT; config-only for a faster fallback |

There is no separate reasoner. The primary model handles reasoning effort itself.

The exact model IDs and effort levels are environment variables:

```text
LLM_PRIMARY_PROVIDER=openai
LLM_PRIMARY_MODEL=gpt-6.2-sol
LLM_PRIMARY_EFFORT=high

LLM_FALLBACK_PROVIDER=google
LLM_FALLBACK_MODEL=gemini-4-hydrogen
LLM_FALLBACK_EFFORT=xhigh
```

Keys are `OPENAI_API_KEY` and `GEMINI_API_KEY`.

**Why this choice:** GPT-6.2 Sol high matches Sonnet 5.5 max on the AA index (55) at ≤$1.01 vs $10.02 measured max-effort task cost, and is much faster to first token (15.2s vs 263.9s). The saving is token efficiency, not a lower list price. Gemini 4 Hydrogen xhigh is one point behind Sonnet max at roughly one-third of the task cost and a lower token price. The fallback is for availability, not cost arbitrage.

## 8.3 Compatibility

The providers do not share one client shape. The gateway has two adapters:

- **OpenAI adapter:** Responses API with function calling, streaming, preserved reasoning, and prompt caching. Keep the prompt prefix stable and append new instructions so caching and reasoning survive multi-turn conversations. The model is `gpt-6.2-sol`; reasoning effort is a request parameter.
- **Gemini adapter:** native Gemini API with function calling, streaming, structured outputs, thinking levels (`low`, `medium`, `high`, `xhigh`), thought signatures across tool turns, implicit caching only, and multimodal input (text, image, audio, video, PDF). The model is `gemini-4-hydrogen`.

Use `langchain-openai` for the OpenAI adapter and `langchain-google-genai` for the Gemini adapter while their contracts hold. If LangChain parity blocks tool calls or preserved reasoning, use the native async SDKs behind the same gateway interface. The graph and tools never import either SDK.

A small contract suite runs before the agent is built:

1. Plain completion.
2. Streaming completion.
3. One tool call with a Pydantic schema.
4. A multi-turn tool result.
5. A malformed tool call is rejected, not executed.
6. Reasoning items or thought signatures survive a multi-turn tool round.
7. Effort mapping reaches the provider.
8. Cached input and reasoning token usage are reported.

If the fallback fails the tool-call contract, the fallback is degraded to a non-tool completion for the draft node only, and that limitation is recorded. Full parity is the target.

## 8.4 Configuration

| Variable | Purpose | Default |
|---|---|---|
| `LLM_PRIMARY_PROVIDER` | Provider id | `openai` |
| `LLM_PRIMARY_MODEL` | Primary model id | `gpt-6.2-sol` |
| `LLM_PRIMARY_EFFORT` | Primary reasoning effort | `high` |
| `OPENAI_API_KEY` | Primary key | required |
| `OPENAI_BASE_URL` | Primary API base | `https://api.openai.com/v1` |
| `LLM_FALLBACK_PROVIDER` | Fallback provider id | `google` |
| `LLM_FALLBACK_MODEL` | Fallback model id | `gemini-4-hydrogen` |
| `LLM_FALLBACK_EFFORT` | Fallback reasoning effort | `xhigh` |
| `GEMINI_API_KEY` | Fallback key | required |
| `GEMINI_BASE_URL` | Fallback API base | `https://generativelanguage.googleapis.com/v1beta` |
| `LLM_FALLBACK_ENABLED` | Disable fallback in tests | `true` |
| `LLM_TEMPERATURE` | Optional; omit for reasoning models that reject it | unset |
| `LLM_MAX_OUTPUT_TOKENS` | Per-call cap | e.g. `8192` |
| `LLM_PRIMARY_TIMEOUT_SECONDS` | Primary total timeout | `120` |
| `LLM_FALLBACK_TIMEOUT_SECONDS` | Fallback total timeout | `120` |
| `LLM_PRIMARY_TTFT_TIMEOUT_SECONDS` | Primary first-token timeout | `30` |
| `LLM_FALLBACK_TTFT_TIMEOUT_SECONDS` | Fallback first-token timeout | `60` |
| `LLM_PRIMARY_RETRIES` | Retries before fallback | `1` |
| `LLM_PRIMARY_INPUT_PRICE` | USD per 1M input tokens | `2.00` |
| `LLM_PRIMARY_CACHED_INPUT_PRICE` | USD per 1M cached input tokens | `0.10` |
| `LLM_PRIMARY_OUTPUT_PRICE` | USD per 1M output tokens | `10.00` |
| `LLM_FALLBACK_INPUT_PRICE` | USD per 1M input tokens | `1.50` |
| `LLM_FALLBACK_CACHED_INPUT_PRICE` | USD per 1M cached input tokens | `0.075` |
| `LLM_FALLBACK_OUTPUT_PRICE` | USD per 1M output tokens | `7.50` |
| `LLM_CIRCUIT_FAILURES` | Failures before opening circuit | `3` |
| `LLM_CIRCUIT_COOLDOWN_SECONDS` | Open duration | `60` |
| `SENTRY_DSN` | Error reporting | empty disables |
| `SENTRY_ENVIRONMENT` | Sentry environment | `development` / `production` |
| `SENTRY_TRACES_SAMPLE_RATE` | Tracing sample | `0.1` |

`LLM_TEMPERATURE` is optional because reasoning models may ignore or reject it; use provider defaults unless an adapter explicitly supports it.

## 8.5 Gateway interface

```python
@dataclass
class ModelRequest:
    messages: list[BaseMessage]
    tools: list[BaseTool]
    effort: str
    temperature: float | None
    max_tokens: int
    stream: bool


@dataclass
class ModelResult:
    message: AIMessage
    provider: str
    model: str
    effort: str
    fallback_used: bool
    fallback_reason: str | None
    prompt_tokens: int
    cached_input_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal
    ttft_ms: int
    latency_ms: int


class ModelGateway:
    async def complete(self, request: ModelRequest, ctx: RunContext) -> ModelResult: ...
    async def stream(self, request: ModelRequest, ctx: RunContext) -> AsyncIterator[ModelChunk]: ...
```

The gateway returns provider, model, effort, and usage metadata. The caller records it on `agent_runs` and `messages`. Nodes never read provider env directly.

## 8.6 Failure taxonomy

| Failure | Retry primary? | Fallback? | Notes |
|---|---|---|---|
| 429 rate limit | Once, jittered | Yes | Most common capacity failure |
| 500 / 502 / 503 / 504 | Once | Yes | Provider or gateway error |
| Timeout / connection reset | Once | Yes | Use explicit TTFT and total timeouts |
| 402 / insufficient balance | No | Yes | Primary cannot serve; fallback keeps the demo alive |
| 401 / 403 invalid key | No | Yes | Configuration problem; Sentry alert |
| Model overloaded / capacity | Once | Yes | Provider-specific code or message |
| 400 invalid request | No | No | A bug in our request; surface and fix |
| Content refusal / safety | No | No | Do not evade safety with another provider; return a safe message |
| Malformed tool call | No | Yes | Validate arguments; never execute invalid tools |
| Both providers fail | — | — | 503, persist inbound, UI retry |

Fallback is a reliability mechanism, not a way to bypass a provider's safety refusal.

## 8.7 Retry and circuit breaker

```text
attempt primary
  if retryable and retries_left:
    sleep 250-750ms jitter
    attempt primary
  if still failing:
    record failure, report to Sentry
    attempt fallback
  if fallback fails:
    report both, raise ModelUnavailable
```

Circuit breaker, per process and provider:

- Open after 3 consecutive primary failures.
- While open, route directly to the fallback.
- After 60 seconds, allow one half-open probe.
- On success, close the circuit.
- The breaker is in-memory because the demo is single-instance; a scaled deployment would use Redis.

The breaker prevents a slow provider from consuming the full timeout on every turn during an incident.

## 8.8 Sentry

Initialize the SDK in the API lifespan:

```python
sentry_sdk.init(
    dsn=settings.sentry_dsn,
    environment=settings.sentry_environment,
    release=settings.app_version,
    traces_sample_rate=settings.sentry_traces_sample_rate,
    send_default_pii=False,
    before_send=redact_sentry_event,
)
```

When the primary fails and fallback is attempted, capture one event:

```python
sentry_sdk.capture_message(
    "llm.primary_failed_fallback_used",
    level="warning",
    tags={
        "llm.provider.primary": primary_provider,
        "llm.model.primary": primary_model,
        "llm.effort.primary": primary_effort,
        "llm.provider.fallback": fallback_provider,
        "llm.model.fallback": fallback_model,
        "llm.effort.fallback": fallback_effort,
        "llm.error_class": error_class,
    },
    extras={
        "conversation_id": ctx.conversation_id,
        "agent_run_id": ctx.agent_run_id,
        "retryable": True,
    },
)
```

Rules:

- Never send prompts, message bodies, tool arguments, tool results, API keys, or cookies.
- `before_send` scrubs known sensitive keys and truncates unexpected fields.
- Both-provider failure is an error with both error classes.
- Fallback rate and both-provider failure rate have alert rules in Sentry.
- Sentry is optional in local development; an empty DSN disables it without changing behavior.

## 8.9 Streaming fallback

- Fallback is allowed **before the first token**.
- The gateway requests the stream and waits for the first chunk. If the primary fails before that, it falls back transparently.
- If the primary fails **after** the first token, the gateway aborts the stream, reports to Sentry, and signals the caller to reset the partial message.
- The orchestrator retries the whole turn on the fallback and emits a `message.reset` event followed by a new `message.started`.
- The partial message is not persisted as a final assistant message.
- Provider stream shapes are normalized into one event schema; never splice two providers into one message.
- Side-effecting tools are idempotent, so a retried turn does not double-write a deal sheet or approval.

## 8.10 Idempotency and side effects

A model retry must not duplicate domain effects:

- The inbound message is persisted once, keyed by `client_message_id`.
- The agent run is unique per inbound message.
- Tool commands use idempotency keys derived from the run and tool call.
- A retried turn reloads the current deal sheet and does not replay already-applied writes.
- Closing is idempotent per agreement version; a retry cannot create two active agreements.

## 8.11 Telemetry

Record on `agent_runs`:

- Provider, model, and effort for the final answer.
- `fallback_used` and `fallback_reason`.
- Prompt, cached input, completion, and reasoning tokens.
- Estimated cost in USD.
- Time to first token and total latency in milliseconds.
- Error code if failed.

Log a structured event for each provider attempt at debug level, with no prompt content. Aggregate fallback counts in Sentry and in a simple admin metric.

## 8.12 Testing

1. Unit: primary succeeds, no fallback, provider metadata correct.
2. Unit: primary 429, fallback succeeds, one Sentry event, no prompt in event.
3. Unit: primary timeout, fallback succeeds.
4. Unit: primary 402, fallback succeeds.
5. Unit: both fail, `ModelUnavailable`, 503 problem response.
6. Unit: primary fails before first token, fallback streams transparently.
7. Unit: primary fails after first token, partial reset, fallback retry, no duplicate tool writes.
8. Contract: fallback supports tool calls and streaming with the same schema.
9. Contract: reasoning items or thought signatures survive multi-turn tool rounds.
10. Contract: effort mapping and cached/reasoning token usage are reported.
11. Chaos: circuit opens after three failures and routes directly to fallback.
12. Security: keys and prompts never appear in Sentry payloads or logs.

## 8.13 Risks and mitigations

| Risk | Mitigation |
|---|---|
| Fallback tool-calling differs from primary | Contract tests; validate arguments; degrade the draft node if needed |
| Provider outage affects both | Independent providers; 503 + retry; no silent close |
| Data residency and privacy | Synthetic demo data; paid tiers; document DPAs/region work for production |
| Cost spikes | Token caps, rate limits, per-run cost tracking |
| Fallback quality is lower or slower | Persona evals on both models; alert on fallback rate; the creator never sees an unauthorized close |
| High-effort latency | Thinking indicator; medium/high are config-only latency options |
| Two SDKs drift | Shared gateway interface and contract tests |
| Sentry leaks content | Explicit redaction, metadata-only events, test the scrubber |

## 8.14 Open items

- Fallback effort: `xhigh` (54 index, 45.9s TTFT) or `high` (51 index, 17.6s) for live latency.
- Whether the OpenAI adapter uses the Responses API or Chat Completions in the first implementation.
- Whether routine turns should route to `medium` effort.
- Whether the UI should show a subtle "backup model" indicator in development only.
- Whether to keep the circuit breaker in memory or move it to Postgres/Redis.
- Exact TTFT and total timeout budgets after a load test.
