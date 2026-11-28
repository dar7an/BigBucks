# BigBucks

BigBucks is a small Flask application for teaching paper trading and portfolio
analytics. Students trade whole shares with virtual cash, then inspect returns,
correlation, volatility, Sharpe ratio, and a mean-variance frontier.

BigBucks is not a brokerage, trading system, or source of investment advice.
It uses stored prices and ignores commissions, taxes, spreads, fractional shares,
corporate actions, and market impact.

![BigBucks portfolio page](pictures/home.png)

## Quick start

Requirements:

- [Python 3.15](https://www.python.org/downloads/) or newer
- [Node.js 24](https://nodejs.org/) or newer for the Astryx interface
- No market-data key for the default offline fixture mode

```bash
python3.15 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
flask --app bigbucks init-db --yes
flask --app bigbucks run --debug
```

Open <http://127.0.0.1:5000> and sign in as `alice` with password `alicepass`.
These are public demo credentials; use them only locally.

`init-db` deletes existing data. See
[Getting started](docs/getting-started.md) before running it against a database
you want to keep.

## Documentation

| Document | Use it to |
|---|---|
| [Getting started](docs/getting-started.md) | Install, run, and use the app locally. |
| [Configuration](docs/configuration.md) | Configure environment variables and market data. |
| [Architecture](docs/architecture.md) | Understand the modules, request flow, and database. |
| [Portfolio math](docs/portfolio-math.md) | Understand the calculations and their limitations. |
| [Deployment](docs/deployment.md) | Run, upgrade, and back up a production instance. |
| [Security](docs/security.md) | Review security controls and trust boundaries. |
| [Testing](docs/testing.md) | Run automated checks and manual smoke tests. |

Keep these documents accurate when changing behavior. Small, current documents
are preferred over large, stale documents.

## Project layout

```text
bigbucks/
  analytics.py   Portfolio statistics and report assembly
  solver.py      Mean-variance frontier solver
  ledger.py      Cash, positions, and atomic trade writes
  market.py      Fixture and Alpha Vantage market data
  templates/     Legacy server-rendered pages
  static/        Legacy assets and the built Astryx application
frontend/        React 19, TypeScript, Vite, and Astryx interface source
tests/           Automated pytest suite
docs/            Application documentation
```

The application intentionally stays small: Flask, SQLite, NumPy, pandas, and a
single React/Astryx frontend. It does not require Docker, Redis, an ORM, or a
background worker. The legacy Jinja interface remains as a compatibility
fallback while `/` and `/app` serve the rebuilt interface.

## Maintenance

The repository is maintained by Darshan. Use GitHub issues for bugs and feature
requests. Run the checks in [Testing](docs/testing.md) before submitting a
change.
