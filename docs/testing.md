# Testing

```bash
pip install -r requirements-dev.txt
ruff check bigbucks tests && ruff format --check bigbucks tests
mypy bigbucks
pytest
pip-audit -r requirements.txt
```

Tests use a temporary SQLite database migrated with Alembic and an in-memory
`FakeProvider` (`tests/conftest.py`). Outbound HTTP is blocked by an autouse
fixture; provider adapters are tested against recorded payload shapes.

Coverage includes registration/login/logout/throttling/CSRF/session revocation,
password reset single-use/concurrent-use behavior, exact money math,
fractional and dollar orders, sell-all cost basis/realized P&L, insufficient
cash/shares, conservative cash rounding, concurrent orders and idempotent
replay/conflict handling including unique-constraint retries, transaction
boundary misuse, fresh-quote enforcement and quote caching, malformed provider
payloads, append-only triggers, market detail and search, day P&L, portfolio
reset/history epochs, history vs SPY, activity pagination and CSV, export,
deletion, SPA routing, security headers, and production config refusal.

To run the same suite against Postgres, start a test database and set
`TEST_DATABASE_URL`, for example:

```bash
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@127.0.0.1:55432/bigbucks pytest
```

The test fixture drops and recreates the schema in that database; never use a
database containing real data.

To check migration upgrade/downgrade/upgrade against Postgres, point
`DATABASE_URL` at an empty database and use `flask --app bigbucks db upgrade`
plus Alembic downgrade commands in a disposable environment.
