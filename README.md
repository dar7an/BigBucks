# BigBucks

Practice investing with real market data before risking real money.

BigBucks is a paper-trading web app: create an account with virtual starting
cash, search real tickers, buy and sell whole or fractional shares (or a dollar
amount), and track your portfolio against SPY. It is not a brokerage and gives
no investment advice. Orders fill immediately at the reviewed reference price
and quote time only if that quote remains authoritative; real spreads,
liquidity, slippage, commissions, and taxes are not modeled. Split-like price
discontinuities freeze affected positions because corporate actions are not
fully modeled.

## Quick start (local development)

Requires Python 3.15+ and Node.js 24+.

```bash
python3.15 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
npm --prefix frontend ci && npm --prefix frontend run build   # -> bigbucks/static/app
flask --app bigbucks run --debug
```

Open <http://127.0.0.1:5000> and create an account. There are no demo users.
Development uses SQLite in `instance/` and applies migrations automatically.

Market data in development defaults to `fixture`, fully offline synthetic
prices labelled `fixture` everywhere. `yahoo_dev` is available only when the
operator explicitly sets `YAHOO_DEV_ACKNOWLEDGE_TERMS=1`: Yahoo prohibits
automated access or collection for any purpose without express prior
permission, and local/non-commercial use is not an exemption. Production
supports only `twelvedata` because its quote responses carry provider
timestamps; the API still reports latency as `unknown` unless the operator's
entitlement proves otherwise.

## Documentation

| Document | Contents |
|---|---|
| [Configuration](docs/configuration.md) | Environment variables and market-data providers |
| [API](docs/api.md) | `/api/v2` contract |
| [Architecture](docs/architecture.md) | Modules, schema, ledger, history |
| [Market data integrity](docs/market-data-integrity.md) | Provider truthfulness, quote binding, abuse controls, corporate-action safeguard |
| [Deployment](docs/deployment.md) | Production requirements, container, migrations |
| [Security](docs/security.md) | Sessions, CSRF, throttling, headers |
| [Testing](docs/testing.md) | Automated checks |

## Layout

```text
bigbucks/
  __init__.py   App factory, config validation, SPA shell, health checks
  api/          JSON API v2 (auth, trading, account)
  auth.py       Sessions, throttling, password reset tokens
  ledger.py     Orders, positions, portfolio, history replay
  money.py      Integer cents / micro-share arithmetic
  models.py     SQLAlchemy models
  market/       Provider interface, adapters, quote/bar cache
  migrations/   Alembic migrations
frontend/       React SPA (built into bigbucks/static/app)
tests/          pytest suite (no network)
```
