# API v2

JSON lives under `/api/v2`. Money is integer **cents** in `*_cents` fields.
Quantities are decimal strings (`quantity`, up to 6 places) plus integer
**micro-shares** (`quantity_micros`; 1 share = 1,000,000). Timestamps are ISO
8601 strings. Error responses are:

```json
{"error": "human-readable message", "code": "machine_readable_code"}
```

Authentication uses an HTTP-only session cookie. Every state-changing request
must send `X-CSRFToken`; obtain or refresh the token from `GET /auth/me` or
from the login/register/logout response. Login, register, and logout rotate the
session.

A `user` object is exactly:

```json
{
  "id": 1,
  "email": "ada@example.com",
  "display_name": "Ada",
  "starting_cash_cents": 10000000,
  "created_at": "2026-01-01T00:00:00+00:00"
}
```

## Auth

| Method | Path | Body | Success response |
|---|---|---|---|
| GET | `/auth/me` | — | 200 `{user, csrf_token, password_reset_available}`; `user` is `null` when signed out |
| POST | `/auth/register` | `{email, password, display_name?, starting_cash_cents?}` | 201 `{user, csrf_token}` |
| POST | `/auth/login` | `{email, password}` | 200 `{user, csrf_token}` |
| POST | `/auth/logout` | — | 200 `{ok: true, csrf_token}` |
| POST | `/auth/password-reset` | `{email}` | 202 `{ok: true}` for every well-formed email |
| POST | `/auth/password-reset/confirm` | `{token, password}` | 200 `{ok: true}` |

Auth rules:

- Passwords are 10–256 characters. Display names are at most 80 characters and
  may not contain control characters.
- `starting_cash_cents` is an integer from $1,000 through $10,000,000 and
  defaults to `DEFAULT_STARTING_CASH_CENTS`. Registration creates the initial
  deposit ledger entry.
- Duplicate registration or email change returns 409 `email_taken`.
- Login returns 401 `invalid_credentials` for unknown emails and wrong passwords.
  Five failed attempts for one email+IP pair within 15 minutes lock that pair
  for 15 minutes; while locked it returns 429 `too_many_attempts`.
- Password-reset responses do not reveal whether the email exists or whether
  the reset request was rate-limited. The endpoint returns 503
  `reset_unavailable` when mail is disabled. Reset tokens are single-use,
  expire after `PASSWORD_RESET_TTL_MINUTES`, and revoke all sessions. Invalid
  or expired tokens return 400 `invalid_token`.

## Portfolio and markets

These routes require a signed-in user; otherwise they return 401
`unauthenticated`.

### `GET /portfolio`

Returns:

```json
{
  "cash_cents": 0,
  "invested_cents": 0,
  "cost_basis_cents": 0,
  "equity_cents": 0,
  "starting_cash_cents": 10000000,
  "total_pnl_cents": 0,
  "total_pnl_pct": 0.0,
  "unrealized_pnl_cents": 0,
  "day_pnl_cents": 0,
  "positions": [],
  "stale": false
}
```

Each portfolio position has:

```json
{
  "ticker": "AAPL",
  "name": "AAPL Inc.",
  "quantity": "1.5",
  "quantity_micros": 1500000,
  "price_cents": 15000,
  "previous_close_cents": 14800,
  "market_value_cents": 22500,
  "cost_cents": 22500,
  "avg_cost_cents": 15000,
  "unrealized_pnl_cents": 0,
  "day_pnl_cents": 0,
  "weight_pct": 100.0,
  "price_as_of": "2026-01-02T21:00:00+00:00",
  "price_source": "twelvedata",
  "stale": false
}
```

When a quote is unavailable, price fields are `null`, market value falls back
to cost, unrealized P&L is `null`, day P&L is 0, and `stale` is true.

### `GET /portfolio/history?range=1m|3m|1y|all`

Default range is `3m`. Returns:

