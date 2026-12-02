# Architecture

A single Flask process (modular monolith) serves the JSON API and the built
React SPA. Storage is SQLAlchemy 2.x over Postgres (required in production) or
SQLite (development/tests), with schema changes managed by Alembic
(`bigbucks/migrations`).

## Modules

| Module | Responsibility |
|---|---|
| `bigbucks/__init__.py` | App factory, fail-closed config validation, `/healthz`, `/readyz`, SPA shell, error JSON, security headers |
| `config.py` | Environment settings, database URL normalization, provider classification |
| `db.py` | Engine/session per request, SQLite pragmas (`BEGIN IMMEDIATE`, WAL, FKs), Alembic commands |
| `models.py` | Tables and constraints |
| `money.py` | Integer cents and micro-share arithmetic, quantity parsing |
| `auth.py` | Password hashing, server-side sessions, throttling, reset tokens |
| `ledger.py` | Order execution, positions, portfolio valuation, history replay |
| `market/` | `MarketDataProvider` interface, `twelvedata`, `alphavantage`, `yahoo_dev`, `fixture` adapters, validated cache service |
| `api/` | `/api/v2` routes |
| `mailer.py` | SMTP (or development console) email; production reset mail is delivered outside the request |

## Schema

- `users`: email (unique, lower-cased), password hash, display name, `cash_cents`, `starting_cash_cents`, `portfolio_epoch`.
- `user_sessions`: SHA-256 of the random session token, expiry. Deleting rows revokes sessions.
- `ledger_entries`: append-only (`deposit`, `buy`, `sell`, `adjustment`) with `cash_delta_cents`, `cash_after_cents`, `quantity_micros`, `price_cents`, `cost_basis_delta_cents`, `realized_pnl_cents`, order mode, quote source/as-of, and `epoch`. Unique `(user_id, idempotency_key)`. A database trigger rejects `UPDATE` (SQLite and Postgres); rows are deleted only by account deletion cascade.
- `positions`: `(user_id, ticker)` with `quantity_micros > 0` and `cost_cents ≥ 0`.
- `instruments`, `price_bars` (`(ticker, date)`), `quote_cache`: market-data metadata and caches.
- `password_reset_tokens`: SHA-256 token hash, expiry, `used_at`.
- `rate_limits`: login and reset throttling counters.

## Ledger

Money is integer cents; quantity is integer micro-shares. An order:

1. Validates input and checks the idempotency key. A replay returns the original fill; a conflicting body returns 409.
2. Fetches a quote cached within `QUOTE_TTL_SECONDS`. Provider failure rejects the order rather than filling at stale cache data.
3. In one transaction, locks the user row (`SELECT … FOR UPDATE`; SQLite uses `BEGIN IMMEDIATE`), re-checks the idempotency key, updates cash, creates/updates/deletes the position, and appends the ledger entry. A concurrent unique-key collision is resolved by loading the winning row and applying the same replay/conflict rules.

Units of work that commit shared request state (`place_order`, portfolio reset, session/reset helpers, market-cache writes) first reject sessions containing unrelated uncommitted ORM work. They fail fast instead of accidentally committing or rolling back another caller's transaction.

Order cash arithmetic is conservative:

- buys charge `ceil(quantity_micros × price_cents / 1,000,000)` cents;
- sells credit `floor(quantity_micros × price_cents / 1,000,000)` cents;
- displayed position/market value rounds half-up.

Dollar orders use `floor(amount × 1,000,000 / price)` micro-shares so the fill
never exceeds the amount. Sells release cost basis proportionally
(`round_half_up(cost × sold / held)`; selling everything releases all of it),
and realized P&L is proceeds minus released basis. Average cost is
`cost_cents / quantity`, rounded half-up for display.

Resetting a portfolio increments `portfolio_epoch`, clears positions, and writes
a new deposit. Earlier entries remain for full account export, while activity
and history use only the current epoch.

## Market data and history

Provider outputs are validated before caching: symbols must match the request,
prices must be positive and within signed 64-bit integer range, timestamps must
be timezone-aware, duplicate/out-of-range bars are rejected, and metadata is
bounded to the schema. Quote/bar cache writes use backend-native upserts. Cache
reads are completed and the clean transaction is ended before provider network
I/O, so slow vendors do not hold database transactions open.

`/portfolio/history` replays the current epoch's ledger over cached daily
closes on SPY's trading calendar. Holdings are valued at each day's close
(falling back to the fill price before any bar is known). SPY closes are scaled
to the first point's equity for comparison. Days use UTC dates.

BigBucks does not model corporate actions on user positions. Providers are
therefore configured to store raw/as-traded closes in both `close_cents` and
the legacy `adj_close_cents` database field. This keeps provider semantics
consistent with the app's unadjusted quantities, but splits, reverse splits,
and dividends remain unsupported rather than silently corrected.

## Operations

`AUTO_MIGRATE` defaults on outside production and off in production. Operators
run `flask --app bigbucks db upgrade` during deployment; `/readyz` fails until the database is
reachable and at the head revision. Gunicorn access logs plus application
logging provide basic request/error/provider diagnostics. Secret values are
never logged by application code.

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
