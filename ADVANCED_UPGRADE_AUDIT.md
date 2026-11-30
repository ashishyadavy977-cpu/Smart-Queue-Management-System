# Smart Queue Management System - Advanced Upgrade Audit

## 1. Project Overview

The project is a Flask/MySQL smart queue management system for a small service
organization. It provides:

- Customer registration and login
- Administrator login and role-based authorization
- Active service and counter management
- Daily service token allocation
- Normal, senior, and emergency priority handling
- Token status transitions and queue history
- Public queue display
- Signed QR verification
- User dashboards, administrator dashboards, and reports

This report is a read-only pre-implementation audit. No application code,
database objects, tests, or existing configuration were modified.

## 2. Existing Technology Stack

| Area | Current technology |
|---|---|
| Backend | Python 3.10+, Flask 3.x |
| Data storage | MySQL 8.0.16+, InnoDB |
| Database driver | mysql-connector-python |
| Authentication | Flask signed session cookie and Werkzeug password hashes |
| Password/session security | Flask-WTF CSRF, HTTP-only cookies, configurable Secure cookie |
| Request format | JSON API; Jinja2 server-rendered pages |
| Frontend | HTML5, CSS, JavaScript, Bootstrap 5.3.3 |
| Charts | Chart.js 4.4.x from CDN |
| QR codes | `qrcode[pil]` |
| Signed references | `itsdangerous.URLSafeSerializer` |
| Font assets | Google Fonts CDN |
| Test framework | Python unittest |

`requirements.txt` does not currently include SMS, email, AI/ML, appointment,
feedback, or voice dependencies.

## 3. Existing Modules

### Backend

- `app.py`: creates the Flask app, validates configuration, registers
  blueprints, creates the CSRF extension, handles HTTP/database errors, and
  defines the `create-admin` CLI command.
- `config.py`: loads secret and MySQL settings from environment variables.
- `database.py`: creates a reusable MySQL connection per Flask application
  context and provides transaction and dictionary-cursor helpers.
- `routes/common.py`: validation helpers, JSON parsing, pagination, authentication,
  active-user checks, and administrator authorization.
- `routes/auth.py`: user registration, login, logout, and CSRF token retrieval.
- `routes/admin.py`: administrator summary, users, and token listing.
- `routes/dashboard.py`: customer and administrator dashboard data.
- `routes/services.py`: public and administrator service APIs.
- `routes/counters.py`: public and administrator counter APIs.
- `routes/tokens.py`: token booking, listing, live status, QR, history, and
  customer cancellation.
- `routes/queue.py`: public display, queue view, QR verification, calling,
  recall, status changes, and priority changes.
- `routes/reports.py`: date-bounded service and status reports.
- `routes/token_verification.py`: signed token verification-reference creation
  and validation.
- `routes/pages.py`: browser page routing and page-level authorization.

### Frontend

- `templates/base.html`: shared customer/navigation shell.
- `templates/admin/dashboard.html`: dedicated administrator shell.
- `templates/auth/register.html`: registration form.
- `templates/auth/login.html`: customer login form.
- `templates/auth/admin_login.html`: administrator login form.
- User-facing templates cover dashboard, services, token booking, history,
  live queue/display, service information, help, and about pages.
- Administrator-facing templates cover queue operations, QR verification,
  counter operation, and analytics.
- `static/js/user-panel.js`: common API/CSRF handling and user page interactions.
- `static/js/queue-pages.js`: public display and counter/operator interactions.
- `static/js/admin-dashboard.js`: administrator tables, forms, charts, QR,
  queue refresh, and report interactions.
- Bootstrap provides layout and modal behavior. JavaScript polls queue pages
  rather than using WebSockets.

## 4. Existing Functionality

### Registration and login

`POST /api/auth/register` validates name, email, password, and optional phone.
Passwords are hashed with Werkzeug before a `users` row is inserted. The
registration response sets the `user_id` and `role=user` session values.
Duplicate email or phone values are handled as HTTP 409 conflicts.

`POST /api/auth/login` loads the user and optional administrator role, verifies
the password hash, verifies active status, updates `last_login_at`, and creates
the session. Registration/login clear and replace the session.

### Administrator authentication

`POST /api/admin/login` uses the same credential logic as customer login but
requires an `admins` row. Page and API authorization checks reload the current
user and verify both active status and administrator membership. The
`create-admin` Flask CLI securely creates or provisions an administrator.

