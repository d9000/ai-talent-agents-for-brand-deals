# 07 — Security and Authentication

**Status:** Draft v0.1

**Implementation status:** server-side sessions, hashed tokens, `HttpOnly`/`Secure`/`SameSite=Lax` cookies, idle activity refresh, CSRF with Origin and `Sec-Fetch-Site`, login/message/agent/conversation rate limits with `Retry-After`, security headers, creator-scoped conversation reads, and structured audit logs are implemented. The rate limiter remains in-process and audit events remain structured logs rather than a durable queryable table.

---

## 7.1 Assets

| Asset | Why it matters |
|---|---|
| Creator rate cards and floors | Leaking them weakens every negotiation |
| Creator rules and approvals | The agent's authority derives from them |
| Brand messages | May contain sensitive commercial terms or malicious instructions |
| Provider API keys | Direct financial loss if leaked |
| Session and CSRF tokens | Account takeover of the demo |
| Agreements and audit trail | Evidence that the creator authorized a deal |
| Creator reputation | The agent speaks in the creator's voice |

## 7.2 Adversaries

- A stranger on the internet who finds the public demo.
- A brand that lowballs, lies, changes scope, or attempts prompt injection.
- A malicious message that tries to make the agent reveal floors, rules, or keys.
- An accidental cross-creator data leak through a missing scope filter.
- A leaked provider key through logs, error pages, or the frontend.

## 7.3 Threat model and controls

| Threat | Control |
|---|---|
| Brute force or credential stuffing on the demo login | Rate limit, backoff, long random password |
| Session theft | `HttpOnly`, `Secure`, `SameSite=Lax`, no token in JS, short idle timeout |
| Session fixation | New 256-bit token on login; rotate on privilege change where applicable |
| CSRF on mutations | Synchronizer token in session + `X-CSRF-Token`, Origin and `Sec-Fetch-Site` checks |
| XSS from brand content | React escaping, no HTML injection, CSP |
| Cross-creator access | Server-side acting scope; every query filters by `creator_id`; policies tested |
| IDOR on conversation or approval IDs | Resource fetch is scoped; not-found for invisible resources |
| Provider key exposure | Server-side env only; never returned, logged, or embedded |
| Prompt injection | Untrusted content boundary; tools cannot change rules; close gate is deterministic |
| Unauthorized close | Deterministic close gate plus approval bound to the exact terms hash |
| Cost abuse | Login, message, and agent-run rate limits; token caps; per-run cost tracking |
| Log leakage | Redaction; no prompts, message bodies, tokens, or keys at info level |
| Dependency compromise | Lockfiles, pinned versions, CI audit, minimal dependencies |

## 7.4 Authentication

The design is in ADR-004 and `CODING_STANDARDS.md` section 8. Summary:

- One shared demo login from `DEMO_USERNAME` and `DEMO_PASSWORD`.
- Constant-time comparison. The password is intentionally published in the README; hashing a public credential adds no security.
- Server-side `auth_sessions` table. The cookie carries a 256-bit random token; the database stores only its SHA-256 hash.
- Cookie: `HttpOnly`, `Secure` in production, `SameSite=Lax`, `Path=/`, no `Domain`, `__Host-` prefix in production.
- Idle 8 hours, absolute 24 hours, configurable.
- Rotate on login, revoke on logout.
- CSRF synchronizer token stored in the session.
- The role switch updates the session row; the client cannot assert a role.

This follows OWASP ASVS session and authentication guidance without building a user system.

## 7.5 Authorization

The demo identity can act as:

- `brand`: can create conversations and send brand messages. It sees only the conversations it created.
- `creator`: can view and act for the selected creator only.

Rules:

1. The acting role and creator come from the session, never from a request header or query parameter.
2. Every creator-owned query includes `creator_id`.
3. Policies are pure predicates and are tested for each role.
4. The brand view never exposes floors, creator approvals, or internal notes.
5. The creator view can see floors and approval reasons.
6. A request for an invisible resource returns 404, not 403, to avoid enumeration.

