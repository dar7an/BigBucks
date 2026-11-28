# Getting started

This guide installs BigBucks, creates a local teaching database, and walks
through the first user flows.

## Install

1. Install [Python 3.15](https://www.python.org/downloads/) or newer and
   [Node.js 24](https://nodejs.org/) or newer.
2. Create a virtual environment and install dependencies:

   ```bash
   python3.15 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   npm --prefix frontend ci
   ```

3. Optional: copy the example environment file:

   ```bash
   cp .env.example .env
   ```

   A local `.env` is not required in fixture mode. Never commit `.env`.

## Create the database

```bash
flask --app bigbucks init-db --yes
```

This command is destructive. It recreates all tables, seeds deterministic fixture
prices, and creates demo users when `SEED_DEMO_USERS` is enabled.

| Username | Password | Role |
|---|---|---|
| `alice` | `alicepass` | student |
| `admin` | `adminpass` | administrator |

These credentials are public examples. Disable demo users before sharing a
deployment.

## Build and run the application

Build the Astryx interface, then start Flask:

```bash
npm --prefix frontend run build
flask --app bigbucks run --debug
```

Open <http://127.0.0.1:5000>. The root URL redirects to `/app`, the React
interface. During frontend development you can instead run `npm --prefix
frontend run dev` and open the Vite server; it proxies `/api` requests to
Flask on port 5000.

## Try the main flows

1. Sign in as `alice`.
2. Buy a small whole-share quantity of a seeded ticker such
   as `AAPL`.
3. Open the portfolio page and confirm that cash, holdings, and market value
   changed consistently.
4. Open **Metrics** and inspect return, volatility, Sharpe ratio, correlation,
   and the frontier chart.
5. Open **Markets** and view the `AAPL` price chart.
6. Compare `AAPL` with `SPY` on the same page.
7. Open **History** and inspect the trade journal.
8. Sign in as `admin` to inspect system-wide and per-user metrics.

Seeded tickers are `AAPL`, `MSFT`, `NVDA`, `GOOGL`, `AMZN`, `META`, and `SPY`.
Their prices are deterministic teaching data, not real market history.

## Make a user an administrator

```bash
flask --app bigbucks make-admin USERNAME
```

Replace `USERNAME` with an existing account name.

## Reset local data

Stop the server, then run:

```bash
flask --app bigbucks init-db --yes
```

Run this only when you intend to erase all accounts, positions, trades, login
throttle state, and stored prices.