### Token generation and booking

Token numbers are allocated per service and date using
`MAX(token_number) + 1` inside a transaction while the service row is locked.
A unique service/date/number constraint is a final concurrency guard.
Customer bookings are restricted to normal priority. A user cannot hold more
than one active (`waiting` or `serving`) token for the same service in the
database model. Expired prior-day active tokens are cancelled and recorded when
a new token is requested.

### QR generation and verification

The owner can download a private PNG from
`GET /api/tokens/<token_id>/qr`. The QR payload is an `itsdangerous`
URL-safe signed reference containing only `token_id`, not personal details.
Administrators submit the reference to `POST /api/queue/verify`; signature
validation and a database existence check are both required.

### Live queue and priority

The public display and live status endpoints refresh through polling.
Waiting queues are ordered emergency, senior, normal, followed by creation
timestamp and token number. Counter operators can call the next waiting token,
recall a serving token, complete, skip, or cancel it.

### Counter and service management

Administrators can create, update, and archive services and counters. Archiving
a service also archives all of its counters. Counters belong to exactly one
service. Public APIs expose only active services/counters.

### Wait estimates and reports

Customer live status calculates people ahead, average completed service duration
for the last 30 days, and estimated wait using active counter count. The
calculation may return `null` until sufficient completed timing data exists.
Administrators receive dashboard totals and date-bounded report aggregates.

## 5. Database Audit

### Schema source

The schema is defined in `database/smart_queue.sql`. It creates
`smart_queue_db` and uses utf8mb4/utf8mb4_unicode_ci.

All five table definitions are present in the schema source:
`users`, `admins`, `services`, `counters`, `tokens`, and `queue_history`.

Runtime MySQL was not available in the audit environment, so this report
audits the schema source rather than claiming that migration or live-table
verification was performed.

### `users`

Primary key: `user_id BIGINT UNSIGNED AUTO_INCREMENT`.

Key constraints:

- Unique `uq_users_email (email)`
- Unique `uq_users_phone (phone)`
- Check `chk_users_active_password_hash`: active users require a password hash

Fields include profile data, password hash, active state, timestamps, and
last login time.

### `admins`

Primary key: `admin_id BIGINT UNSIGNED AUTO_INCREMENT`.

Relationship:

- Unique foreign key `uq_admins_user (user_id)`
- `admins.user_id -> users.user_id`
- Update cascade; delete cascade
- Role is `ENUM('admin', 'super_admin')`

### `services`

Primary key: `service_id INT UNSIGNED AUTO_INCREMENT`.

Unique constraints:

- `uq_services_code (service_code)`
- `uq_services_name (name)`

Contains active/archive state and timestamps.

### `counters`

Primary key: `counter_id INT UNSIGNED AUTO_INCREMENT`.

Relationships and constraints:

- `counters.service_id -> services.service_id`
- Update cascade; delete restrict
- Unique `uq_counters_service_code (service_id, counter_code)`
- Unique `uq_counters_service_name (service_id, counter_name)`
- Unique `uq_counters_service_id (service_id, counter_id)`

The third unique constraint supports the composite token foreign key.

### `tokens`

Primary key: `token_id BIGINT UNSIGNED AUTO_INCREMENT`.

Foreign keys:

- `tokens.service_id -> services.service_id`
- `tokens.user_id -> users.user_id`
- Composite `tokens(service_id, counter_id) -> counters(service_id, counter_id)`

Unique constraints:

- `uq_tokens_service_date_number (service_id, token_date, token_number)`
- `uq_tokens_one_active_per_user_service (service_id, active_user_id)`

`active_user_id` is a stored generated column that contains `user_id` only
while status is `waiting` or `serving`. This makes the unique constraint active
only for currently active token states.

Indexes:

- `idx_tokens_queue (service_id, token_date, status, priority_type, created_at)`
- `idx_tokens_counter_status (counter_id, status)`
- `idx_tokens_user (user_id)`

`tokens` stores date, number, owner, assigned counter, priority, lifecycle
status, and lifecycle timestamps.

### `queue_history`

Primary key: `queue_history_id BIGINT UNSIGNED AUTO_INCREMENT`.

Foreign keys:

