# SkillShare — Skill Sharing Platform

A portfolio-ready Flask application where independent providers publish practical
courses and clients discover, enroll in, and complete them. It includes role-based
dashboards, course and material management, wishlists, reviews, real-time messaging,
and an administrator reporting area.

The project began as a small Flask prototype that stored passwords in plaintext and
had no CSRF protection, tests, or documentation. This version rebuilds it around an
application factory, SQLAlchemy models, Flask-WTF forms, and an explicit security
model — while keeping the original feature set and Bootstrap 5 interface.

> **Demo project.** Enrollments simulate a purchase and record a price; no payment
> gateway is connected and no real money moves.

---

## Highlights

| Area | What is implemented |
| --- | --- |
| Accounts | Registration, login, logout (POST + CSRF), profile editing, password change, time-limited password reset |
| Roles | `client`, `provider`, and `admin` with separate dashboards and server-side checks |
| Catalog | Public home page, search, category/level/price filters, sorting, pagination |
| Courses | Provider CRUD, publish/hide toggle, ownership checks on every mutation |
| Materials | Link and text materials; access limited per client; enrollment enforced before viewing |
| Learning | Enrollment, "my learning" dashboard, wishlist, reviews with one review per client per course |
| Messaging | Course-scoped conversations between a provider and an enrolled client; HTTP fallback plus Socket.IO live delivery |
| Admin | Platform metrics, user search/create/role/disable/delete, course moderation, aggregate reports |
| Quality | 100+ pytest tests, CSRF tests, SQLite + MySQL support, committed Alembic migration, GitHub Actions CI |

---

## Tech stack

- **Python 3.11+ / Flask 3**
- **SQLAlchemy 2 + Flask-SQLAlchemy**, SQLite by default, MySQL via environment variables
- **Flask-Login** for sessions, **Flask-WTF** for forms and CSRF, **Werkzeug** for password hashing
- **Flask-SocketIO** (threading mode for local development)
- **Flask-Migrate / Alembic** for schema migrations
- **Bootstrap 5.3** with Bootstrap Icons; no frontend build step
- **pytest** and **pytest-cov**

---

## Quick start (SQLite)

```bash
git clone <your-fork-url> skillshare
cd skillshare

python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env
```

Generate a secret key and put it in `.env`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Then create the schema and load demo data:

```bash
flask --app run.py db upgrade
flask --app run.py seed-demo
python run.py
```

Open <http://127.0.0.1:5000>. The app also works with the shortcut
`flask --app run.py init-db` instead of migrations when you do not need versioned
schema changes.

### Demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Admin | `admin@example.com` | `AdminPass123!` |
| Provider | `maya@example.com` | `ProviderPass123!` |
| Provider | `rafi@example.com` | `ProviderPass123!` |
| Client | `nadia@example.com` | `ClientPass123!` |

These credentials are fictional and only exist after `seed-demo`. Change or remove
them before deploying anything publicly.

---

## MySQL

Create a database and user, then choose one of two configuration styles in `.env`:

```dotenv
# Option A: one URL
DATABASE_URL=mysql+pymysql://skillshare:change-me@127.0.0.1:3306/skillshare?charset=utf8mb4

# Option B: discrete settings
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=skillshare
MYSQL_PASSWORD=change-me
MYSQL_DATABASE=skillshare
```

`mysql://` URLs are rewritten to `mysql+pymysql://` automatically. Apply the schema
with `flask --app run.py db upgrade` and seed with `flask --app run.py seed-demo`.

To run the test suite against MySQL:

```bash
TEST_DATABASE_URL="mysql+pymysql://skillshare:change-me@127.0.0.1:3306/skillshare_test?charset=utf8mb4" pytest
```

---

## Tests

```bash
pytest
pytest --cov=app --cov-report=term-missing
```

Coverage includes registration and login, password hashing and legacy-password
upgrade, role separation, ownership checks, enrollment, material access limits,
wishlist toggling, review creation/update, messaging over HTTP and Socket.IO, admin
operations, CSRF enforcement, configuration parsing, CLI commands, and redirect
safety.

GitHub Actions runs the suite on Python 3.11 and 3.12 with SQLite, plus a MySQL 8
job. The workflow lives in `.github/workflows/ci.yml`.

---

## Security model

The original prototype had several critical issues. This build addresses them
explicitly:

| Risk | Mitigation |
| --- | --- |
| Plaintext passwords | `generate_password_hash` (scrypt by default); legacy plaintext rows are verified once and transparently rehashed on login. `flask hash-passwords` migrates rows in bulk. |
| Hard-coded secret / debug mode | `SECRET_KEY` comes from the environment; production refuses to start without it; debug defaults off in production. |
| Missing CSRF | `CSRFProtect` is global; every state-changing route is POST and every form carries a token. |
| Broken access control | `roles_required`, `owned_course_or_404`, enrollment checks, and participant checks on chat threads. |
| Material IDOR | Viewing a material requires an `Enrollment` for that exact course; responses fail closed with 403. |
| Access-counter bug | The first open now creates and increments the record; the limit is enforced before content is released. |
| Open redirects | `safe_next_url` only accepts same-host relative targets. |
| Account enumeration | Forgot-password always returns the same response; login errors are generic. |
| Unsafe error output | Flask error handlers log details server-side and render generic pages; no exception text is flashed. |
| Session hardening | `HttpOnly`, `SameSite=Lax`, secure cookies in production, `X-Frame-Options: DENY`, `nosniff`, referrer policy. |
| Admin lockout | Admins cannot delete, disable, or demote their own account. |

