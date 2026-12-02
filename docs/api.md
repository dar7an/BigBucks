# API v2

JSON under `/api/v2`. Money is integer **cents** (`*_cents`). Quantities are
returned as decimal strings (`quantity`, up to 6 places) plus integer
**micro-shares** (`quantity_micros`, 1 share = 1,000,000). Errors are
`{"error": "...", "code": "..."}` with a matching HTTP status.

State-changing requests need the `X-CSRFToken` header; get the token from
`GET /auth/me`. Login, register and logout rotate the session, so use the `csrf_token` they return. Auth uses an
HTTP-only session cookie.

## Auth

| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/auth/me` | | `{user|null, csrf_token, password_reset_available}` |
| POST | `/auth/register` | `{email, password, display_name?, starting_cash_cents?}` | 201. Password ≥ 10 chars. Cash $1,000–$10,000,000. Creates a deposit ledger entry. 409 `email_taken`. |
| POST | `/auth/login` | `{email, password}` | 401 `invalid_credentials`; 429 after 5 failures per email+IP in 15 min. |
| POST | `/auth/logout` | | Revokes the server-side session. |
| POST | `/auth/password-reset` | `{email}` | Always 202 (no account enumeration). 503 if mail is disabled. |
| POST | `/auth/password-reset/confirm` | `{token, password}` | One-time, expiring token. Revokes all sessions. |

## Portfolio and markets (signed in)

| Method | Path | Notes |
|---|---|---|
| GET | `/portfolio` | `cash_cents, invested_cents, cost_basis_cents, equity_cents, starting_cash_cents, total_pnl_cents, total_pnl_pct, unrealized_pnl_cents, day_pnl_cents, stale, positions[]`. Each position: `ticker, name, quantity, quantity_micros, price_cents, previous_close_cents, market_value_cents, cost_cents, avg_cost_cents, unrealized_pnl_cents, day_pnl_cents, weight_pct, price_as_of, price_source, stale`. |
| GET | `/portfolio/history?range=1m\|3m\|1y\|all` | `points[{date, equity_cents, benchmark_cents}]`, `benchmark: "SPY"`, `return_pct`, `benchmark_return_pct`, `stale`. Benchmark is SPY scaled to the first point's equity. |
| GET | `/search?q=` | `results[{symbol, name, exchange, type, currency, sector, industry}]` |
| GET | `/markets/<ticker>?range=1m\|3m\|1y\|5y` | `instrument`, `quote{ticker, price_cents, previous_close_cents, change_cents, currency, market_state, source, as_of, fetched_at, delayed, stale}`, `series{points[{date, close_cents}], stale}`, `position|null`, `cash_cents`. |

## Orders

`POST /orders` `{ticker, side: "buy"|"sell", mode: "shares"|"dollars", quantity?, amount_cents?, idempotency_key}`

- `shares`: `quantity` as a string or number, > 0, ≤ 6 decimals, ≤ 1,000,000 shares.
- `dollars`: `amount_cents` integer > 0; buys/sells the largest micro-share quantity whose value does not exceed it.
- `idempotency_key`: 8–64 chars `[A-Za-z0-9_.:-]`, unique per user. Retrying with the same key and body returns the original fill (200, `replayed: true`); a different body returns 409 `idempotency_conflict`.
- 201 on fill. 422 `insufficient_cash` / `insufficient_shares` / `order_rejected`; 404 `unknown_symbol`; 503 `market_data_unavailable` when no fresh quote.

## Activity and account

| Method | Path | Notes |
|---|---|---|
| GET | `/activity?page=N` | 50 per page, newest first, current portfolio only. |
| GET | `/activity/export.csv` | Current portfolio ledger as CSV. |
| PATCH | `/account` | `{display_name}` |
| POST | `/account/email` | `{current_password, email}` |
| POST | `/account/password` | `{current_password, new_password}`; revokes other sessions. |
| POST | `/account/reset` | `{confirm: true, starting_cash_cents?}`; starts a new portfolio, keeps old ledger rows. |
| GET | `/account/export` | JSON of profile, positions, and full ledger (all portfolios). |
| DELETE | `/account` | `{current_password}`; deletes the user and all data. |

## Operational

`GET /healthz` (process up) and `GET /readyz` (database reachable and migrations at head; 503 otherwise).
Every other non-API GET path (`/`, `/markets`, `/markets/<ticker>`, `/activity`, `/settings`, `/signin`, `/signup`, …) returns the SPA shell `bigbucks/static/app/index.html`. `/api/*`, `/static/*`, `/healthz`, `/readyz` are never served the shell.