- `queue_history.token_id -> tokens.token_id`
- `queue_history.counter_id -> counters.counter_id`
- `queue_history.changed_by_user_id -> users.user_id`

Delete/update behavior:

- Token: delete restrict, update cascade
- Counter: delete set null, update cascade
- Actor: delete set null, update cascade

Indexes:

- `idx_queue_history_token_time (token_id, changed_at)`
- `idx_queue_history_actor (changed_by_user_id)`

### Relationships

```text
users 1 ─── 0..1 admins
users 1 ─── 0..* tokens
users 1 ─── 0..* queue_history (as changed_by)
services 1 ─── 0..* counters
services 1 ─── 0..* tokens
counters 1 ─── 0..* tokens
counters 1 ─── 0..* queue_history
tokens 1 ─── 0..* queue_history
```

### Token lifecycle

1. A customer requests a normal waiting token.
2. Token number is allocated for the service/date.
3. A `created/waiting` history row is inserted.
4. An administrator calls the token: `waiting -> serving`.
5. The counter assignment and `called_at` are recorded.
6. Supported terminal or requeue transitions:
   - `waiting -> cancelled` or `skipped`
   - `serving -> completed`, `skipped`, or `cancelled`
   - `skipped -> waiting` requeue
7. `completed` sets `completed_at`; requeue clears counter and call time.
8. Priority can only change while waiting.
9. Customer cancellation is permitted only while waiting.

## 6. Existing API Endpoints

### Pages

| Method | Path | Access |
|---|---|---|
| GET | `/register` | Public |
| GET | `/login` | Public |
| GET | `/admin/login` | Public |
| GET | `/dashboard` | User |
| GET | `/services` | User |
| GET | `/book-token` | User |
| GET | `/history` | User |
| GET | `/live-queue` | User |
| GET | `/live-display` | Public |
| GET | `/operator` | Admin |
| GET | `/verify-token` | Admin |
| GET | `/service-info` | Public |
| GET | `/help` | Public |
| GET | `/about` | Public |
| GET | `/admin` | Admin |
| GET | `/admin/analytics` | Admin |

### Authentication

| Method | Path | Access |
|---|---|---|
| GET | `/api/auth/csrf` | Public |
| POST | `/api/auth/register` | Public, CSRF |
| POST | `/api/auth/login` | Public, CSRF |
| POST | `/api/auth/logout` | User, CSRF |
| POST | `/api/admin/login` | Public, CSRF |
| POST | `/api/admin/logout` | Admin, CSRF |

### Dashboard, services, counters, and reports

| Method | Path | Access |
|---|---|---|
| GET | `/api/dashboard` | Authenticated |
| GET | `/api/admin/summary` | Admin |
| GET | `/api/admin/users` | Admin |
| GET | `/api/admin/tokens` | Admin |
| GET | `/api/services` | Public |
| GET | `/api/services/<id>` | Public |
| POST | `/api/services` | Admin, CSRF |
| PATCH | `/api/services/<id>` | Admin, CSRF |
| DELETE | `/api/services/<id>` | Admin, CSRF |
| GET | `/api/services/admin` | Admin |
| GET | `/api/counters` | Public |
| GET | `/api/counters/admin` | Admin |
| POST | `/api/counters` | Admin, CSRF |
| PATCH | `/api/counters/<id>` | Admin, CSRF |
| DELETE | `/api/counters/<id>` | Admin, CSRF |
| GET | `/api/reports` | Admin |

### Tokens and queue

| Method | Path | Access |
|---|---|---|
| POST | `/api/tokens` | Authenticated, CSRF |
| GET | `/api/tokens` | Authenticated |
| GET | `/api/tokens/<id>/status` | Owner |
| GET | `/api/tokens/<id>/qr` | Owner |
| GET | `/api/tokens/history` | Authenticated |
| GET | `/api/admin/tokens/history` | Admin |
| PATCH | `/api/tokens/<id>/cancel` | Owner, CSRF |
| GET | `/api/queue/display` | Public |
| GET | `/api/queue` | Admin |
| POST | `/api/queue/verify` | Admin, CSRF |
| POST | `/api/queue/next` | Admin, CSRF |
| POST | `/api/queue/tokens/<id>/recall` | Admin, CSRF |
| PATCH | `/api/queue/tokens/<id>/status` | Admin, CSRF |
| PATCH | `/api/queue/tokens/<id>/priority` | Admin, CSRF |

