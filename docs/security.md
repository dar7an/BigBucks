# Security

- **Identity**: email + password (10–256 chars), hashed with Werkzeug's default
  scrypt. No seeded or demo accounts exist in any environment. Email input is
  length-limited and rejects control characters.
- **Sessions**: login issues a random 256-bit token stored in the signed,
  HTTP-only, `SameSite=Lax` Flask cookie; only its SHA-256 is stored in
  `user_sessions`. Login, registration, and logout rotate the cookie session.
  Logout deletes the row. Expired rows are rejected even if the signed cookie
  itself has not expired. Password change revokes every other session; password
  reset and account deletion revoke all. Sessions expire after
  `SESSION_LIFETIME_DAYS`. Cookies are `Secure` in production.
- **CSRF**: Flask-WTF on every state-changing request; the SPA sends
  `X-CSRFToken` from `/api/v2/auth/me` or a rotated login/register/logout
  response.
- **Throttling**: 5 failed logins per email+IP within 15 minutes lock that pair
  for 15 minutes. Registration, search, market-detail reads, orders, exports,
  and password reset use atomic database-backed fixed-window limits with JSON
  429 and `Retry-After`; reset limits separately cover victim email+IP, victim
  email across IPs, and source IP. Email-derived throttle keys are keyed HMACs,
  not plaintext emails. Login does a password-hash check even for unknown
  emails to blunt timing enumeration. Throttles live in the database, so they
  hold across workers; rows are locked while counters are updated.
- **Password reset**: single-use 256-bit tokens, stored hashed, expire after
  `PASSWORD_RESET_TTL_MINUTES`. Creating a new token invalidates prior unused
  tokens, and consumption locks the token row so concurrent use succeeds only
  once. Request responses never reveal whether an email exists. Reset mail is
  sent outside the request path so SMTP latency cannot enumerate accounts.
  Links are only emailed over SMTP; the console backend is refused in
  production. Production may explicitly use `MAIL_BACKEND=disabled`, in which
  case password reset is unavailable rather than silently insecure.
- **Headers**: enforced CSP with a per-request nonce for the Vite shell,
  `'strict-dynamic'`/`'report-sample'` scripts, `object-src 'none'`,
  `base-uri 'none'`, `frame-ancestors 'none'`, `form-action 'self'`,
  `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`,
  HSTS when secure cookies are enabled, and `Cache-Control: no-store` on API
  responses. Style elements are limited to same-origin/nonced CSS; only style
  attributes retain `'unsafe-inline'` because ui-sdk/React use dynamic inline
  presentation attributes. Hash-versioned static assets remain immutable.
- **CSP reporting**: `Reporting-Endpoints` points at
  `POST /api/v2/security-reports`. Browser reports are CSRF-exempt because they
  cannot carry the session token, and the endpoint logs only report counts and
  types—never document URLs, blocked URLs, samples, or raw payloads.
- **Trusted Types rollout**: `require-trusted-types-for 'script'` is currently
  deployed only in `Content-Security-Policy-Report-Only`, with policy creation
  restricted by `trusted-types 'none'`. It is not enforced yet: the installed
  React DOM 19.3.1 production client still contains raw `innerHTML` writes in
  framework paths, and the installed ui-sdk beta contains raw `innerHTML` use in
  its unused token-input implementation. BigBucks has no application-owned
  dangerous sink use, but enforcement before clean real-traffic report evidence
  could break framework paths. Promote to the enforced CSP only after runtime
  reports are clean across representative production traffic and the dependency
  paths are verified or avoided.

Runtime verification on Chromium 156 (2026-12-03): the enforced nonce CSP
loaded the sign-in shell, authenticated markets combobox, and AAPL market detail
without browser security violations; ui-sdk's popup CSS was a `<style>` element
carrying the same per-request nonce as the module script. A deliberate
`innerHTML` probe did not throw, and Chromium logged exactly: “This document
requires 'TrustedHTML' assignment. The policy is report-only, so the violation
has been logged but no further action has been taken.” That proves the
report-only trial is active; a clean synthetic smoke test alone remains
insufficient evidence for enforcement. Chromium did not deliver the queued
report to the local plain-HTTP endpoint during a 75-second run, so this local
run did not prove browser-to-endpoint delivery. Direct
`application/reports+json` POSTs to the endpoint are covered by backend tests,
and browser delivery must be rechecked on the HTTPS deployment.

- **Ledger integrity**: integer arithmetic only; a database trigger rejects
  updates to `ledger_entries`; per-user row locks serialize orders; order cash
  rounding is conservative (buy ceil, sell floor); idempotency keys are unique
  per user. Units of work fail fast if asked to commit unrelated pending ORM
  state instead of masking transaction-boundary bugs.
- **Market-data boundaries**: provider outputs are validated before caching;
  orders require fresh quotes; development providers are refused in production.
  Provider network errors are logged without secrets or response bodies.
- **CSV export**: cells beginning with `= + - @` are prefixed to prevent
  spreadsheet formula injection.
- **Config**: production refuses weak secrets, SQLite or any non-Postgres
  database, development market-data providers, insecure cookies, console mail,
  and non-HTTPS password-reset links.
- **Logging**: application logs include operational errors and provider failure
  categories, not API keys, passwords, session tokens, reset tokens, or email
  bodies. SQLAlchemy is configured with hidden statement parameters. The explicit
  development-only console mail backend is the exception: it prints the full
  unsent email, including the reset link, so local password reset remains usable.

## Hardened market-data/order semantics

The authoritative provider, quote-binding, execution-model, rate-limit, export,
password-reset transport, corporate-action safeguard, and cache semantics are in
[Market data and order integrity](market-data-integrity.md).
