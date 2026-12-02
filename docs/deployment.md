# Deployment

## Requirements

- Postgres 14+ reachable via `DATABASE_URL`.
- `twelvedata` with `TWELVE_DATA_API_KEY`; it is the only production-eligible
  provider in this implementation. Confirm your plan permits the display/use you deploy.
- HTTPS termination in front of the app; set `TRUST_PROXY_HOPS` to the number
  of trusted proxies.
- Optional SMTP for password reset (`MAIL_BACKEND=smtp`, `SMTP_*`,
  `MAIL_FROM`, `PUBLIC_BASE_URL`); otherwise `MAIL_BACKEND=disabled`.

The app refuses to start in production when any requirement is unmet (see
[Configuration](configuration.md)).

## Container

The [`Dockerfile`](../Dockerfile) builds the frontend (`npm ci && npm run build`
writes `bigbucks/static/app`), installs `requirements.txt`, and runs gunicorn on
port 8000 as a non-root user with `BIGBUCKS_ENV=production`. The image must
contain `bigbucks/static/app/index.html`; without it non-API routes return 503.

```bash
docker build -t bigbucks .
docker run --rm --env-file prod.env bigbucks flask --app bigbucks db upgrade   # release step
docker run -p 8000:8000 --env-file prod.env bigbucks
```

Without a container: build the frontend, `pip install -r requirements.txt`,
run `flask --app bigbucks db upgrade`, then
`gunicorn 'bigbucks:create_app()'`.

## Migrations

Production does not migrate on startup (`AUTO_MIGRATE` defaults off). Run
`flask --app bigbucks db upgrade` once per release before starting new
processes. `flask --app bigbucks db current` shows the applied and head
revisions. `/readyz` returns 503 until the database is at head, so load
balancers keep traffic away from a mis-migrated release.

The `0001` migration replaces the prototype schema; there is no data migration
from the old SQLite file.

## Health

- `GET /healthz`: liveness.
- `GET /readyz`: database reachable and migrations current.

## Backups

Use your Postgres provider's point-in-time recovery or scheduled `pg_dump` files.
Ledger rows are the source of truth; caches (`quote_cache`, `price_bars`,
`instruments`, `search_cache`) can be discarded. Restore procedure: create an
empty database, restore the dump or PITR snapshot, run
`flask --app bigbucks db upgrade`, verify `/readyz`, then shift traffic. Test a
restore before relying on it.

Retention: keep backups according to your privacy/compliance policy; deleted
accounts cascade their portfolio, session, and reset rows, but backups retain
history until they expire. Cache rows are not sensitive and may be deleted at
any time. Expired `user_sessions` and `password_reset_tokens` are transient;
operators may delete rows whose `expires_at`/`created_at` is older than the
configured retention window during routine maintenance. Search/quote/bar cache
cleanup is optional because rows are small and overwritten by key.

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