See [`docs/SECURITY.md`](docs/SECURITY.md) for the full write-up and remaining
hardening ideas.

---

## Configuration

All settings are environment variables; `.env` is loaded by the application factory
when present.

| Variable | Default | Purpose |
| --- | --- | --- |
| `FLASK_ENV` | `development` | `development`, `testing`, or `production` |
| `SECRET_KEY` | generated in dev | Session and reset-token signing key |
| `DATABASE_URL` | — | Full SQLAlchemy URL, wins over MySQL settings |
| `MYSQL_HOST` / `MYSQL_PORT` / `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DATABASE` | — | Build a MySQL URL |
| `TEST_DATABASE_URL` | in-memory SQLite | Test database override |
| `SESSION_COOKIE_SECURE` | `false` | Set `true` behind HTTPS |
| `MATERIAL_ACCESS_LIMIT` | `3` | Opens allowed per material per client |
| `RESET_TOKEN_MAX_AGE` | `3600` | Reset link lifetime in seconds |
| `ITEMS_PER_PAGE` | `9` | Catalog page size |
| `MAIL_*` | suppressed | SMTP delivery for reset emails; without it the link is logged |

---

## Project structure

```text
app/
  __init__.py        application factory, error handlers, security headers
  config.py          environment-driven configuration
  extensions.py      db, login manager, CSRF, Socket.IO, migrations
  models.py          User, Course, CourseMaterial, MaterialAccess,
                     Enrollment, Wishlist, Review, Message
  security.py        role decorators, ownership/enrollment helpers, safe redirects
  forms.py           WTForms definitions with server-side validation
  mailer.py          SMTP delivery with a logging fallback
  cli.py             init-db, seed-demo, hash-passwords
  auth.py            registration, login, reset, profile
  main.py            public catalog and provider profiles
  client.py          enrollment, materials, wishlist, reviews
  provider.py        course/material CRUD, students
  admin.py           users, courses, reports
  chat.py            inbox/thread HTTP routes and Socket.IO handlers
  templates/         Bootstrap 5 Jinja templates by area
  static/            CSS and the chat client
migrations/          Alembic environment and initial schema
tests/               pytest suite
docs/                architecture and security notes
run.py               development server (Socket.IO aware)
wsgi.py              production WSGI entry point
```

More detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Routes at a glance

| Area | Routes |
| --- | --- |
| Public | `/`, `/courses`, `/courses/<id>`, `/providers/<id>`, `/healthz` |
| Auth | `/register`, `/login`, `/logout` (POST), `/forgot-password`, `/reset-password/<token>`, `/profile`, `/profile/password` |
| Client | `/dashboard`, `/dashboard/courses`, `/dashboard/enroll/<id>` (POST), `/dashboard/courses/<id>/materials`, `/dashboard/materials/<id>`, `/dashboard/wishlist`, `/dashboard/wishlist/<id>/toggle` (POST), `/dashboard/courses/<id>/review` |
| Provider | `/provider`, `/provider/courses/new`, `/provider/courses/<id>/edit`, `/provider/courses/<id>/delete` (POST), `/provider/courses/<id>/toggle-publish` (POST), `/provider/courses/<id>/materials`, `/provider/courses/<id>/materials/new`, `/provider/materials/<id>/edit`, `/provider/materials/<id>/delete` (POST), `/provider/courses/<id>/students` |
| Chat | `/messages`, `/messages/<course_id>/<other_id>` (GET/POST) |
| Admin | `/admin`, `/admin/users`, `/admin/users/new`, `/admin/users/<id>/role` (POST), `/admin/users/<id>/toggle-active` (POST), `/admin/users/<id>/delete` (POST), `/admin/courses`, `/admin/courses/<id>/toggle-publish` (POST), `/admin/courses/<id>/delete` (POST), `/admin/reports` |

---

## Design decisions

- **Application factory + blueprints** keep imports explicit and make testing with a
  different configuration trivial.
- **Simulated checkout.** `Enrollment.price_paid` records the list price at enrollment
  time; nothing integrates with a payment provider.
- **Access counters are per `(material, client)`** with a unique constraint, so a client
  cannot reset a limit by opening a new browser session.
- **Course-scoped chat** avoids a general-purpose inbox: a thread always pairs the
  course provider with one enrolled client, which makes authorization simple and
  auditable.
- **Werkzeug hashing** keeps dependencies minimal while providing salted, adaptive
  hashes. Argon2 could be added later without changing the model.
- **SQLite first, MySQL compatible.** Portable column types and a per-connection
  foreign-key pragma keep behaviour consistent across both.

---

## Limitations and next steps

- Email is optional; without SMTP the reset link is written to the application log.
- Socket.IO runs in `threading` mode locally. For multi-worker production use a
  message queue (for example Redis) and a single Socket.IO worker tier.
- No file uploads: materials are links or text, which keeps storage and scanning out
  of scope.
- No rate limiting or email verification yet; both are recommended before a public
  launch.
- Add a license before publishing. The original repository did not include one.

---

## License

No license has been declared for this repository. Add one before distributing or
reusing the code.
