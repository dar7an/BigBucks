# Security

- **Identity**: email + password (10–256 chars), hashed with Werkzeug's default
  scrypt. No seeded or demo accounts exist in any environment. Email input is
  length-limited and rejects control characters.
- **Sessions**: login issues a random 256-bit token stored in the signed,
  HTTP-only, `SameSite=Lax` Flask cookie; only its SHA-256 is stored in
  `user_sessions`. Login, registration, and logout rotate the cookie session.
  Logout deletes the row. Expired rows are rejected even if the signed cookie
  itself has not expired. Password change revokes every other session; password
  reset and account deletion revoke all. Sessions expire after
  `SESSION_LIFETIME_DAYS`. Cookies are `Secure` in production.
- **CSRF**: Flask-WTF on every state-changing request; the SPA sends
  `X-CSRFToken` from `/api/v2/auth/me` or a rotated login/register/logout
  response.
- **Throttling**: 5 failed logins per email+IP within 15 minutes lock that pair
  for 15 minutes. Reset requests are limited to 3 per email per 15 minutes.
  Login does a password-hash check even for unknown emails to blunt timing
  enumeration. Throttles live in the database, so they hold across workers;
  rows are locked while counters are updated.
- **Password reset**: single-use 256-bit tokens, stored hashed, expire after
  `PASSWORD_RESET_TTL_MINUTES`. Creating a new token invalidates prior unused
  tokens, and consumption locks the token row so concurrent use succeeds only
  once. Request responses never reveal whether an email exists. Reset mail is
  sent outside the request path so SMTP latency cannot enumerate accounts.
  Links are only emailed over SMTP; the console backend is refused in
  production. Production may explicitly use `MAIL_BACKEND=disabled`, in which
  case password reset is unavailable rather than silently insecure.
- **Headers**: CSP (`default-src 'self'`), `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS when secure cookies
  are enabled, and `Cache-Control: no-store` on API responses.
- **Ledger integrity**: integer arithmetic only; a database trigger rejects
  updates to `ledger_entries`; per-user row locks serialize orders; order cash
  rounding is conservative (buy ceil, sell floor); idempotency keys are unique
  per user. Units of work fail fast if asked to commit unrelated pending ORM
  state instead of masking transaction-boundary bugs.
- **Market-data boundaries**: provider outputs are validated before caching;
  orders require fresh quotes; development providers are refused in production.
  Provider network errors are logged without secrets or response bodies.
- **CSV export**: cells beginning with `= + - @` are prefixed to prevent
  spreadsheet formula injection.
- **Config**: production refuses weak secrets, SQLite or any non-Postgres
  database, development market-data providers, insecure cookies, console mail,
  and non-HTTPS password-reset links.
- **Logging**: application logs include operational errors and provider failure
  categories, not API keys, passwords, session tokens, reset tokens, or email
  bodies. SQLAlchemy is configured with hidden statement parameters. The explicit
  development-only console mail backend is the exception: it prints the full
  unsent email, including the reset link, so local password reset remains usable.
