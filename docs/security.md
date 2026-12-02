# Security

- **Identity**: email + password (≥ 10 chars), hashed with Werkzeug's default
  scrypt. No seeded or demo accounts exist in any environment.
- **Sessions**: login issues a random 256-bit token stored in the signed,
  HTTP-only, `SameSite=Lax` Flask cookie; only its SHA-256 is stored in
  `user_sessions`. Logout deletes the row. Password change revokes every other
  session; password reset and account deletion revoke all. Sessions expire after
  `SESSION_LIFETIME_DAYS`. Cookies are `Secure` in production.
- **CSRF**: Flask-WTF on every state-changing request; the SPA sends
  `X-CSRFToken` from `/api/v2/auth/me`.
- **Throttling**: 5 failed logins per email+IP within 15 minutes lock that pair
  for 1 minute. Reset requests are limited to 3 per email per 15 minutes.
  Login does a password-hash check even for unknown emails to blunt timing
  enumeration. Throttles live in the database, so they hold across workers.
- **Password reset**: single-use 256-bit tokens, stored hashed, expire after
  `PASSWORD_RESET_TTL_MINUTES`. Request responses never reveal whether an email
  exists. Links are only emailed over SMTP; the console backend is refused in
  production.
- **Headers**: CSP (`default-src 'self'`), `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS when served over
  HTTPS.
- **Ledger integrity**: integer arithmetic only; a database trigger rejects
  updates to `ledger_entries`; per-user row locks serialize orders;
  idempotency keys are unique per user.
- **CSV export**: cells beginning with `= + - @` are prefixed to prevent
  spreadsheet formula injection.
- **Config**: production refuses weak secrets, SQLite fallback, development
  market-data providers, insecure cookies, and console mail.