```json
{
  "range": "3m",
  "benchmark": "SPY",
  "points": [{"date": "2026-01-02", "equity_cents": 10000000, "benchmark_cents": 10000000}],
  "start_equity_cents": 10000000,
  "end_equity_cents": 10000000,
  "return_pct": 0.0,
  "benchmark_return_pct": 0.0,
  "stale": false,
  "method": "ledger replay over end-of-day closes"
}
```

`benchmark_cents` scales SPY closes to the first point's equity. It and
`benchmark_return_pct` are `null` if benchmark data is unavailable. History is
reconstructed only from the current portfolio epoch.

### `GET /search?q=...`

`q` must be 1–50 characters. Returns 200:

```json
{
  "query": "aa",
  "results": [
    {
      "symbol": "AAPL",
      "name": "AAPL Inc.",
      "exchange": "NASDAQ",
      "type": "Common Stock",
      "currency": "USD",
      "sector": "Technology",
      "industry": "Consumer Electronics"
    }
  ]
}
```

Fields unavailable from the provider are `null`.

### `GET /markets/<ticker>?range=1m|3m|1y|5y`

Default range is `1y`. Returns:

```json
{
  "instrument": {
    "ticker": "AAPL",
    "name": "AAPL Inc.",
    "exchange": "NASDAQ",
    "type": "Common Stock",
    "currency": "USD",
    "sector": "Technology",
    "industry": "Consumer Electronics"
  },
  "quote": {
    "ticker": "AAPL",
    "price_cents": 15000,
    "previous_close_cents": 14800,
    "change_cents": 200,
    "change_pct": 1.3514,
    "currency": "USD",
    "market_state": "open",
    "source": "twelvedata",
    "as_of": "2026-01-02T20:59:00+00:00",
    "fetched_at": "2026-01-02T20:59:05+00:00",
    "latency": "unknown",
    "time_basis": "provider_timestamp",
    "stale": false
  },
  "series": {
    "range": "1y",
    "points": [{"date": "2026-01-02", "close_cents": 15000}],
    "stale": false
  },
  "position": null,
  "cash_cents": 10000000
}
```

`market_state` is one of `open`, `pre`, `post`, `closed`, or `unknown`. If a
position exists, `position` has the same fields as a portfolio position except
`weight_pct`. Read endpoints may use expired cache data with `stale: true`;
they return 503 `market_data_unavailable` when no usable data exists. Unknown
symbols return 404 `unknown_symbol`; malformed tickers return 400
`invalid_symbol`.

## Orders

`POST /orders` requires a signed-in user and body:

```json
{
  "ticker": "AAPL",
  "side": "buy",
  "mode": "shares",
  "quantity": "1.5",
  "idempotency_key": "client-generated-key",
  "reviewed_price_cents": 15000,
  "reviewed_as_of": "2026-01-02T20:59:00+00:00"
}
```

or, for dollar orders:

```json
{
  "ticker": "AAPL",
  "side": "buy",
  "mode": "dollars",
  "amount_cents": 10000,
  "idempotency_key": "client-generated-key",
  "reviewed_price_cents": 15000,
  "reviewed_as_of": "2026-01-02T20:59:00+00:00"
}
```

Rules:

- `side` is `buy` or `sell`; `mode` is `shares` or `dollars`.
- Share quantities are positive, at most 6 decimal places, and at most
  1,000,000 shares.
- Dollar amounts are positive integer cents, at most $10,000,000. The fill uses
  the largest micro-share quantity whose exact value does not exceed the amount.
- `idempotency_key` is 8–64 characters matching `[A-Za-z0-9_.:-]` and is unique
  per user.
- `reviewed_price_cents` and `reviewed_as_of` must be copied unchanged from the
  quote shown in the review step. If the fresh authoritative quote differs,
  the order is not filled and the response is 409 `quote_changed` with the
  current quote.
- Reusing a key with the same order body returns the original fill with 200 and
  `replayed: true`, without fetching another quote. Reusing it with a different
  body returns 409 `idempotency_conflict`.

Success returns 201 for a new fill or 200 for a replay:

```json
{
  "order": {
    "id": 2,
    "kind": "buy",
    "ticker": "AAPL",
    "name": null,
    "quantity": "1.5",
    "quantity_micros": 1500000,
    "price_cents": 15000,
    "amount_cents": 22500,
    "cash_delta_cents": -22500,
    "cash_after_cents": 9977500,
    "realized_pnl_cents": null,
    "order_mode": "shares",
    "requested_amount_cents": null,
    "quote_source": "twelvedata",
    "quote_as_of": "2026-01-02T20:59:00+00:00",
    "created_at": "2026-01-02T20:59:05+00:00"
  },
  "replayed": false,
  "fill_policy": "Immediate paper fill at the reviewed reference price and time when that quote remains authoritative; spread, liquidity, slippage, commissions, and taxes are not modeled."
}
```

Orders require a quote fetched within `QUOTE_TTL_SECONDS` and within the
configured maximum venue-time age (`ORDER_QUOTE_MAX_OPEN_AGE_SECONDS` while the
market may be open or unknown, or `ORDER_QUOTE_MAX_CLOSED_AGE_SECONDS` for
session-close/end-of-day/synthetic data). If unavailable they return 503
`market_data_unavailable` and do not fill. Other failures include 400
`invalid_quantity`, `invalid_amount`, `invalid_order`, or
`invalid_reviewed_quote`; 404 `unknown_symbol`; 409 `quote_changed`; 422
`unsupported_instrument`, `insufficient_cash`, or `insufficient_shares`; and
429 `rate_limited` with `Retry-After`.

## Activity and account

These routes require a signed-in user.

| Method | Path | Body/query | Success response |
|---|---|---|---|
| GET | `/activity?page=N&type=all|buy|sell|deposit` | invalid or missing page becomes 1; type is server-side filtered | 200 `{entries, page, page_size: 50, total, has_next, has_previous}` |
| GET | `/activity/export.csv` | — | CSV attachment of current-epoch ledger rows |
| PATCH | `/account` | `{display_name}` | 200 `{user}` |
| POST | `/account/email` | `{current_password, email}` | 200 `{user}` |
| POST | `/account/password` | `{current_password, new_password}` | 200 `{ok: true}`; revokes other sessions |
| POST | `/account/reset` | `{confirm: true, starting_cash_cents?}` | 200 `{user, portfolio}` |
| GET | `/account/export` | — | JSON attachment `{user, cash_cents, portfolio_epoch, positions, ledger}` |
| DELETE | `/account` | `{current_password}` | 200 `{ok: true}` after deleting the account |

Activity `entries` use the same object shape as an order, except that cached instrument
names are populated when available. They are newest-first and only include the current
portfolio epoch. CSV columns are `id`, `created_at`,
`kind`, `ticker`, `quantity`, `price`, `amount`, `cash_after`, `realized_pnl`,
`order_mode`, `quote_source`, and `quote_as_of`; money columns are decimal
dollars and `amount` is signed like `cash_delta_cents`.

Account reset requires the literal JSON boolean `true` for `confirm`. It
increments `portfolio_epoch`, deletes current positions, sets cash to zero, and
creates a new deposit. Old ledger rows remain visible only in the full account
export, whose ledger entries additionally contain `epoch`. Positions in the
export contain `ticker`, `quantity`, `quantity_micros`, and `cost_cents`.

Account email/password/delete operations return 403 `invalid_password` when
`current_password` is wrong. Password change keeps the current session and
revokes all others.

## Operational

`GET /healthz` returns 200 `{"status": "ok"}` when the process is running.
`GET /readyz` returns 200 `{"status": "ready", "migration": "<revision>"}` when
the database is reachable and migrations are at head. If the database cannot be
reached it returns 503 `{"status": "unavailable", "database": "unreachable"}`;
if migrations are pending it returns 503 `{"status": "unavailable",
"database": "migrations pending", "current": "<revision-or-null>"}`.

API responses are `Cache-Control: no-store`. `/api/*`, `/static/*`, `/healthz`,
and `/readyz` are never served the SPA shell. Other GET paths return
`bigbucks/static/app/index.html` when it exists, or a plain-text 503 explaining
that the web client has not been built.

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