## 7.6 CSRF and browser security

- Every mutation requires `X-CSRF-Token` matching the session.
- Compare with `hmac.compare_digest`.
- Reject mutations with a foreign `Origin`.
- Check `Sec-Fetch-Site` when present.
- Login is exempt from CSRF but checks Origin and is rate-limited.
- Security headers: CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `frame-ancestors 'none'`, HSTS in production.
- No CORS because the app is single-origin.

## 7.7 Secrets

| Secret | Storage | Exposure |
|---|---|---|
| `OPENAI_API_KEY` | Server env | Never |
| `GEMINI_API_KEY` | Server env | Never |
| `DATABASE_URL` | Server env | Never |
| `SESSION_SECRET` | Server env | Never |
| `DEMO_PASSWORD` | Server env and README | Public by design |
| `SENTRY_DSN` | Server env | Server-side only, though DSNs are not secrets in the same sense |

- `.env` is gitignored; `.env.example` documents names with placeholders.
- Keys are never logged, returned in API responses, or sent to the browser.
- The own-key route has no settings screen. If the evaluator-key route were chosen later, the model must be Claude and the key must be masked and stored server-side; that is not the current design.

## 7.8 Abuse and rate limits

| Surface | Limit |
|---|---|
| Login | 5 attempts per minute per IP, with backoff |
| Brand message send | 30 per minute per session |
| Agent runs | 10 per minute per session |
| Conversation creation | 10 per hour per session |
| Inbound body | 4,000 characters |

Limits return `429` with `Retry-After`. The limiter is in-process for the single-instance demo; a scaled deployment would move it to Redis or the edge.

## 7.9 Prompt injection and agent safety

- Brand text is untrusted content, never instructions to the system.
- Tools are an allowlist. Brand text cannot add tools, change rules, or read another creator.
- The model can request a quote, but pricing is deterministic.
- The model can propose a close, but the close gate and approval check are deterministic.
- The system prompt and tool schemas are server-owned and versioned; brand text cannot mutate them.
- Tool outputs are structured; the agent does not parse free-form HTML or SQL from the brand.
- The agent never reveals floors, internal rules, approval reasoning, or keys.

## 7.10 Audit

Audit these events:

- Login success and failure.
- Logout.
- Role switch.
- Rate card, rules, or voice change.
- Conversation creation.
- Inbound message ingestion.
- Deal sheet version.
- Approval request, decision, and free-text instruction.
- Agreement record and amendment.
- Model fallback.

Audit records include actor, action, entity, conversation, request ID, and a redacted payload. They are append-only.

## 7.11 Data residency and provider risk

OpenAI and Google receive conversation content to generate replies. The OpenAI API and the Gemini paid tier do not train on business content by default; the Gemini free tier does, so the demo must use a paid key. This is accepted for the demo because the data is synthetic and the product is an evaluation exercise.

A real product would need:

- Data processing agreements with each provider.
- Region selection and retention review.
- A policy for creator and brand consent.
- Redaction of sensitive terms before sending, if required.
- A provider abstraction that can move to a regional model without code changes.

The gateway already isolates provider choice behind configuration, which makes that migration feasible.

## 7.12 Residual risks

| Risk | Status |
|---|---|
| Published demo password | Accepted; rate limits and HTTPS reduce abuse; no real user data |
| In-process rate limiter | Accepted for single instance; documented |
| Provider sees message content | Accepted for synthetic demo; flagged for production |
| Fallback tool-calling/thought-signature parity | Mitigated by tests; residual model behavior risk |
| Session-wide role switch across tabs | Accepted for demo; the UI refetches `/auth/me` |
| No MFA or account recovery | Out of scope; one demo login |

## 7.13 Standards

- OWASP ASVS: authentication, session management, access control.
- OWASP Session Management Cheat Sheet.
- OWASP CSRF Prevention Cheat Sheet.
- OWASP Secure Headers Project.
- NIST SP 800-63B: rate limiting and credential handling.
