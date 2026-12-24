# Smart Queue Management System

A TYBSc Computer Science Semester 6 mini-project for a web-based queue
management system. The application has a responsive Bootstrap 5 user panel
backed by a Flask JSON API, SQLite, session authentication, and modular
Blueprints.

## Included functionality

The user panel includes registration and sign-in, a dashboard, service
selection, token booking, token history, and live queue status. The protected
admin dashboard provides user and token tables, service/counter management,
queue controls, priority management, and daily/monthly reports.

## Project structure

```text
smart-queue-management-system/
├── app.py
├── config.py
├── database.py
├── routes/
│   ├── auth.py
│   ├── admin.py
│   ├── counters.py
│   ├── dashboard.py
│   ├── pages.py
│   ├── queue.py
│   ├── reports.py
│   ├── services.py
│   ├── tokens.py
│   └── common.py
├── requirements.txt
├── README.md
├── database/
│   └── smart_queue.sql
├── static/
│   ├── css/user-panel.css
│   ├── css/admin-dashboard.css
│   ├── js/user-panel.js
│   ├── js/admin-dashboard.js
│   ├── images/
├── templates/
│   ├── base.html
│   ├── auth/login.html
│   ├── auth/admin_login.html
│   ├── auth/register.html
│   ├── admin/dashboard.html
│   ├── errors/forbidden.html
│   ├── book_token.html
│   ├── dashboard.html
│   ├── live_queue.html
│   ├── services.html
│   └── token_history.html
└── tests/
    └── test_api.py
```

Each file in `routes/` owns a Flask Blueprint. `database.py` provides a
per-request SQLite connection and transaction helpers. Templates and static
assets implement the user-facing panel; Bootstrap 5 is loaded from its CDN.

## Requirements

- Python 3.10 or later
- SQLite 3.31 or later (included with supported Python versions)
- Visual Studio Code with the Python extension

## Run in VS Code

1. Open the project folder in VS Code (**File → Open Folder**).
2. Open the integrated terminal (**Terminal → New Terminal**).
3. Create and activate a virtual environment:

   **Windows PowerShell**

   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   **macOS/Linux**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

4. In VS Code, select the `.venv` interpreter using **Python: Select
   Interpreter** from the Command Palette.
5. Install the Python dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

6. Configure the secret key and SQLite database file. Generate a fresh secret
   key; do not commit it.

   **Windows PowerShell**

   ```powershell
   $env:SECRET_KEY = (py -c "import secrets; print(secrets.token_hex(32))")
   $env:DATABASE_PATH = "instance/smart_queue.sqlite3"
   $env:SESSION_COOKIE_SECURE = "0"
   ```

   **macOS/Linux**

   ```bash
   export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
   export DATABASE_PATH="instance/smart_queue.sqlite3"
   export SESSION_COOKIE_SECURE="0"
   ```

   `SESSION_COOKIE_SECURE=0` is for local HTTP development only. Use HTTPS
   and leave secure cookies enabled in production. Keep the environment
   variables in your shell/secret manager; never put real credentials in code.
7. Initialize the schema and apply its migrations:

   ```bash
   flask --app app init-database
   ```
8. Create the initial administrator. This command securely prompts for a
   password and provisions the disabled sample admin if using its sample
   email:

   ```bash
   flask --app app create-admin
   ```

9. Start the Flask development server:

   ```bash
   python app.py
   ```

10. Open `http://127.0.0.1:5000/admin/login` to sign in as the provisioned
    administrator. The dashboard is at `http://127.0.0.1:5000/admin`.
11. Open `http://127.0.0.1:5000/login` to sign in or
    `http://127.0.0.1:5000/register` to create an account. The API health
    check is at `/health`.

The development server is intended for local development only. Do not use it
as a production server.

## Configuration

`config.py` reads `SECRET_KEY` and `DATABASE_PATH` from the process environment.
`DATABASE_PATH` defaults to `instance/smart_queue.sqlite3`. Direct development
execution with `python app.py` generates a temporary secret if one is missing;
the temporary key invalidates sessions on restart, so configure a persistent
secret for regular use. Direct HTTP development also defaults
`SESSION_COOKIE_SECURE` to `0`; set it to `1` when serving over HTTPS.
Set `FLASK_DEBUG=1` only for local development.
Session cookies are HTTP-only and SameSite=Lax.

`database.py` reuses one connection per Flask request, closes it during
teardown, and provides a transaction context manager. Database exceptions are
logged server-side and returned as generic JSON errors.

## API outline

All endpoints use JSON. State-changing requests (`POST`, `PATCH`) require a
CSRF token: first call `GET /api/auth/csrf`, retain its session cookie, then
send the returned token in the `X-CSRFToken` header. Keep the cookie between
requests. Registration and login rotate the session and return a fresh
`csrf_token`; use it for subsequent state-changing requests. Authenticated
requests use the Flask session cookie.

The customer pages are `/register`, `/login`, `/dashboard`, `/services`,
`/book-token`, `/history`, `/live-queue`, `/live-display`, `/service-info`,
`/help`, and `/about`. Administrator pages include `/admin`, `/operator`,
`/verify-token`, and `/admin/analytics`. Forms submit JSON to these
backend endpoints using the session cookie and CSRF header. Live status
refreshes every ten seconds while the selected token is waiting or serving.
Wait estimates use completed token durations from the previous 30 days; the
panel shows that an estimate is unavailable until real history exists rather
than displaying a fabricated wait.

