# Configuration

All settings come from environment variables (a local `.env` is loaded if
present). See [`.env.example`](../.env.example) for the full list with defaults.

`BIGBUCKS_ENV` must be `development`, `test`, or `production`.
`BIGBUCKS_ENV=production` turns on fail-closed validation. The app refuses to
start unless:

- `SECRET_KEY` is at least 32 characters;
- `DATABASE_URL` is set and its backend is Postgres. `postgres://` and
  `postgresql://` URLs are rewritten to the psycopg 3 driver; SQLite is
  development/test-only and other database backends are rejected everywhere;
- `MARKET_DATA_PROVIDER` is a licensed provider (`twelvedata` or
  `alphavantage`) with its API key;
- `SESSION_COOKIE_SECURE` is on (default in production);
- `MAIL_BACKEND` is either:
  - `smtp`, with `SMTP_HOST`, `MAIL_FROM`, and an HTTPS `PUBLIC_BASE_URL`; or
  - `disabled`, which is valid production behavior but makes password reset by
    email unavailable (`POST /auth/password-reset` returns 503).

`console` mail is development-only. `AUTO_MIGRATE` defaults off in production;
run `flask db upgrade` in the deployment pipeline or release step.

The app also validates positive numeric settings (`QUOTE_TTL_SECONDS`,
`BARS_TTL_SECONDS`, `PASSWORD_RESET_TTL_MINUTES`, `SESSION_LIFETIME_DAYS`,
`MARKET_DATA_TIMEOUT_SECONDS`), a valid `SMTP_PORT`, and non-negative
`TRUST_PROXY_HOPS` in every environment.

## Market data providers

| Provider | Key | Production | Notes |
|---|---|---|---|
| `twelvedata` | `TWELVE_DATA_API_KEY` | Allowed | Documented `/quote`, `/time_series`, `/symbol_search`. Display and redistribution rights depend on **your** Twelve Data plan/agreement. |
| `alphavantage` | `ALPHA_VANTAGE_API_KEY` | Allowed | `GLOBAL_QUOTE`, `TIME_SERIES_DAILY`, `SYMBOL_SEARCH`. Free keys are rate-limited and not licensed for commercial display; use a premium/commercial agreement appropriate for your launch. |
| `yahoo_dev` | none | **Refused** | Undocumented Yahoo chart/search endpoints. Local evaluation only. |
| `fixture` | none | **Refused** | Deterministic synthetic prices, labelled `fixture`. Offline dev/tests. |

"Allowed" means the app will start; it is not legal advice. Before launching,
confirm your vendor agreement permits displaying delayed quotes to your users.
Alpha Vantage's quote response does not expose a precise intraday quote timestamp,
so the exact displayed `as_of` precision depends on the entitlement/feed behavior
of the operator's plan; cache freshness is still enforced from the local fetch time.

Providers implement `bigbucks.market.base.MarketDataProvider` (`quote`,
`daily_bars`, `search`). To add a vendor, implement that class, mark it
`licensed = True` only if you hold display rights, and register it in
`bigbucks/market/__init__.py` and `LICENSED_PROVIDERS` in `config.py`.

Quotes are cached in `quote_cache` for `QUOTE_TTL_SECONDS` (default 90s); daily
bars are cached in `price_bars` and refreshed after `BARS_TTL_SECONDS`.
Read endpoints may serve an expired cached quote with `"stale": true` when the
provider fails. Orders never do: they require a quote fetched within the TTL and
are rejected with `503 market_data_unavailable` otherwise.

Provider responses are validated and normalized before caching. BigBucks stores
raw/as-traded daily closes because user positions do not model corporate-action
adjustments; the legacy `adj_close_cents` column currently contains the same raw
close for all bundled providers.

The API exposes no news or fundamentals. Search returns sector/industry only
when the provider supplies them.
