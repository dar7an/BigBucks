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
- **Headers**: CSP (`default-src 'self'`), `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS when secure cookies
  are enabled, and `Cache-Control: no-store` on API responses.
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

- The supported trading universe is USD-listed equities and ETFs only. Instruments with missing, non-USD, index, crypto, FX, mutual-fund, or other unsupported type metadata are rejected; cash and ledger amounts remain integer US cents.
- Quotes expose `latency`, `time_basis`, venue/provider `as_of`, and server `fetched_at`. `latency` is `unknown` unless the provider response/proven entitlement establishes more; fixture data is `synthetic`; Alpha Vantage is end-of-day/session-close development data.
- Order submission requires `reviewed_price_cents` and `reviewed_as_of` copied unchanged from the reviewed quote. If the fresh authoritative quote differs, the API returns 409 with `code: quote_changed` and does not fill. Exact idempotency-key replays still return the original fill.
- Paper execution is immediate at the reviewed reference price/time. Real spread, liquidity, slippage, commissions, and taxes are not modeled.
- Registration, search, market-detail reads, orders, password reset, and exports use database-backed fixed-window rate limits with JSON 429 and `Retry-After`. These reduce simple abuse and vendor cost; they do not stop distributed abuse or determined account creation. Public deployments still need edge/WAF controls, email verification, and operator monitoring.
- Search results are cached in the database for `SEARCH_TTL_SECONDS` (default 300) so all workers share vendor-cost protection.
- Exports are limited to `EXPORT_MAX_ENTRIES` (default 10,000), rate limited, and CSV output is streamed. Larger exports require an operator-assisted offline export.
- Password reset links put the token in the URL fragment (`/reset-password#token=...`), which browsers do not send in the HTTP request. Reset mail delivery is explicitly best-effort: the request is accepted before background delivery, SMTP failure does not create a durable retry, and operators must monitor mail logs. Query strings are omitted from the production access log format.
- Corporate actions are not fully adjusted. A conservative split/reverse-split-like discontinuity detector flags instruments from raw daily bars; positions opened on or before the detected event are frozen and hidden from current valuation rather than silently misvalued. This can miss corporate actions or produce false positives, and it does not calculate cash-in-lieu, fractional-share rounding, mergers, dividends, or symbol changes.
- Hashed files under `/static/app/assets/` are served with `Cache-Control: public, max-age=31536000, immutable`; `index.html` remains `no-cache` and APIs `no-store`.
