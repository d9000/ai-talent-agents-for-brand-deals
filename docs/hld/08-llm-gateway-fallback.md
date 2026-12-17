# 08 — LLM Gateway and Model Fallback

**Status:** Implemented · revised for DeepSeek · 2026-12-06

---

**Implementation status:** the DeepSeek adapter, jittered retry/fallback wrapper, first-token and total timeouts, per-process circuit breakers, partial-stream reset and fallback retry, background agent worker, private approval resume, conversation event bus, and idempotency replay are implemented. Fallback failures are reported as metadata-only Sentry events.

## 8.1 Summary

All model calls go through one gateway. **DeepSeek Chat** (`deepseek-chat`) is the primary model. If it fails for a retryable reason, the gateway reports the failure to Sentry and retries the same request on **DeepSeek Reasoner** (`deepseek-reasoner`) through the same DeepSeek API and key.

This keeps model choice out of the deterministic graph and tools. A node asks the gateway for a completion or a stream; it never imports a provider SDK.

## 8.2 Model selection

| Role | Provider | Model | Why |
|---|---|---|---|
| Primary | DeepSeek | `deepseek-chat` | Fast, low-cost conversational model for extraction, classification support, and negotiation drafts |
| Fallback | DeepSeek | `deepseek-reasoner` | Slower reasoning model on the same account/key; independent model path when Chat is unavailable or overloaded |

```text
DEEPSEEK_API_KEY=...
DEEPSEEK_BASE_URL=https://api.deepseek.com
LLM_PRIMARY_PROVIDER=deepseek
LLM_PRIMARY_MODEL=deepseek-chat
LLM_PRIMARY_EFFORT=high
LLM_FALLBACK_PROVIDER=deepseek
LLM_FALLBACK_MODEL=deepseek-reasoner
LLM_FALLBACK_EFFORT=xhigh
LLM_FALLBACK_ENABLED=true
```

The key is server-side only. The browser never receives it. Model IDs, prices, timeouts, and retry policy are configuration.

## 8.3 Compatibility

DeepSeek exposes an OpenAI-compatible Chat Completions endpoint. The adapter uses `httpx` directly against `POST {DEEPSEEK_BASE_URL}/chat/completions`:

- non-streaming completion for structured term extraction and instruction parsing;
- SSE streaming for the brand-facing draft, with `stream_options.include_usage` when enabled;
- usage accounting: `prompt_tokens`, `prompt_cache_hit_tokens`, completion tokens, and reasoning tokens when reported;
- provider errors normalize HTTP 4xx/5xx, transport failures, and in-stream error payloads into `ProviderError` with `retryable`/`should_fallback` semantics.

DeepSeek Reasoner may emit `reasoning_content`; the adapter persists only final `content` as brand-facing text and records reasoning token usage separately.

## 8.4 Configuration and cost

| Variable | Purpose | Default |
|---|---|---|
| `DEEPSEEK_API_KEY` | Server-side key | required |
| `DEEPSEEK_BASE_URL` | API base | `https://api.deepseek.com` |
| `LLM_PRIMARY_PROVIDER` / `MODEL` / `EFFORT` | Primary selection | `deepseek` / `deepseek-chat` / `high` |
| `LLM_FALLBACK_PROVIDER` / `MODEL` / `EFFORT` | Fallback selection | `deepseek` / `deepseek-reasoner` / `xhigh` |
| `LLM_FALLBACK_ENABLED` | Disable fallback in tests | `true` |
| `LLM_MAX_OUTPUT_TOKENS` | Per-call cap | `8192` |
| `LLM_PRIMARY_TIMEOUT_SECONDS` / `LLM_FALLBACK_TIMEOUT_SECONDS` | Total timeout | `120` |
| `LLM_PRIMARY_TTFT_TIMEOUT_SECONDS` / `LLM_FALLBACK_TTFT_TIMEOUT_SECONDS` | First-token timeout | `30` / `60` |
| `LLM_PRIMARY_RETRIES` | Retries before fallback | `1` |
| `LLM_*_INPUT_PRICE`, `LLM_*_CACHED_INPUT_PRICE`, `LLM_*_OUTPUT_PRICE` | USD per 1M tokens | see `.env.example` |
| `LLM_CIRCUIT_FAILURES` / `LLM_CIRCUIT_COOLDOWN_SECONDS` | Circuit breaker | `3` / `60` |

Prices in `.env.example` are a snapshot for cost accounting, not billing truth; verify them against DeepSeek's current pricing page before production use.

## 8.5 Retry and fallback

Fallback happens only on retryable failures: 408, 409, 429, 5xx, timeouts, connection errors, and insufficient balance/quota. Invalid HTTP requests and content refusals do not fall back. One jittered retry runs before fallback. A circuit breaker opens after 3 consecutive primary failures for 60 seconds.

Streaming semantics:

- fallback before the first token is transparent;
- a mid-stream failure aborts the partial message, publishes `message.reset`, and retries the turn on the fallback;
- if both models fail, the run is marked failed, the brand message stays persisted, and the deal is not mutated; the API returns a retryable `MODEL_UNAVAILABLE`.

Each agent run records provider, model, effort, fallback flag, fallback reason, token usage, cost, TTFT, and latency. Sentry receives metadata only: no prompts, messages, private creator notes, or API keys.

## 8.6 Graph-level safeguards

Model calls are wrapped by deterministic guards:

- acceptance, negation, impersonation, recap detection, and quote-total matching live in `app/agent/intent_rules.py`, not in the prompt;
- structured term extraction has lenient coercion for model output shape (numeric prices, null lists, day strings);
- creator instructions are parsed with a dedicated instruction prompt and merged into the approval's canonical terms;
- pending approvals produce a deterministic “checking with the creator” reply without calling the model, so the agent cannot accidentally commit while waiting;
- closing uses deterministic rules, the current quoted terms, and the approval hash, never model judgment.
