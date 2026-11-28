# Deployment

This guide describes a small single-host deployment. Put HTTPS in front of the
application with a reverse proxy such as nginx or Caddy.

## Prepare the host

Install [Python 3.15](https://www.python.org/downloads/) or newer and
[Node.js 24](https://nodejs.org/) or newer, create a deployment user, and choose a persistent
location for the SQLite database. The database directory must be writable by
the application and included in backups.

Install dependencies:

```bash
python3.15 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

The build writes static assets to `bigbucks/static/app`. Rebuild them whenever
the frontend source changes; the directory is generated and is not committed.

## Configure production

Set at least:

```bash
export BIGBUCKS_ENV=production
export SECRET_KEY="$(python3.15 -c 'import secrets; print(secrets.token_hex(32))')"
export SEED_DEMO_USERS=0
export BIGBUCKS_DATABASE=/path/to/persistent/stock_database.db
```

Use a process manager or environment file rather than typing secrets into shell
history. Never commit production secrets.

## Initialize the database once

```bash
flask --app bigbucks init-db --yes
```

This command deletes existing data. Run it only for a new installation or an
intentional reset.

## Run with Gunicorn

```bash
gunicorn 'bigbucks:create_app()' --bind 127.0.0.1:8000 --workers 2
```

Bind to localhost and terminate HTTPS in the reverse proxy. Two workers are a
reasonable starting point for a small class. SQLite is appropriate for this
scale; if many classes share one write-heavy deployment, move the same ledger
operations behind a client/server database.

## Back up data

Back up the SQLite database file while the application is stopped or use a
SQLite-aware backup method. Test restoration by copying the backup to a
temporary path and starting the application with `BIGBUCKS_DATABASE` pointed at
that copy.

## Upgrade

1. Back up the database.
2. Install the new code and dependencies.
3. Rebuild the frontend with `npm --prefix frontend ci && npm --prefix frontend run build`.
4. Run the automated checks in a staging environment when possible.
5. Restart the application.

Startup migrations are additive: they currently add the login-throttle table
and query indexes to older databases. They do not rebuild old tables to add
every newer `CHECK` constraint. For a teaching deployment, the cleanest schema
upgrade is to back up data, recreate the database with `init-db`, and recreate
class accounts. Do not run that destructive path without confirming that the
data is disposable or separately migrated.

## Operate safely

- Keep demo users disabled.
- Rotate `SECRET_KEY` only when session invalidation is acceptable.
- Keep the host, Python packages, and reverse proxy updated.
- Restrict access to the SQLite file and backups.
- Do not use BigBucks for real money or client financial data.
