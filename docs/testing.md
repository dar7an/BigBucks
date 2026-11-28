# Testing

Use automated tests as the primary evidence. Manual browser checks are a small
smoke layer for rendering and navigation.

## Install development dependencies

```bash
python3.15 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

## Run all checks

```bash
ruff check bigbucks tests
ruff format --check bigbucks tests
mypy bigbucks
pip-audit -r requirements.txt
pytest --cov=bigbucks --cov-report=term-missing
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run build
cd frontend && npx astryx doctor --built .
```

GitHub Actions runs the same checks on Python 3.15. Dependabot watches Python
packages and GitHub Actions.

## Test coverage

The suite covers:

- Hand-computed portfolio-return and Sharpe examples.
- Frontier constraints, minimum-variance behavior, and invalid covariance input.
- Compounding precision and invalid price gaps.
- Atomic all-or-nothing ledger behavior.
- Authentication, authorization, CSRF, throttling, and session invalidation.
- Input validation and security headers.
- Market-data parser behavior.
- JSON API authentication, portfolio, quote, comparison, trade, metrics,
  history, account, and admin contracts used by the Astryx interface.

A passing suite does not prove visual quality. For browser-visible changes,
perform the manual smoke test below.

## Manual smoke test

1. Start the app locally with fixture data.
2. Sign in as `alice`.
3. Make a small valid trade and confirm cash, holdings, and journal consistency.
4. Reject an invalid trade and confirm the ticket explains the problem.
5. Open **Metrics** and confirm all tables and charts render with bounded sizes.
6. Open **Markets** and confirm quote and comparison charts render.
7. Open **Account** and confirm forms require the current password.
8. Sign out with the POST logout control.
9. Sign in as `admin` and inspect system metrics.
10. Check the browser console for JavaScript or Content Security Policy errors.

Record screenshots or a short video when changing user-visible behavior.

## Debugging

Run the development server with:

```bash
flask --app bigbucks run --debug
```

Use `BIGBUCKS_DATABASE` to point at a temporary database while reproducing a
problem. Do not run `init-db` against a database you need; it is destructive.

For analytics problems, first inspect the input price matrix: dates, positive
prices, overlap count, variance, and covariance conditioning. Most frontier
absence is caused by insufficient overlap, constant series, or singular sample
covariance rather than by chart rendering.
