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
- `MARKET_DATA_PROVIDER=twelvedata` with `TWELVE_DATA_API_KEY` (the only
  production-eligible provider in this implementation);
- `SESSION_COOKIE_SECURE` is on (default in production);
- `MAIL_BACKEND` is either:
  - `smtp`, with `SMTP_HOST`, `MAIL_FROM`, and an HTTPS `PUBLIC_BASE_URL`; or
  - `disabled`, which is valid production behavior but makes password reset by
    email unavailable (`POST /auth/password-reset` returns 503).

`console` mail is development-only. `AUTO_MIGRATE` defaults off in production;
run `flask --app bigbucks db upgrade` in the deployment pipeline or release step.

The app also validates positive numeric settings (`QUOTE_TTL_SECONDS`,
`BARS_TTL_SECONDS`, `PASSWORD_RESET_TTL_MINUTES`, `SESSION_LIFETIME_DAYS`,
`MARKET_DATA_TIMEOUT_SECONDS`), a valid `SMTP_PORT`, and non-negative
`TRUST_PROXY_HOPS` in every environment.

## Market data providers

| Provider | Key | Production | Notes |
|---|---|---|---|
| `twelvedata` | `TWELVE_DATA_API_KEY` | Allowed | Documented `/quote`, `/time_series`, `/symbol_search`. Display and redistribution rights depend on **your** Twelve Data plan/agreement. |
| `alphavantage` | `ALPHA_VANTAGE_API_KEY` | **Development only** | `GLOBAL_QUOTE`, `TIME_SERIES_DAILY`, `SYMBOL_SEARCH`. Its quote response does not prove exact intraday latency, so BigBucks exposes it as end-of-day/session-close data. |
| `yahoo_dev` | none, plus `YAHOO_DEV_ACKNOWLEDGE_TERMS=1` | **Refused** | Undocumented Yahoo chart/search endpoints. Yahoo prohibits automated access or collection for any purpose without express prior permission; local/non-commercial use is not an exemption. |
| `fixture` | none | **Refused** | Deterministic synthetic prices, labelled `fixture`. Offline dev/tests. |

Production-eligible means the app will start; it is not legal advice. Before
launching, confirm your Twelve Data agreement permits the display/use you deploy.
The API does not claim a real-time or delayed entitlement unless a provider
response proves it; Twelve Data timestamps are exposed with `latency: unknown`
and `time_basis: provider_timestamp`.

Providers implement `bigbucks.market.base.MarketDataProvider` (`quote`,
`daily_bars`, `search`). To add a vendor, implement that class, mark it
`production_eligible = True` only when its responses support truthful production
semantics and you hold display rights, and register it in `bigbucks/market/__init__.py`
and `PRODUCTION_PROVIDERS` in `config.py`.

Quotes are cached in `quote_cache` for `QUOTE_TTL_SECONDS` (default 90s); daily
bars are cached in `price_bars` and refreshed after `BARS_TTL_SECONDS`.
Read endpoints may serve an expired cached quote with `"stale": true` when the
provider fails. Orders never do: they require a quote fetched within the TTL and
are rejected with `503 market_data_unavailable` otherwise.

Provider responses are validated and normalized before caching. BigBucks stores
raw/as-traded daily closes because user positions do not model corporate-action
adjustments; split-like discontinuities freeze affected positions instead of
silently misvaluing them. The legacy `adj_close_cents` column currently contains
the same raw close for all bundled providers.

The API exposes no news or fundamentals. Search returns sector/industry only
when the provider supplies them.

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
