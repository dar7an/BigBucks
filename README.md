# BigBucks

BigBucks is a small **paper-trading classroom app**. Each student starts with $1,000,000 of pretend cash, buys and sells whole shares at the last stored close, and then studies portfolio math: correlation, volatility, Sharpe ratio, and a Markowitz mean-variance frontier.

It is **not** a brokerage and not investment advice. There are no commissions, taxes, bid/ask spreads, partial shares, or live order book. Prices are delayed stored data, never a live trading tape.

![Portfolio page](pictures/home.png)

## Quick start

You need Python 3.15 or newer. No market-data key is needed for the default offline mode.

```bash
python3.15 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # optional locally; required practice for deployment
flask --app bigbucks init-db --yes
flask --app bigbucks run --debug
```

Open <http://127.0.0.1:5000>.

`init-db` creates demo teaching accounts:

| Username | Password | Role |
|---|---|---|
| `alice` | `alicepass` | student |
| `admin` | `adminpass` | admin |

These passwords are public because they are in this README. Use them only on a local machine, or disable/remove the demo users before sharing the app.

To make another account an admin:

```bash
flask --app bigbucks make-admin USERNAME
```

## What is inside

```text
Browser
  │
  ▼
Flask blueprints ── auth, account, home, search, trade, metrics, history, admin
  │
  ├── ledger.py    cash, positions, atomic all-or-nothing fills
  ├── market.py    fixture or Alpha Vantage price loading
  ├── analytics.py return, covariance, Sharpe, report building
  ├── solver.py    unconstrained mean-variance frontier
  ▼
SQLite database (WAL mode, parameterized SQL)
```

The design is intentionally small. It uses Python 3.15 lazy imports for the numerical stack, Flask, Jinja, SQLite, NumPy, pandas, and vendored Chart.js 4.6.2. It does not require Docker, Redis, JavaScript build tools, an ORM, or a background worker.

## Market data: honest limits

The default `fixture` mode seeds deterministic example prices for:

`AAPL, MSFT, NVDA, GOOGL, AMZN, META, SPY`

This makes a fresh clone work offline and makes tests repeatable. The prices are **simulated teaching data**, not real historical prices.

Set `MARKET_DATA_SOURCE=alphavantage` and `ALPHA_VANTAGE_API_KEY` to fetch real daily bars when a new ticker is opened. Live mode uses Alpha Vantage's free `TIME_SERIES_DAILY` endpoint. That endpoint does not provide a separate adjusted close, so adjusted close is stored as close. Dividends and splits are therefore not fully reflected. Quotes are stored in SQLite after they are fetched; logging in never calls the vendor.

## Environment variables

Copy `.env.example` to `.env` and change values there. Never commit `.env`.

| Variable | Default | Meaning |
|---|---:|---|
| `BIGBUCKS_ENV` | `development` | Set `production` for a real deployment. |
| `SECRET_KEY` | generated local file | Signs sessions. Required in production. |
| `MARKET_DATA_SOURCE` | `fixture` | `fixture` or `alphavantage`. |
| `ALPHA_VANTAGE_API_KEY` | empty | Needed only for Alpha Vantage mode. |
| `RISK_FREE_RATE` | `0.043` | Annual decimal used in Sharpe. |
| `STARTING_CASH` | `1000000` | Pretend cash for each new account. |
| `SEED_DEMO_USERS` | `1` | Seeds public demo users on `init-db`. Set `0` when sharing. |
| `SESSION_COOKIE_SECURE` | auto | Secure in production, off in local development; override only if needed. |
| `BIGBUCKS_DATABASE` | app database path | Optional SQLite file location. |

Locally, if `SECRET_KEY` is absent, BigBucks creates a random key in Flask's instance folder. In production it refuses to boot without `SECRET_KEY`, because using a public default would let attackers forge sessions.

## Running in production

A small production run can be:

```bash
pip install -r requirements.txt
export BIGBUCKS_ENV=production
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export SEED_DEMO_USERS=0
flask --app bigbucks init-db --yes   # first install only; this erases existing data
gunicorn 'bigbucks:create_app()' --bind 127.0.0.1:8000 --workers 2
```

Put HTTPS in front of it with a reverse proxy such as nginx or Caddy. Keep the SQLite file on persistent disk and back it up. SQLite is a good fit for a small class app; if many classes use one deployment at once, move the same ledger functions behind a client/server database instead of rewriting the app.

`init-db` is destructive. It deletes all accounts, positions, and trades. Additive startup migrations currently add the login-throttle table and query indexes to older databases, but they do not rebuild old tables to add every new `CHECK` constraint. For a teaching app, the clean upgrade path is to back up the SQLite file, run `init-db`, and recreate class data.

## Portfolio math

All user and admin metrics come from one engine, `bigbucks/analytics.py`. The window is anchored to the last stored price date, not to today's wall-clock date.

Daily simple return:

```text
r(t) = P(t) / P(t-1) - 1
```

Current holdings weight:

```text
w(i) = shares(i) × last-price(i) / total equity invested
```

Cash is outside this weights table. The weights are the user's real mark-to-market book; optimizer weights are never silently substituted.

Portfolio daily return:

```text
r(p,t) = sum of w(i) × r(i,t)
```

Back-cast return:

```text
product of (1 + r(p,t)) - 1
```

This assumes today's weights were rebalanced every day in the past. It is a teaching back-cast, not the actual performance of the account.

Annualized mean return is `mean(daily returns) × 252`. Covariance is a NumPy sample covariance (`ddof=1`) multiplied by 252. Compounded returns use `log1p`/`expm1`, which preserves accuracy when many daily moves are very small. Holdings volatility is `sqrt(w′Σw)`.

Sharpe ratio:

```text
(mean daily return - risk-free rate / 252) / sample daily volatility × sqrt(252)
```

The frontier is the unconstrained two-fund mean-variance solution. Short sales are allowed, which is stated on the page. The red point is the user's actual book, not the optimizer's answer at the same return.

The admin “system metrics” page equally weights each unique ticker held by any user. It is not a market portfolio and does not use account share counts.

![Metrics page](pictures/metrics-1.png)

## Security notes

BigBucks now includes the controls expected of a small modern Flask app:

- Flask-WTF CSRF checks on forms.
- POST-only logout.
- Parameterized SQL.
- HTTP-only, SameSite session cookies.
- Production secret-key enforcement.
- Login throttling with constant-time password checking for unknown users.
- Password change invalidates other sessions.
- Email and password changes require the current password.
- Content Security Policy, frame, referrer, and permissions headers.
- Offline vendored Chart.js instead of CDN JavaScript.
- Request-size limits and strict ticker/share validation.

This is still a teaching app, not hardened multi-tenant financial infrastructure. Do not use it for real money or real client data.

## Tests and code quality

Install development tools:

```bash
pip install -r requirements-dev.txt
```

Run everything:

```bash
ruff check bigbucks tests
ruff format --check bigbucks tests
mypy bigbucks
pip-audit -r requirements.txt
pytest --cov=bigbucks --cov-report=term-missing
```

GitHub Actions runs these checks on Python 3.15. Dependabot watches Python packages and GitHub Actions.

The tests include hand-computed finance examples, all-or-nothing ledger behavior, authorization checks, CSRF behavior, login throttling, session invalidation, security headers, and analytics edge cases.

## Chart examples

![Quote search](pictures/search.png)
![Comparison chart](pictures/compare-1.png)
