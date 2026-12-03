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
contain a current `bigbucks/static/app/index.html`; without it non-API routes return 503,
and a stale shell without the CSP nonce placeholder returns 500 until the frontend is rebuilt.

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

The authoritative provider, quote-binding, execution-model, rate-limit, export,
password-reset transport, corporate-action safeguard, and cache semantics are in
[Market data and order integrity](market-data-integrity.md).