Each token has an owner-authenticated QR image at
`GET /api/tokens/<id>/qr`. The QR contains only a signed token verification
reference, not user information. Administrators can scan it in Queue control
or submit the reference to `POST /api/queue/verify`; the backend verifies the
signature and confirms the token record exists before returning its status.

| Area | Routes |
|---|---|
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/csrf` |
| Admin auth | `POST /api/admin/login`, `POST /api/admin/logout` |
| Admin dashboard | `GET /admin`, `GET /admin/login`, `GET /api/admin/summary`, `GET /api/admin/users`, `GET /api/admin/tokens` |
| Dashboard | `GET /api/dashboard` |
| Services | `GET /api/services`, `GET /api/services/<id>`, admin `GET /api/services/admin`, `POST /api/services`, `PATCH /api/services/<id>`, `DELETE /api/services/<id>` (archives) |
| Counters | `GET /api/counters`, admin `GET /api/counters/admin`, `POST /api/counters`, `PATCH /api/counters/<id>`, `DELETE /api/counters/<id>` (archives) |
| Tokens | `POST /api/tokens`, `GET /api/tokens`, `GET /api/tokens/history`, `GET /api/tokens/<id>/status`, `GET /api/tokens/<id>/qr`, `PATCH /api/tokens/<id>/cancel`, admin `GET /api/admin/tokens/history` |
| Queue | Public `GET /api/queue/display`; admin `GET /api/queue`, `POST /api/queue/next`, `POST /api/queue/verify`, `POST /api/queue/tokens/<id>/recall`, `PATCH /api/queue/tokens/<id>/status`, `PATCH /api/queue/tokens/<id>/priority` |
| Reports | Admin `GET /api/reports?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD` |

Users can only access their own tokens/history and create normal-priority
tokens. Administrators assign senior/emergency priority and operate counters.
Queue transitions are validated; token numbers are allocated inside a serialized
SQLite write transaction, with unique constraints as a final concurrency guard.

All admin dashboard pages and management APIs verify the active account's
administrator role. The admin login page is available at `/admin/login`;
regular user sessions receive a forbidden response when requesting the
dashboard or admin APIs. Services and counters are archived rather than
physically deleted, preserving their associated token history. Run automated
tests from the project root with `python -m unittest discover -s tests`.

## Starter database schema

`database/smart_queue.sql` creates the queue tables, sample services, and a
disabled sample administrator record in the SQLite database file. The
administrator has no password hash and cannot log in until `flask --app app create-admin`
provisions a secure hash and activates the account.

### Moving data from MySQL

The one-time `migrate-mysql-data` command copies the supported application
tables into a **new** SQLite database file. It requires `MYSQL_HOST`,
`MYSQL_USER`, and `MYSQL_DATABASE` for the legacy source; `MYSQL_PORT` defaults
to `3306` and `MYSQL_PASSWORD` defaults to an empty string. `DATABASE_PATH`
selects the destination. The command refuses to overwrite an existing
destination and publishes the new file only after the copy and integrity
checks succeed. For this path, use a fresh `DATABASE_PATH` and run this command
instead of `init-database`; do not initialize the destination first.

```bash
export MYSQL_HOST="127.0.0.1"
export MYSQL_PORT="3306"
export MYSQL_USER="root"
export MYSQL_PASSWORD="your_mysql_password"
export MYSQL_DATABASE="smart_queue_db"
export DATABASE_PATH="instance/smart_queue.sqlite3"
flask --app app migrate-mysql-data
```

Back up the source database first. Keep its credentials private and unset the
legacy `MYSQL_*` variables after migration; the application itself uses SQLite.

### Tables and relationships

- **users** stores customer and administrator identity details. Password hashes
  are nullable only to allow the disabled, unprovisioned sample admin; an
  active account must have a password hash.
- **admins** grants an existing user an administrator role. Each user can have
  at most one admin record; deleting a user removes that role record.
- **services** lists the queueable services, such as general enquiries and fee
  payment.
- **counters** represents service desks. Each counter belongs to one service;
  its service-scoped code and name must be unique.
- **tokens** stores queue entries, their service/date/number, optional user and
  serving counter, priority (`normal`, `senior`, or `emergency`), status, and
  lifecycle timestamps. A unique key prevents duplicate token numbers within
  one service and date. A generated-column unique key prevents a registered
  user from having more than one `waiting` or `serving` token for the same
  service; anonymous walk-ins are not deduplicated. When a user requests a
  token on a later service date, their earlier active token is marked cancelled
  and that transition is recorded in queue history.
- **queue_history** records token events and the resulting status, optional
  counter, and optional user who made the change. It references tokens,
  counters, and users; token history prevents deleting a referenced token.

`tokens.token_date` is the service's local business date and should be assigned
by the application. Allocate token numbers inside a transaction and handle a
duplicate-key error so concurrent requests cannot issue the same number.

### Password handling

Never store or insert a plain-text password. In Flask, generate and verify
password hashes with Werkzeug's `generate_password_hash` and
`check_password_hash` (included with Flask). Store only the generated value in
`users.password_hash`; never log it or return it to a client. The SQL seed uses
an inactive sample admin without a hash rather than a default password.
