# Architecture

A single Flask process (modular monolith) serves the JSON API and the built
React SPA. Storage is SQLAlchemy 2.x over Postgres (production) or SQLite
(development/tests), with schema changes managed by Alembic
(`bigbucks/migrations`).

## Modules

| Module | Responsibility |
|---|---|
| `bigbucks/__init__.py` | App factory, production config validation, `/healthz`, `/readyz`, SPA shell, error JSON, security headers |
| `config.py` | Environment settings and provider classification |
| `db.py` | Engine/session per request, SQLite pragmas (`BEGIN IMMEDIATE`, WAL, FKs), `flask db upgrade/current` |
| `models.py` | Tables and constraints |
| `money.py` | Integer cents and micro-share arithmetic, quantity parsing |
| `auth.py` | Password hashing, server-side sessions, throttling, reset tokens |
| `ledger.py` | Order execution, positions, portfolio valuation, history replay |
| `market/` | `MarketDataProvider` interface, `twelvedata`, `alphavantage`, `yahoo_dev`, `fixture` adapters, cache service |
| `api/` | `/api/v2` routes |
| `mailer.py` | SMTP (or development console) email |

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

1. Validates input and checks the idempotency key (replay returns the original fill).
2. Fetches a fresh quote (within `QUOTE_TTL_SECONDS`); provider failure rejects the order.
3. In one transaction, locks the user row (`SELECT … FOR UPDATE`; SQLite uses `BEGIN IMMEDIATE`), updates cash, creates/updates/deletes the position, and appends the ledger entry.

Notional = `round_half_up(quantity_micros × price_cents / 1,000,000)`. Dollar
orders use `floor(amount × 1,000,000 / price)` micro-shares so the fill never
exceeds the amount. Sells release cost basis proportionally
(`round_half_up(cost × sold / held)`; selling everything releases all of it),
and realized P&L is proceeds minus released basis. Average cost is
`cost_cents / quantity`.

Resetting a portfolio increments `portfolio_epoch`, clears positions and writes
a new deposit. Earlier entries remain for export.

## History

`/portfolio/history` replays the current epoch's ledger over cached daily
closes on SPY's trading calendar. Holdings are valued at each day's close
(falling back to the fill price before any bar is known). SPY adjusted closes
are scaled to the first point's equity for comparison. Days use UTC dates.