The `/health` endpoint returns `{"status":"ok"}`.

## 7. Backend Audit Risks

### Positive findings

- Password hashes are used; plaintext passwords are not stored.
- CSRF protection is enabled for state-changing requests.
- API/HTML authorization is based on database-reloaded active users and roles.
- SQL parameters are generally used rather than string interpolation.
- Transactions and row locks protect token allocation and state transitions.
- Unique database constraints protect concurrent duplicate token numbers and
  duplicate active service tokens.
- QR payloads contain no personal details.
- Database errors are logged and returned as generic 500 responses.
- JSON errors use a consistent `error`/`message` shape.

### Risks and unknowns

1. **Runtime database not verified:** the live schema, migrations, MySQL version,
   indexes, and seed data could not be inspected because no MySQL runtime
   status or credentials are established in the audit environment.
2. **Session cookie configuration:** direct development mode sets the Secure
   cookie flag to false. Production must use HTTPS and keep it enabled.
3. **Permanent session lifetime:** customer/admin sessions persist for 30
   minutes by configuration.
4. **Temporary development secret:** direct `python app.py` execution creates a
   temporary secret on startup, invalidating sessions after restart.
5. **Public CDN dependencies:** Bootstrap, Chart.js, and fonts require network
   access unless assets are vendored.
6. **Polling load:** live queue pages poll every ten seconds, which is not yet
   addressed for a large number of concurrent users.
7. **Single application secret:** verification references and Flask sessions
   depend on the same secret unless future modules receive separate secrets.
8. **No notification provider abstraction:** email/SMS integrations do not exist.
9. **No background job worker:** Flask currently has no Celery, RQ, or scheduled
   task implementation.
10. **No migrations framework:** schema evolution currently relies on the SQL
    initialization file, so upgrades need a manual or migration process.
11. **No rate limiting:** registration, login, QR verification, and API endpoints
    have no explicit throttling.
12. **No audit log beyond queue history:** provider delivery, notification
    attempts, appointment changes, and feedback moderation may require additional
    audit records.
13. **No soft-delete convention for users:** active status is supported, but
    account deletion or anonymization is not implemented.
14. **No database health check:** `/health` does not currently contact MySQL.
15. **Potential QR reuse:** a signed reference remains valid even after its token
    status changes; verification correctly returns current database state.

## 8. Frontend Audit

### Responsive behavior

The project includes custom responsive CSS for desktop sidebars and mobile
navigation. Both the customer and administrator templates use Bootstrap 5.3.3.
Minimum layout width is 320 pixels for the administrator dashboard.

### Notifications

The existing mechanism is primarily Bootstrap-style global alert boxes:

- `#global-alert` for customer/operator/public pages
- `#admin-alert` for administrator dashboard actions

There is no browser notification service, toast library, WebSocket, or voice
announcement implementation. Existing errors are shown as text alerts.

### API integration

JavaScript maintains a CSRF token and sends JSON state changes with
`X-CSRFToken`. GET requests use bearer-free same-origin credentials. Successful
state changes can refresh data or redirect. Queue pages poll every ten seconds.

### Compatibility considerations

Advanced features should extend existing modules or add parallel modules rather
than replacing the shared API/CSRF functions. New pages should inherit
`base.html` or the administrator shell as appropriate.

## 9. Testing Audit

The existing suite was run with:

```text
python -m unittest discover -s tests -v
```

Result:

- 27 tests run
- 27 passing
- 0 failing
- Database-backed tests use mocks or test patches; they do not prove a live
  MySQL installation or schema initialization.

The suite covers:

- Health and CSRF
- Root redirects
- Development defaults
- CSRF rejection
- Registration validation
- Authentication and roles
- Administrator summary
- Page rendering
- Static asset delivery
- Validation helpers
- Signed QR references
- QR owner access and admin verification
- Public queue field filtering
- Recall behavior
- Token status and requeue behavior
- Password hashing and registration session
- User/admin login
- Token number allocation
- Duplicate token conflict
- Priority queue order
- Counter serving conflict

### Missing tests

