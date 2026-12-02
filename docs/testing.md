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

Coverage: registration/login/logout/throttling/CSRF/session revocation,
password reset, exact money math, fractional and dollar orders, insufficient
cash/shares, idempotent replay and conflicts, fresh-quote enforcement and quote
caching, append-only trigger, market detail and search, day P&L, history vs SPY,
activity pagination and CSV, portfolio reset, export, deletion, SPA routing,
security headers, and production config refusal.

To check migrations against Postgres, point `DATABASE_URL` at an empty
database and run `flask --app bigbucks db upgrade`.
