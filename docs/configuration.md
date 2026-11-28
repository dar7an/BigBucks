# Configuration

BigBucks reads configuration from environment variables. The `python-dotenv`
package loads variables from a local `.env` file when present.

Copy `.env.example` to `.env` for local overrides. Never commit `.env` or real
API keys.

## Settings

| Variable | Default | Purpose |
|---|---|---|
| `BIGBUCKS_ENV` | `development` | Use `production` for a shared deployment. |
| `SECRET_KEY` | generated locally | Signs Flask sessions. Required in production. |
| `MARKET_DATA_SOURCE` | `fixture` | Selects `fixture` or `alphavantage` market data. |
| `ALPHA_VANTAGE_API_KEY` | empty | Required only for Alpha Vantage mode. |
| `RISK_FREE_RATE` | `0.043` | Annual risk-free rate as a decimal. |
| `STARTING_CASH` | `1000000` | Virtual cash credited when a user registers. |
| `SEED_DEMO_USERS` | `1` | Seeds public demo users during `init-db`; set to `0` when sharing. |
| `SESSION_COOKIE_SECURE` | environment-dependent | Secure in production; non-secure in local development. |
| `BIGBUCKS_DATABASE` | `bigbucks/database/stock_database.db` | Optional SQLite database path. |

## Secret key

In development, BigBucks creates and reuses a random key in Flask's instance
folder when `SECRET_KEY` is absent. In production, startup fails without an
explicit key. Generate one with:

```bash
python3.15 -c 'import secrets; print(secrets.token_hex(32))'
```

Treat the key as a password. Changing it invalidates existing sessions.

## Market data

### Fixture mode

`MARKET_DATA_SOURCE=fixture` is the default. It uses deterministic simulated
prices bundled with the application. It works offline and keeps tests
repeatable.

Fixture prices are teaching data. They are not real historical prices.

### Alpha Vantage mode

Set:

```bash
MARKET_DATA_SOURCE=alphavantage
ALPHA_VANTAGE_API_KEY=your_key
```

BigBucks fetches daily bars when a ticker is first viewed and stores them in
SQLite. Later views use the stored data. Login does not call the vendor.

The free `TIME_SERIES_DAILY` endpoint does not provide a separate adjusted
close in the form used by this application, so adjusted close is stored as
close. Dividends and splits are therefore not fully reflected.

Malformed, non-positive, or non-finite vendor rows are skipped rather than
written to the database.

## SQLite location

By default the database is `bigbucks/database/stock_database.db` inside the
repository. Set `BIGBUCKS_DATABASE` to an absolute or deployment-specific path
when the application directory should remain read-only or when data belongs on
a separate persistent volume.