- Live MySQL integration with a disposable real database
- SQL migration/schema initialization
- Concurrent token booking
- Concurrent `call-next` operations
- User phone uniqueness and normalization edge cases
- Long-running session and cookie behavior
- Service/counter update and archive behavior
- Full pagination and date boundary behavior
- Appointment and notification flows, not present yet
- Feedback constraints and moderation, not present yet
- Voice announcement delivery and browser permission behavior
- Rate limiting and login brute-force protection
- Provider failure recovery and notification retries
- Cross-browser QR camera behavior

## 10. New Feature Implementation Plan

### A. AI Waiting Time Prediction

#### Database changes

No required change to the six existing tables for a first read-only model.
Recommended new tables after existing stable data is confirmed:

- `prediction_features` or `prediction_snapshots` to retain model inputs,
  predicted wait, actual wait, service/counter counts, and prediction time
- `prediction_models` to record model name, version, training range, and metrics

Alternatively, if the model is only a non-persisted baseline, no table is
required; it should first consume existing `tokens` timestamps and
`queue_history`.

#### Existing files to modify

- `routes/tokens.py`: replace or supplement the current average-duration
  calculation with a prediction service.
- `routes/queue.py`: optionally expose prediction values in public display.
- `routes/reports.py`: optionally add prediction accuracy reports.
- `templates/live_queue.html` and relevant JavaScript: show confidence or
  unavailable status.
- `requirements.txt`: add a selected ML library only after model design and
  training data are approved.

#### Required new files

- `routes/predictions.py` only if prediction has independent endpoints.
- `services/prediction_service.py` for model/data logic.
- `models/` for model serialization or training code.
- `tests/test_predictions.py`.

#### API endpoints

- `GET /api/predictions/tokens/<token_id>`: predicted remaining wait
- `GET /api/predictions/services/<service_id>`: predicted load/wait for public
  or authenticated use
- Optional admin `GET /api/predictions/accuracy`

CSRF is not required for read-only endpoints. Auth should remain owner-only for
personal token predictions.

#### Frontend

Reuse the live queue page and token status card. Clearly distinguish estimated
wait from AI-predicted wait and show fallback behavior.

#### Dependencies

Start with rule-based or statistical processing from the standard library. Do
not add scikit-learn, TensorFlow, or comparable packages until a real training
dataset and model format are confirmed.

#### Security

- Restrict personal prediction access to token owners.
- Validate service/token IDs.
- Do not expose training records or user identifiers.
- Store model versions and never accept arbitrary model files from users.
- Do not represent estimates as guarantees.

#### Compatibility

The existing live-status endpoint already calculates wait estimates. The
feature should be additive and retain the current `estimated_wait_minutes`
field until a migration is complete.

### B. SMS and Email Notifications

#### Database changes

Recommended new tables:

- `notification_preferences`: per-user email/SMS opt-in and quiet hours
- `notification_templates`: channel, event, subject/body template, language
- `notification_deliveries`: provider, recipient, event, status, external ID,
  attempt count, error category, timestamps

Phone already exists in `users`, but normalize and validate it before provider
use. Email already exists.

#### Existing files to modify

- `database/smart_queue.sql`: add tables and seed templates, migration separate
  from initial schema is preferable.
- `routes/auth.py` or a new preferences route: consent management.
- `routes/tokens.py`: token created/cancelled and status updates.
- `routes/queue.py`: called/complete/skip/requeue events.
- `config.py`: provider and sender settings.
- `requirements.txt`: provider SDK or HTTP library.
- `templates/base.html` or a new account preferences page.
- `static/js/user-panel.js`: preferences API integration.

#### Required new files

- `routes/notifications.py`
- `services/notification_service.py`
- `services/email_provider.py`
- `services/sms_provider.py`
- `services/notification_worker.py` or queue worker
- `tests/test_notifications.py`

#### API endpoints

- `GET/PATCH /api/notifications/preferences`
- Optional admin `GET /api/notifications/deliveries`
- Optional provider webhook `POST /api/notifications/webhooks/<provider>`

State changes require CSRF and authenticated access. Provider webhooks require
signature verification and provider-specific replay protection.

#### Frontend

Add notification preferences to an account or dashboard page; do not require
notification consent during registration unless policy and UI explicitly allow it.

#### Dependencies

Use a single provider SDK or an HTTPS provider API. No provider is selected in
the audit; provider credentials must remain environment variables.

#### Security

