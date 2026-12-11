# Security notes

This document records what the rebuild changed, how the controls work, and what
is still intentionally out of scope for a portfolio demo.

## 1. Assets

- Account credentials and session cookies
- Course materials that should only be visible to enrolled clients
- Private messages between providers and clients
- Administrative capabilities (roles, course visibility, user deletion)
- The `SECRET_KEY`, database credentials, and SMTP credentials

## 2. Fixes relative to the legacy prototype

| Legacy issue | Impact | Current control |
| --- | --- | --- |
| `set_password` stored raw text | Full account takeover from a database leak | `generate_password_hash` (scrypt), salted hashes, `check_password_hash` |
| `check_password` compared raw strings | Same, plus timing differences | Constant-time verification inside Werkzeug; plaintext legacy rows use `hmac.compare_digest` once, then upgrade |
| `SECRET_KEY = 'your_secret_key_here'` | Forged sessions and reset tokens | Environment variable; production startup fails if missing; development generates an ephemeral key |
| `debug=True` in the app | Interactive debugger / code execution exposure | Debug only in `DevelopmentConfig`; production sets `DEBUG=False` |
| CSRF missing on plain forms | Forged enrollments, deletes, role changes | Global `CSRFProtect`; all mutations are POST with tokens |
| No ownership checks | Providers could edit/delete each other's courses | `owned_course_or_404` and explicit provider checks |
| Material IDOR | Any logged-in user could open any material by ID | Enrollment for the exact course is required |
| First view did not decrement the counter | Broken access limits | Record created and incremented before content is returned |
| Raw exception text flashed | Information disclosure | Generic error templates; details only in server logs |
| No role separation | Clients could reach provider/admin pages | `roles_required`, an admin `before_request`, and template-level hiding |
| Open redirect via `next` | Phishing | `safe_next_url` restricts to the current host |
| Account enumeration in password reset | Privacy leak | Identical response for known and unknown emails |
| Weak session defaults | Cookie theft / CSRF exposure | `HttpOnly`, `SameSite=Lax`, `Secure` in production |

Legacy data remains usable: a plaintext password is accepted once, then replaced
with a hash in the same login transaction. `flask hash-passwords` performs the
migration in bulk for deployments that prefer an offline cutover.

## 3. Authentication and sessions

- Passwords: minimum 8 characters (server-side and in the form), confirmed twice
  at registration and reset.
- Login failures return a generic message; disabled accounts are rejected before
  a session is created.
- `remember` cookies follow the same `HttpOnly`/`SameSite`/`Secure` settings as
  the session cookie.
- Logout is POST-only and CSRF-protected.
- Session cookies are signed with `SECRET_KEY`; rotating the key invalidates all
  sessions (expected).

## 4. Authorization rules

- `roles_required(*roles)` aborts 403 for authenticated users without the role and
  redirects anonymous users to login.
- Provider mutations resolve the course through `owned_course_or_404`; material
  deletion checks `material.course.provider_id`.
- Client material/review routes require an `Enrollment` row for that course.
- Chat authorization is re-evaluated on every HTTP request and every socket
  event; the room name is never trusted.
- Admins cannot delete, disable, or demote their own account, preventing a
  single-click lockout.
- Seed/demo data is clearly fictional and never contains real personal data.

## 5. CSRF

`CSRFProtect` is initialized globally. Every form rendered with Flask-WTF includes
`form.hidden_tag()`, and hand-written forms include
`<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.
The test suite verifies three cases: token rendered, POST without token → 400,
POST with a valid token → accepted.

The Socket.IO client relies on browser same-origin policy plus the mandatory
`connect` authentication and per-event membership checks. If cross-origin sockets
are ever enabled, add an explicit origin allow-list and an event-level token.

## 6. Password reset

1. The user submits an email.
2. The response is identical whether or not the account exists.
3. For a known, active account, `URLSafeTimedSerializer` signs the email with the
   app secret and a dedicated salt.
4. The link expires after `RESET_TOKEN_MAX_AGE` (default one hour).
5. Invalid or expired tokens redirect to the request form with a generic message.
6. A successful reset writes a new hash and redirects to login.

Without SMTP configuration the link is written to the application log, which keeps
local development and tests self-contained. Configure `MAIL_*` for real delivery.

## 7. Input validation and output handling

- WTForms validates required fields, lengths, email syntax, numeric ranges, role
  choices, material link schemes, and password confirmation server-side.
- Material links must start with `http://` or `https://`; text is rendered escaped
  by Jinja.
- Query parameters are parsed with type coercion (`type=int`, `type=float`) and
  clamped (`page >= 1`).
- Search terms are passed as bound parameters through SQLAlchemy; there is no
  string-built SQL.
- Templates auto-escape by default; the only `style` usage is static.

## 8. Error handling and headers

- 400/403/404/500 pages contain no stack traces, SQL, or account details.
- The 500 handler rolls back the session and logs the exception.
- Response headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`, and a restrictive
  `Permissions-Policy`.
- `/healthz` returns only `{"status": "ok"}`.

## 9. Deployment checklist

- [ ] Set `FLASK_ENV=production` and a long random `SECRET_KEY`.
- [ ] Use MySQL/PostgreSQL with a least-privilege database user.
- [ ] Terminate TLS at a proxy and set `SESSION_COOKIE_SECURE=true`.
- [ ] Run `flask --app wsgi.py db upgrade` before starting workers.
- [ ] Configure SMTP and verify reset delivery.
- [ ] Replace demo accounts and data.
- [ ] Run one Socket.IO worker (or add a Redis message queue).
- [ ] Add rate limiting for login, registration, reset, and messaging.
- [ ] Back up the database and monitor application logs.
- [ ] Add a Content-Security-Policy that matches your CDN/asset choices.

## 10. Residual risks / out of scope

- **View counter on GET.** Opening a material is a GET that increments a per-user
  counter. A cross-site request could consume a victim's quota, but cannot read
  content or affect other users. Moving the counter to a POST + short-lived signed
  content URL would remove even that nuisance.
- **No rate limiting.** Brute-force protection is expected from a reverse proxy or
  an extension such as Flask-Limiter before public deployment.
- **No email verification or 2FA.** Accounts are usable immediately after
  registration.
- **No CSP.** Bootstrap and Socket.IO are loaded from CDNs; a policy should be
  added alongside production asset hosting.
- **Demo payments.** Enrollment records a price only; there is no gateway,
  receipt, refund, or tax handling.
- **Threading Socket.IO.** Suitable for a single process or local demo; horizontal
  scaling needs a message queue.
- **Password policy.** Length is enforced, but breached-password checks and
  rotation policies are not.

## 11. Reporting a problem

This is a portfolio project. If you find a vulnerability, open a private security
advisory or contact the maintainer rather than filing a public issue with exploit
details.
