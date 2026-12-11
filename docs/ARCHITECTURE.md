# Architecture

## 1. Request lifecycle

```text
HTTP request
   │
   ▼
Flask (create_app)
   ├── config from FLASK_ENV + environment
   ├── extensions: db, login, csrf, socketio, migrate
   ├── blueprints: auth, main, client, provider, chat, admin
   └── before/after hooks: login loader, nav badge, security headers
   │
   ▼
Blueprint view
   ├── role / ownership guard (security.py)
   ├── WTForms validation (forms.py)
   ├── SQLAlchemy query / mutation (models.py)
   └── render_template (Jinja, Bootstrap 5)
   │
   ▼
Response (HTML, redirect, JSON for /healthz)
```

`run.py` creates the development app and runs it through Flask-SocketIO;
`wsgi.py` creates a production app for a WSGI server. Both call the same
`create_app` factory.

## 2. Blueprints

| Blueprint | Prefix | Responsibility |
| --- | --- | --- |
| `auth` | none | register, login, logout, password reset, profile |
| `main` | none | public home, catalog, course detail, provider profile |
| `client` | `/dashboard` | enrollment, materials, wishlist, reviews |
| `provider` | `/provider` | course/material CRUD, student list |
| `chat` | none (`/messages`) | inbox, thread, Socket.IO events |
| `admin` | `/admin` | users, courses, reports |

Blueprints are imported before `socketio.init_app` so the `@socketio.on`
handlers in `chat.py` are attached at initialization time.

## 3. Data model

```text
User 1 ─── * Course 1 ─── * CourseMaterial 1 ─── * MaterialAccess
  │            │                                        │
  │            ├── * Enrollment * ──────────────────────┘ (client)
  │            ├── * Review      *
  │            ├── * Wishlist    *
  │            └── * Message     * (sender / recipient)
  │
  └── * Enrollment, Review, Wishlist, Message, MaterialAccess
```

Key constraints:

- `users.email` is unique and indexed.
- `enrollments (client_id, course_id)` is unique.
- `reviews (client_id, course_id)` is unique, and `rating` is constrained to 1–5.
- `wishlist (client_id, course_id)` is unique.
- `material_access (material_id, client_id)` is unique and stores `access_count`.
- Foreign keys use `ON DELETE CASCADE` for course/user cleanup; SQLite enables
  `PRAGMA foreign_keys=ON` per connection in `extensions.py`.

`MaterialAccess` is deliberately a separate table instead of a counter on the
material so limits are per learner and survive session changes.

## 4. Authorization matrix

| Capability | Guest | Client | Provider | Admin |
| --- | --- | --- | --- | --- |
| Browse catalog / course detail | ✅ | ✅ | ✅ | ✅ |
| View unpublished course | ❌ | ❌ | owner only | ✅ |
| Enroll / wishlist / review | ❌ | ✅ | ❌ | ❌ |
| Open course materials | ❌ | enrolled only | ❌ | ❌ |
| Provider dashboard / course CRUD | ❌ | ❌ | owner only | ❌ |
| Chat | ❌ | enrolled threads | owned-course threads | ❌ |
| Admin area | ❌ | ❌ | ❌ | ✅ |

Enforcement lives in `app/security.py` (`roles_required`,
`owned_course_or_404`, `is_enrolled`) and in each view. Templates hide actions,
but the server never relies on that.

## 5. Material access flow

```text
GET /dashboard/materials/<id>
  ├── material exists?                  no → 404
  ├── client enrolled in material.course? no → 403
  ├── load or create MaterialAccess row
  ├── count >= MATERIAL_ACCESS_LIMIT?   yes → 403 access_limit.html
  ├── count += 1, last_accessed_at = now, commit
  └── link material → 302 to external URL
      text material → render content with remaining views
```

The old prototype checked `access_count` before creating the record, so the
first view never decremented the remaining quota. The current flow creates the
record first and enforces the limit before releasing content.

## 6. Messaging

### HTTP

`GET/POST /messages/<course_id>/<other_id>` resolves a thread with
`_resolve_thread`:

- Provider: `current_user.id == course.provider_id` and `other` must be enrolled
  in that course.
- Client: `current_user.id` must be enrolled in the course and `other` must be the
  course provider.
- Admin: rejected with 403 (admins moderate, they do not participate).
- Anyone else: 403, never a silent fallback.

Reading a thread marks incoming messages as read; the navbar shows an unread
count from a context processor.

### Socket.IO

Room name: `thread:<course_id>:<client_id>`.

1. The browser connects; `connect` rejects anonymous users.
2. `join_thread` re-runs `_resolve_thread` before joining the room.
3. `send_message` validates length (1–2000), re-runs the authorization check,
   persists the message, and emits `new_message` to the room.
4. The JavaScript client falls back to the normal HTML form if the socket is not
   connected.

Socket events are same-origin by default (`cors_allowed_origins=None`) and always
re-check membership; they do not trust the room name supplied by the browser.

## 7. Configuration and database portability

- `Config` reads environment variables at import time; `build_database_uri()`
  prefers `DATABASE_URL`, then `MYSQL_*`, then `sqlite:///skillshare.db`.
- SQLite stores the database in Flask's `instance/` directory, which is ignored by
  git.
- Types are portable (`String`, `Text`, `Integer`, `Numeric`, `Boolean`,
  `DateTime`); timestamps are naive UTC for consistent comparisons on both engines.
- `TestingConfig` uses `TEST_DATABASE_URL` when provided, so CI can run the same
  suite against MySQL.
- The initial Alembic revision is committed under `migrations/versions/`.

## 8. Error handling and headers

- 400 (including CSRF), 403, 404, and 500 render dedicated templates.
- The 500 handler rolls back the session and logs the exception with a stack
  trace; the browser never sees raw exception text.
- Every response gets `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.

## 9. Testing strategy

- `tests/conftest.py` builds the app in testing mode against in-memory SQLite and
  creates/drops the schema per test.
- Factories in `tests/helpers.py` return IDs, avoiding detached ORM instances.
- Tests cover happy paths, negative authorization cases, limits, CSRF, CLI
  commands, redirect safety, and Socket.IO authorization.
- `TEST_DATABASE_URL` lets the same suite target MySQL in CI.

## 10. Extension points

- Swap the mailer for a transactional email provider by editing `app/mailer.py`.
- Add Redis as a Socket.IO message queue and run a dedicated socket worker.
- Introduce Argon2 by changing `set_password`/`check_password`; stored hashes
  already carry an algorithm prefix.
- Add payments behind `client.enroll` and record a real transaction reference.