- Encrypt or never log provider secrets.
- Encrypt or avoid storing SMS delivery content if possible.
- Store consent and withdrawal evidence.
- Validate and normalize recipient values.
- Use HMAC/provider signatures for webhooks.
- Treat delivery logs as potentially sensitive PII.
- Rate-limit notification and preference endpoints.
- Provide opt-out handling for SMS and email.

#### Compatibility

Notification delivery must be asynchronous and best-effort. Queue actions must
commit database changes and return success even if a provider fails. Add retries
and deduplicate event delivery to prevent repeated calls.

### C. Voice Announcement

#### Database changes

No table is mandatory for browser speech. Recommended:

- `announcement_settings`: service/counter language, enabled state, voice,
  repeat count, and cooldown
- `announcement_events`: token, message, spoken time, source, and success state

#### Existing files to modify

- `routes/queue.py`: include approved announcement text in call/recall responses
  or add an announcement event endpoint.
- `routes/queue.py` public display: add upcoming announcement payload.
- `templates/live_queue_display.html`: controls and status.
- `static/js/queue-pages.js`: Web Speech API or generated audio playback.
- `templates/admin/counter_operator.html`: optional preview/announce controls.

#### Required new files

- `routes/announcements.py` if centralized
- `services/announcement_service.py`
- `tests/test_announcements.py`

#### API endpoints

- `GET /api/announcements/current`
- `GET/PATCH /api/announcements/settings` for admin
- Optional `POST /api/announcements/<token_id>/spoken`

Call state changes remain server-authoritative; browser-only speech cannot
replace persisted queue state.

#### Frontend

Use browser Speech Synthesis only after an explicit user gesture due to browser
autoplay restrictions. Add language selection and muted/paused controls.

#### Dependencies

No required Python dependency for browser speech. Cloud text-to-speech would
require a provider SDK and pre-generated audio storage.

#### Security

- Avoid inserting untrusted text into speech HTML/DOM APIs.
- Rate-limit manual announcement endpoints.
- Limit operator actions by existing admin authorization.
- Do not collect voice recordings unless there is a distinct approved feature.

#### Compatibility

The public display should remain fully functional if speech is unsupported.
Speech should be an enhancement to the existing public queue display.

### D. Advance Appointment Booking

#### Database changes

Recommended new tables:

- `appointments`
  - appointment ID
  - user ID
  - service ID
  - optional counter ID
  - appointment date/time
  - duration
  - status
  - created/updated timestamps
- `appointment_slots`
  - service/counter
  - start/end
  - capacity
  - active state
- `appointment_history` for state changes

The existing `tokens.user_id` and `tokens.service_id` should remain linked for
appointment-created tokens if the schema later includes
`token.appointment_id`; no such column exists now.

#### Existing files to modify

- `routes/tokens.py`: validate optional appointment reference and prevent
  booking outside configured rules.
- `routes/services.py` or a new service schedule section.
- `routes/pages.py`: add appointment page.
- `routes/common.py`: date/time validation and CSRF-safe payload helpers.
- `templates/base.html`: navigation.
- `static/js/user-panel.js`: appointment interactions.
- `database/smart_queue.sql`: new tables and constraints.

#### Required new files

- `routes/appointments.py`
- `services/appointment_service.py`
- `templates/appointments.html`
- `tests/test_appointments.py`

#### API endpoints

- `GET /api/appointments/slots?service_id=&date=`
- `POST /api/appointments`
- `GET /api/appointments`
- `PATCH /api/appointments/<id>/cancel`
- Admin `GET /api/admin/appointments`
- Admin `PATCH /api/admin/appointments/<id>/status`

All writes require CSRF and appropriate authentication.

#### Frontend

Add an appointment schedule page for users and a management section for
administrators. Show only active services and available slots.

#### Dependencies

No new required package if native Python `datetime` and MySQL are used. SMS/email
notification dependencies are independent.

#### Security

- Prevent cross-user appointment access.
- Lock slots and enforce capacity transactionally.
- Reject past or out-of-business-hour appointments.
- Prevent duplicate appointment booking and orphaned tokens.
- Add timezone handling and no ambiguous local-time assumptions.
- Keep the existing one-active-token constraint coherent with pre-booked tokens.

#### Compatibility

Appointments should not bypass existing queue rules. They should create or
convert a normal token through the existing `POST /api/tokens` logic after
appointment confirmation, or reuse a transaction that is guaranteed to preserve
the existing unique constraints.

### E. Feedback and Rating System

