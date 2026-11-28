# Security

BigBucks includes baseline controls expected of a small modern Flask
application. It remains a teaching application and must not be used for real
money or client financial data.

## Authentication and sessions

- Passwords are hashed with Werkzeug.
- Login failures are throttled per account.
- Unknown users receive constant-time password-check work to reduce timing
  differences.
- Session cookies are HTTP-only and SameSite.
- Secure cookies are the default in production.
- Logout is POST-only and protected by CSRF.
- Password changes invalidate other sessions.
- Email and password changes require the current password.

## Forms and input

- Flask-WTF validates CSRF tokens on forms.
- Redirect targets are restricted to safe local or same-host targets.
- Tickers, usernames, email addresses, passwords, and share quantities are
  validated at route boundaries.
- Trading is limited to positive whole-share quantities within a configured
  upper bound.
- Request bodies are size-limited.

## Database access

- SQL statements use parameters.
- Trade execution is atomic: cash, holdings, and journal rows commit together.
- SQLite constraints reject invalid quantities and prices at the storage layer.
- Vendor price rows are parsed and rejected when malformed, non-positive, or
  non-finite.

## Browser protections

Responses include a Content Security Policy and frame, referrer, and
permissions headers. JavaScript is same-origin. Chart.js is vendored locally,
so chart rendering does not depend on a third-party CDN or expose browsing
behavior to one.

## Secrets

`SECRET_KEY` is required in production. Alpha Vantage keys belong in environment
configuration or a secret manager, not in source control. `.env` files must not
be committed.

## Residual risk

The application does not provide hardened multi-tenant financial infrastructure.
Before using it beyond a controlled class environment, perform a deployment-
specific review of authentication policy, backups, monitoring, rate limiting at
the proxy, database concurrency, abuse handling, and incident response.
