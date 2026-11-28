# Architecture

BigBucks is a Flask application with a small SQLite database and a React 19
single-page interface built with Astryx. The design favors simple, inspectable
boundaries over framework machinery.

## Request flow

```text
Browser
  |
  v
Flask blueprints
  |-- api: versioned JSON contract for the React interface
  |-- auth, account, home, search, trade, metrics, history, admin: legacy HTML
  |
  |-- ledger.py     cash, positions, atomic trade writes
  |-- market.py     price loading and vendor parsing
  |-- analytics.py  returns, covariance, Sharpe, report assembly
  |-- solver.py     mean-variance frontier mathematics
  v
SQLite in WAL mode
```

The React interface in `frontend/` uses TypeScript, Vite, Astryx components,
a custom Natural theme built on Matcha, and Recharts. It communicates only with the
same-origin `/api/v1` JSON blueprint. Flask serves the production build from
`bigbucks/static/app` at `/app`; the root URL redirects there. Server-rendered
Jinja routes remain as a compatibility fallback, but new user-interface work
belongs in the React application.

## Main modules

| Module | Responsibility |
|---|---|
| `bigbucks/__init__.py` | Application factory, configuration, security headers, blueprint registration. |
| `bigbucks/config.py` | Environment parsing and defaults. |
| `bigbucks/db.py` | SQLite connections, additive migrations, CLI commands. |
| `bigbucks/api.py` | JSON authentication, portfolio, market, trade, metrics, history, account, and admin contract. |
| `bigbucks/auth.py` | Registration, login, throttling, safe redirects, logout. |
| `bigbucks/account.py` | Email and password changes. |
| `bigbucks/home.py` | Portfolio dashboard. |
| `bigbucks/trade.py` | Trade form validation and execution. |
| `bigbucks/ledger.py` | Atomic cash, holding, and transaction writes. |
| `bigbucks/search.py` | Quote pages and same-origin chart JSON. |
| `bigbucks/market.py` | Fixture loading, Alpha Vantage loading, price parsing. |
| `bigbucks/metrics.py` | User metrics route. |
| `bigbucks/admin.py` | Administrator overview and analysis routes. |
| `bigbucks/analytics.py` | Shared portfolio-statistics engine. |
| `bigbucks/solver.py` | Validated unconstrained frontier solver. |
| `bigbucks/validation.py` | Shared input validation boundaries. |

Python 3.15 lazy imports defer the numerical stack until analytics or fixture
generation first uses it. This keeps ordinary application startup smaller
without moving imports into functions.

## Database

The schema contains these principal tables:

- `users`: account identity, password hash, role, and cash balance.
- `login_attempts`: recent failed-login timestamps used for throttling.
- `holdings`: one current whole-share position per user and ticker.
- `transactions`: the append-only trade journal.
- `symbols`: ticker metadata.
- `historic_prices`: stored daily bars.

SQLite write-ahead logging improves read/write concurrency for this small
application. Trade execution uses one immediate transaction. A buy decreases
cash only if sufficient cash exists, updates the position, and appends the
journal row together; a sell uses the same all-or-nothing pattern. Partial
database writes are not committed.

## Data boundaries

User input is validated at route boundaries. SQL statements use parameters.
Market-data payloads are parsed defensively before insertion. Analytics works
only with positive finite prices and requires enough overlapping observations
before producing statistics.

## Intentional omissions

BigBucks does not include an ORM, migration framework, Redis, Docker
requirement, asynchronous worker, or separate API service. Those systems would
add operational cost without solving a present problem for a small teaching
deployment. The Vite build pipeline is intentionally limited to the frontend
directory and produces static files served by Flask.