#### Database changes

Recommended new tables:

- `feedback`
  - feedback ID
  - token ID
  - user ID
  - rating
  - comment
  - created timestamp
  - optional moderation status
- `feedback_responses` if administrators need to respond

Use unique `token_id` to enforce one feedback submission per token unless
product requirements explicitly permit edits.

Potentially retain user ID, but permit anonymous aggregated reports if privacy
policy requires it.

#### Existing files to modify

- `routes/tokens.py` or a new feedback route: eligible completed-token check.
- `routes/reports.py`: aggregate ratings.
- `templates/token_history.html` or dashboard: feedback form.
- `static/js/user-panel.js`: submission and display.
- `templates/admin/analytics.html` or admin dashboard: aggregate rating view.
- `database/smart_queue.sql`: feedback tables.

#### Required new files

- `routes/feedback.py`
- `templates/feedback.html` only if a standalone page is approved.
- `tests/test_feedback.py`

#### API endpoints

- `POST /api/feedback`
- `GET /api/feedback/token/<token_id>` for owner
- `GET /api/admin/feedback`
- Optional admin `PATCH /api/admin/feedback/<id>/moderate`

Writes require CSRF. Feedback is owner-only; admin APIs require administrator
role.

#### Frontend

Add a rating control only to eligible completed tokens and preserve existing
token history behavior.

#### Dependencies

No new required dependency.

#### Security

- Verify token belongs to the customer and has status `completed`.
- Limit comment length and escape output.
- Add server-side moderation for abusive content.
- Apply rate limiting.
- Do not expose private customer comments publicly.
- Consider data retention and anonymization requirements.

#### Compatibility

Use `feedback.token_id -> tokens.token_id` with `DELETE RESTRICT` or a
defined retention policy. Do not alter existing token status transitions.

## 11. Potential Compatibility Issues

- Session and role behavior must not be changed while adding advanced modules.
- Existing blueprints must remain registered in `app.py`.
- Existing MySQL constraints and transaction patterns should remain intact.
- New feature migrations must preserve existing seed services and the disabled
  administrator seed row.
- Advanced tables should use `BIGINT UNSIGNED` where they reference existing
  `user_id` or `token_id`, and `INT UNSIGNED` where they reference
  `service_id` or `counter_id`.
- Foreign keys should preserve existing referential integrity; appointment,
  notification, and feedback records should not permit silent data corruption.
- QR verification and secret-key rotation need a migration/versioning policy.
- Polling updates will create extra database load when new AI or notification
  data is added.
- CDN assets are an availability risk and may need local hosting for offline use.
- New notification/voice providers can introduce latency and must not block
  queue state updates.
- Appointment time zones must be tested against MySQL date/time semantics.
- ML output must not replace deterministic queue order; it should only improve
  waiting estimates.
- Existing test mocks assume fixed SQL and transaction patterns, so new SQL
  should receive separate focused tests.

## 12. Recommended Implementation Sequence

1. **Baseline validation**
   - Run MySQL, initialize `database/smart_queue.sql`, and verify live tables,
     indexes, foreign keys, and seed rows.
   - Configure real environment variables and run all 27 tests.
   - Add live MySQL integration tests before schema changes.

2. **Schema migration foundation**
   - Introduce a versioned migration process.
   - Do not edit or recreate the existing database as an upgrade mechanism.
   - Add tests for migration from the current schema.

3. **Feature: Feedback and rating**
   - Lowest risk and reuses completed token state.
   - Add token ownership/moderation checks and reporting.

4. **Feature: Advance appointments**
   - Requires slot/capacity design and appointment-token integration.
   - Add timezone, concurrency, cancellation, and slot-lock tests.

5. **Feature: Voice announcements**
   - Add after queue transition behavior is stable.
   - Start with browser Speech Synthesis and public display controls.

6. **Feature: Notification infrastructure**
   - Build provider abstraction, preferences, delivery records, and retries.
   - Start in email mode if SMS provider onboarding is uncertain.

7. **Feature: AI waiting prediction**
   - Last, because it requires enough real historical data and accuracy metrics.
   - Start by improving the existing 30-day service-duration estimate, add
     prediction snapshots, and evaluate against actual outcomes.

Across all phases, add focused tests and preserve existing endpoints, database
constraints, session authentication, CSRF behavior, and queue semantics.
