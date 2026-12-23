# Smart Queue Management System

## Title Page

### TYBSc Computer Science - Semester VI Mini Project

<div align="center">

**A PROJECT REPORT**  
Submitted in partial fulfilment of the requirements for the degree of  
**Bachelor of Science in Computer Science**

**Submitted by**  
[Student Name]  
[Roll Number]

**Project Guide**  
[Guide Name]

**Department of Computer Science**  
[College Name]

**Academic Year:** [Academic Year]

</div>

---

## Certificate

This is to certify that the project report entitled **"Smart Queue Management System"** is a bonafide work carried out by **[Student Name]**, Roll Number **[Roll Number]**, of **[College Name]**, in partial fulfilment of the requirements for the **TYBSc Computer Science, Semester VI** mini project during the academic year **[Academic Year]**.

The work was completed under the guidance of **[Guide Name]**. The project is submitted for academic evaluation and has not been represented as work completed by any other person.

|  |  |
|---|---|
| Project Guide | [Guide Name] |
| Head of Department | [Head of Department Name] |
| External Examiner | [External Examiner Name] |
| Date | [Date] |
| Place | [Place] |

---

## Acknowledgement

I express my sincere gratitude to **[Guide Name]** for guidance and constructive feedback during the development of this project. I also thank the **Department of Computer Science, [College Name]**, for providing the academic environment and resources required to complete the work.

I acknowledge the authors and maintainers of the Python, Flask, MySQL, Bootstrap, and other software technologies used in this project. Finally, I thank everyone who provided feedback during the design and testing of the system.

## Abstract

The Smart Queue Management System is a web-based application that supports customer registration, service selection, token booking, and queue tracking. It provides an administrative interface for managing services and counters, calling the next token, assigning priority to eligible cases, and reviewing queue activity. Token records and operational updates are stored in a MySQL database and are accessed through a Flask application.

The system separates queues by service and supports multiple counters assigned to a service. Token numbers are allocated within a transaction while the service record is locked, with database constraints providing an additional safeguard against duplicate numbers and duplicate active tokens for a registered user. Queue selection orders emergency and senior priority tokens before normal tokens, while preserving creation order within each priority. Users can view current service activity and a waiting-time estimate based on recent completed service durations. A signed QR verification reference is provided for each token; the reference contains no customer contact or identity fields and is checked against the database by an administrator.

The application uses HTML, CSS, JavaScript, and Bootstrap 5 for its browser interface. JavaScript requests update queue information without a full-page refresh. Automated tests cover validation, authentication and authorization, token and queue behavior, appointment and report validation, notification preferences, QR handling, and page rendering. Database integration must be verified in an environment with a configured MySQL server.

The current implementation also supports appointment time slots and bookings, appointment check-in that creates a queue token, per-user notification preferences, an optional notification outbox for email and SMS, administrative analytics, and QR check-in records. A feedback table is included in the schema, but a feedback submission page or API workflow is not currently exposed.

## Introduction

Queues are common in educational institutions and service centres. When queue positions are managed only through paper slips or verbal announcements, customers may have difficulty understanding their position, and staff may have limited visibility into service demand across desks.

The Smart Queue Management System provides a browser-based workflow for joining a service queue and checking its current state. Staff members use an administrative dashboard to manage the service catalogue, counters, token statuses, and priority order. The database serves as the persistent source of token and queue-history information.

The project is implemented as a Flask application with modular route blueprints. Jinja templates render the pages; JavaScript communicates with JSON endpoints; MySQL stores accounts, services, counters, tokens, and queue history. State-changing requests use CSRF protection and authenticated endpoints enforce user or administrator access.

## Problem Statement

In a manual queue process, customers may need to remain physically near a service desk to learn whether they are approaching the front of the queue. Staff may have difficulty coordinating several counters, applying priority rules consistently, or retaining a reliable record of service events. A system that presents queue data separately for each service and stores changes centrally can improve visibility and operational consistency.

The project addresses the following problem: **How can a small institution provide a database-backed service queue that supports token booking, multiple counters, priority handling, queue tracking, and administrative control through a simple web interface?**

## Objectives

- Provide account registration and sign-in for customers, with a separate administrator role.
- Allow a customer to request a token for an active service.
- Allow customers to book, reschedule, cancel, and check in to appointments.
- Allocate sequential token numbers per service and service date.
- Prevent a registered customer from holding multiple active tokens for the same service.
- Maintain independent queues for different services and support multiple counters per service.
- Allow authorized staff to call the next token and update a token's status.
- Apply emergency, senior, and normal priority ordering to waiting tokens.
- Display current serving tokens, the next waiting token, and the total waiting count.
- Estimate waiting time using completed service-duration records and the number of active counters.
- Provide a signed QR verification reference without embedding personal information in the QR payload.
- Allow users to manage notification preferences and record optional email/SMS delivery attempts.
- Provide administrative queue and appointment analytics over selectable date ranges.
- Retain queue events and provide administrative summaries and reports.

## Existing System

In a basic manual arrangement, customers receive a paper number or wait for staff to call them. Queue status may be announced verbally or recorded on a board. This approach can be sufficient for a small number of customers, but it does not inherently provide a persistent history, service-specific digital queue view, or remote status checking.

Common limitations of an entirely manual process include:

- Customers may need to stay near the counter to hear calls.
- Queue position and service demand may not be visible in one place.
- Managing multiple service desks can require repeated manual coordination.
- Priority decisions and queue changes may not leave a consistent audit record.
- Estimating waiting time from actual service history is difficult without recorded timestamps.

These points describe the general problem context; they are not claims about a particular institution's current process.

## Proposed System

The proposed system provides a web application with two access areas:

- **Customer panel:** registration, sign-in, service browsing, token booking and history, live queue status, waiting-token cancellation, QR display, appointment browsing/booking/rescheduling/cancellation/check-in, and notification preferences.
- **Administrator panel:** account and token views, service and counter management, queue operations, priority assignment, QR verification, appointment and slot administration, analytics, and reports.

Token data is stored in MySQL. The customer panel requests queue status through the Flask API; the browser polls while the selected token is waiting or serving. The administrator dashboard also refreshes queue and summary data periodically. These are polling updates rather than a WebSocket connection.

Notification events are written to a database outbox when delivery is enabled and user preferences allow the selected channel. Actual email or SMS delivery depends on the corresponding provider configuration. Appointment and QR records are maintained by additive database migrations.

The queue uses the following priority order: emergency, senior, then normal. Within a priority level, earlier creation time and then token number determine order. The application allows administrators to mark eligible waiting tokens as senior or emergency. Customer-submitted booking requests are restricted to normal priority.

## Hardware and Software Requirements

### Hardware

The application does not enforce a particular hardware configuration. A typical laptop or desktop capable of running Python and MySQL is sufficient for a classroom demonstration. A practical demonstration setup may use a dual-core processor, 4 GB RAM, and adequate free disk space for the database and Python environment. These are suggested values, not application-enforced minimums.

### Software

| Component | Requirement / use |
|---|---|
| Operating system | Windows, macOS, or Linux development environment |
| Python | Python 3.10 or later |
| Web framework | Flask 3.x |
| Database | MySQL Server 8.0.16 or later; InnoDB tables |
| Database driver | `mysql-connector-python` |
| CSRF protection | Flask-WTF |
| QR generation | `qrcode[pil]` |
| Front end | HTML5, CSS, JavaScript, Bootstrap 5.3.3 |
| Browser | A current browser with JavaScript enabled; camera QR scanning depends on browser support and permission |
| Development tools | Visual Studio Code or another code editor; MySQL command-line client or Workbench for independent database inspection |

Bootstrap, chart assets, and the selected typefaces are loaded from CDNs in the current templates, so browser access to those CDNs is required unless the assets are hosted locally.

### Local Setup and Execution

1. Install Python and MySQL Server, then open a terminal in the project directory.
2. Create and activate a virtual environment and install the project dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

    On Windows PowerShell, create the environment with `py -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1`.

3. Configure the application in the same terminal. Use a fresh secret key and your local MySQL credentials. The cookie setting shown is for local HTTP development only.

   ```bash
   export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
   export MYSQL_HOST="127.0.0.1"
   export MYSQL_PORT="3306"
   export MYSQL_USER="root"
   export MYSQL_PASSWORD="<your MySQL password>"
   export MYSQL_DATABASE="smart_queue_db"
   export SESSION_COOKIE_SECURE="0"
   ```

   In PowerShell, set the same values with `$env:VARIABLE_NAME = "value"`. Do not commit credentials or the secret key.

4. Initialize the database, create the base tables, and apply pending migrations:

   ```bash
   flask --app app initialize-database
   ```

   The command uses `MYSQL_DATABASE`, creates it only if missing, executes
   `database/smart_queue.sql` with `CREATE TABLE IF NOT EXISTS`, and runs the
   tracked migrations. It does not drop existing tables or records.

5. Create or provision the initial administrator. The command prompts for the email, name, and password and can activate the disabled sample administrator record.

   ```bash
   flask --app app create-admin
   ```

6. Start the development server:

   ```bash
   python app.py
   ```

7. Open `http://127.0.0.1:5000/register` or `http://127.0.0.1:5000/login` for the customer panel. Administrator sign-in is at `http://127.0.0.1:5000/admin/login`; the dashboard is at `http://127.0.0.1:5000/admin`. The health endpoint is `http://127.0.0.1:5000/health`.

8. Run the automated tests from the project root:

   ```bash
   python -m unittest discover -s tests
   ```

The Flask development server is intended for local development and demonstration, not production deployment. In production, use HTTPS, a production WSGI server, a managed secret, and appropriately restricted database credentials.

For convenience, direct `python app.py` execution supplies a temporary development secret, standard local MySQL defaults, and `SESSION_COOKIE_SECURE=0` when those environment variables are missing. If `MYSQL_PASSWORD` is unset or empty, it prompts for the password with hidden terminal input instead of silently assuming a blank password. It then creates the configured database if needed, applies the existing base SQL schema, and runs pending migrations using non-destructive `IF NOT EXISTS` and migration tracking. The secret changes at each restart, so sessions do not persist across restarts. The MySQL server and account must be available and have the necessary database/table privileges. Flask CLI and WSGI imports continue to require explicit environment configuration.

## System Architecture

The system follows a browser-client, application-server, and relational-database architecture. The browser renders server templates and performs JSON requests. Flask blueprints validate requests and enforce access rules. The database helper provides a request-scoped MySQL connection and transaction context manager. MySQL stores persistent system records.

```mermaid
flowchart LR
    CUSTOMER[Customer browser]
    ADMIN[Administrator browser]
    UI[HTML, CSS, JavaScript, Bootstrap 5]
    FLASK[Flask application and route blueprints]
    AUTH[Session authentication and CSRF checks]
    SERVICES[Queue, appointment, notification, and reporting services]
    DBLAYER[MySQL connector and transaction helpers]
    MYSQL[(MySQL database)]
    PROVIDER[Optional email or SMS provider]

    CUSTOMER --> UI
    ADMIN --> UI
    UI <-->|HTTP pages and JSON requests| FLASK
    FLASK --> AUTH
    AUTH --> FLASK
    FLASK <--> SERVICES
    SERVICES --> DBLAYER
    FLASK <--> DBLAYER
    DBLAYER <--> MYSQL
    SERVICES -. configured delivery .-> PROVIDER
```

## Data Flow Diagrams

### DFD Level 0: Context Diagram

The application is shown as one process. Customers and administrators exchange data with it; persistence is handled internally by the application.

```mermaid
flowchart LR
    CUSTOMER[Customer]
    SYSTEM((0. Smart Queue Management System))
    ADMIN[Administrator]
    PROVIDER[Optional email or SMS provider]

    CUSTOMER -->|Registration, sign-in, service choice, token and appointment requests| SYSTEM
    SYSTEM -->|Token, appointment status, queue position, notification settings, QR image| CUSTOMER
    ADMIN -->|Sign-in, service/counter/slot changes, queue actions, reports| SYSTEM
    SYSTEM -->|Queue view, analytics, notification activity, QR verification result| ADMIN
    SYSTEM -->|Configured delivery request| PROVIDER
    PROVIDER -->|Delivery status| SYSTEM
```

### DFD Level 1: Main Processes and Data Stores

```mermaid
flowchart LR
    CUSTOMER[Customer]
    ADMIN[Administrator]
    DELIVERY[Optional email or SMS provider]

    P1((1.0 Account and authentication))
    P2((2.0 Service and counter management))
    P3((3.0 Token and queue processing))
    P4((4.0 Appointment management))
    P5((5.0 Notification processing))
    P6((6.0 Reporting and analytics))
    P7((7.0 QR verification and check-in))

    D1[(D1 Users and admins)]
    D2[(D2 Services and counters)]
    D3[(D3 Tokens)]
    D4[(D4 Queue history)]
    D5[(D5 Appointment slots and bookings)]
    D6[(D6 Notification preferences, outbox, and logs)]
    D7[(D7 QR passes, verification logs, and check-ins)]

    CUSTOMER -->|Registration and credentials| P1
    P1 <--> D1
    P1 -->|Authenticated session| CUSTOMER

    ADMIN -->|Service and counter maintenance| P2
    P2 <--> D2

    CUSTOMER -->|Service selection and token request| P3
    ADMIN -->|Call, priority, status changes| P3
    P3 <--> D2
    P3 <--> D3
    P3 -->|Token and live queue status| CUSTOMER
    P3 -->|Current queue| ADMIN
    P3 -->|Queue event| D4

    CUSTOMER -->|Slot search, booking, cancellation, check-in| P4
    ADMIN -->|Slot and booking administration| P4
    P4 <--> D5
    P4 -->|Appointment check-in request| P3
    P4 -->|Booking status| CUSTOMER

    P3 -->|Token and appointment events| P5
    ADMIN -->|Process notification and review delivery history| P5
    CUSTOMER -->|Notification preferences| P5
    P5 <--> D6
    P5 -->|Configured delivery request| DELIVERY
    DELIVERY -->|Delivery status| P5
    P5 -->|Preference status| CUSTOMER

    ADMIN -->|Date range and report request| P6
    P6 --> D3
    P6 --> D4
    P6 --> D5
    P6 -->|Summary, trends, and history| ADMIN

    CUSTOMER -->|Token QR image request| P7
    ADMIN -->|Scanned signed reference| P7
    P7 <--> D7
    P7 --> D3
    P7 -->|QR image or check-in result| CUSTOMER
    P7 -->|Verification result| ADMIN
```

## Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o| ADMINS : has
    USERS o|--o{ TOKENS : owns
    SERVICES ||--o{ COUNTERS : provides
    SERVICES ||--o{ TOKENS : categorizes
    COUNTERS o|--o{ TOKENS : serves
    TOKENS ||--o{ QUEUE_HISTORY : records
    USERS o|--o{ QUEUE_HISTORY : changes
    COUNTERS o|--o{ QUEUE_HISTORY : referenced_by
    USERS ||--o{ APPOINTMENTS : books
    SERVICES ||--o{ APPOINTMENTS : requested_for
    SERVICES ||--o{ APPOINTMENT_TIME_SLOTS : offers
    APPOINTMENT_TIME_SLOTS ||--o{ APPOINTMENTS : schedules
    APPOINTMENTS o|--o{ TOKENS : may_generate
    USERS ||--o| NOTIFICATION_PREFERENCES : configures
    USERS o|--o{ NOTIFICATION_OUTBOX : receives
    NOTIFICATION_OUTBOX ||--o{ NOTIFICATION_LOGS : records
    USERS ||--o{ FEEDBACK : submits
    TOKENS ||--o| FEEDBACK : receives
    SERVICES ||--o{ FEEDBACK : rated_for
    TOKENS ||--o| QR_DIGITAL_PASSES : identifies
    TOKENS o|--o{ QR_VERIFICATION_LOGS : verified_by
    USERS o|--o{ QR_VERIFICATION_LOGS : verifies
    USERS o|--o{ QR_CHECK_INS : administers
    TOKENS ||--o| QR_CHECK_INS : checked_in_by

    USERS {
        bigint user_id PK
        varchar full_name
        varchar email UK
        varchar phone UK
        varchar password_hash
        boolean is_active
    }
    ADMINS {
        bigint admin_id PK
        bigint user_id FK
        enum role
    }
    SERVICES {
        int service_id PK
        varchar service_code UK
        varchar name UK
        boolean is_active
    }
    COUNTERS {
        int counter_id PK
        int service_id FK
        varchar counter_code
        varchar name
        boolean is_active
    }
    TOKENS {
        bigint token_id PK
        int service_id FK
        date token_date
        int token_number
        bigint user_id FK
        int counter_id FK
        enum priority_type
        enum status
    }
    APPOINTMENT_TIME_SLOTS {
        bigint slot_id PK
        int service_id FK
        date appointment_date
        time start_time
        time end_time
        int capacity
        boolean is_active
    }
    APPOINTMENTS {
        bigint appointment_id PK
        bigint user_id FK
        int service_id FK
        bigint slot_id FK
        enum status
        timestamp created_at
    }
    QUEUE_HISTORY {
        bigint queue_history_id PK
        bigint token_id FK
        int counter_id FK
        bigint changed_by_user_id FK
        enum event_type
        enum status
    }
    NOTIFICATION_PREFERENCES {
        bigint preference_id PK
        bigint user_id FK
        boolean email_enabled
        boolean sms_enabled
        boolean token_status_enabled
        boolean appointment_reminder_enabled
        boolean queue_updates_enabled
    }
    NOTIFICATION_OUTBOX {
        bigint outbox_id PK
        bigint user_id FK
        enum notification_type
        enum delivery_channel
        enum status
        int retry_count
    }
    NOTIFICATION_LOGS {
        bigint log_id PK
        bigint outbox_id FK
        enum status
        int attempt_number
    }
    FEEDBACK {
        bigint feedback_id PK
        bigint user_id FK
        bigint token_id FK
        int service_id FK
        tinyint rating
        enum moderation_status
    }
    QR_DIGITAL_PASSES {
        bigint pass_id PK
        bigint token_id FK
        varchar reference_hash
        varchar nonce
        timestamp created_at
        timestamp regenerated_at
    }
    QR_VERIFICATION_LOGS {
        bigint verification_id PK
        bigint token_id FK
        bigint admin_user_id FK
        enum verification_result
        timestamp verified_at
    }
    QR_CHECK_INS {
        bigint check_in_id PK
        bigint token_id FK
        bigint admin_user_id FK
        timestamp check_in_at
    }
```

`user_id` and `counter_id` may be null on a token where the schema permits an unowned or not-yet-assigned queue record. Appointment-created tokens reference their appointment; an appointment may have more than one historical token if a later re-check-in creates another token, while the database prevents multiple active tokens for one appointment. A counter may be unassigned while a token is waiting. Feedback is represented in the database schema, but is not currently exposed as a user-facing workflow. The diagram omits descriptive and audit attributes to remain readable.

## Database Design

The schema uses InnoDB tables, primary keys, foreign keys, unique constraints, enumerated status fields, and indexes for queue and history lookups. The principal entities are separated to avoid storing user, service, and counter details redundantly in each token record.

| Table | Important fields and constraints |
|---|---|
| `users` | `user_id` primary key; `full_name`, unique `email`, optional unique `phone`, `password_hash`, `is_active`, `created_at`, `updated_at`, `last_login_at`. A check constraint requires a password hash for an active account. |
| `admins` | `admin_id` primary key; unique `user_id` foreign key to `users`; `role` is `admin` or `super_admin`; `created_at`. Admin status is assigned separately from a user account. |
| `services` | `service_id` primary key; unique `service_code` and `name`; optional `description`; `is_active`; timestamps. |
| `counters` | `counter_id` primary key; `service_id` foreign key; service-scoped unique `counter_code` and `name`; active flag and timestamps. A composite unique key supports the service/counter foreign key used by tokens. |
| `tokens` | `token_id` primary key; service, date, number, optional user and counter, priority enum, status enum, timestamps, `called_at`, `completed_at`, and generated `active_user_id`. Unique `(service_id, token_date, token_number)` prevents duplicate numbering. Unique `(service_id, active_user_id)` prevents a registered user from holding more than one waiting or serving token for a service. User deletion is restricted while token records reference the account so the generated active-user constraint remains valid and history is retained. |
| `queue_history` | `queue_history_id` primary key; token foreign key; event and resulting status; optional counter and acting user foreign keys; optional note and `changed_at`. History rows preserve queue events. |
| `appointment_time_slots` | `slot_id` primary key; service foreign key; appointment date, start/end time, capacity, active flag, and timestamps. Slots belong to a service and define capacity for a scheduled period. |
| `appointments` | `appointment_id` primary key; user, service, and time-slot foreign keys; status and timestamps. A generated active-booking key and unique constraint prevent the same user from holding duplicate active bookings for a slot. |
| `notification_preferences` | One row per user, enforced by a unique user foreign key. Stores email/SMS channel switches and per-event switches for token status, appointment reminders, and queue updates. |
| `notification_outbox` | Optional user foreign key; notification type, channel, recipient, message, status, retry metadata, delivery provider reference, deduplication key, and scheduling timestamps. Pending work can be retried without losing the originating request. |
| `notification_logs` | Outbox foreign key, attempt status and number, provider reference, error details, and timestamp. Records each delivery attempt. |
| `feedback` | User, token, and service foreign keys; rating constrained to 1–5; optional comment; moderation status and timestamps. A unique token constraint allows at most one feedback record per token. This is schema support only; no submission endpoint is currently exposed. |
| `qr_digital_passes` | Token foreign key and unique token relationship; stores the nonce, its SHA-256 hash in `reference_hash`, creation time, and optional regeneration time. The signed reference is generated when requested; the database does not store an expiry or active-state column. |
| `qr_verification_logs` | Records a QR verification attempt, optional token and administrator references, result enum, reference hash, and timestamp for audit purposes. |
| `qr_check_ins` | Token foreign key with a unique check-in per token; optional administrator user and check-in timestamp. |
| `schema_migrations` | Migration version and application timestamp used by the migration command to track applied schema changes. |

Important indexes include the service/date/status/priority/creation queue index, a counter/status index, a user-token index, a token-history/time index, available appointment slot lookup indexes, and notification work/status indexes. Foreign-key delete rules preserve referenced token and service history. Services and counters are normally archived by setting `is_active` to false rather than physically deleting them. Migrations 000–007 add features incrementally; `initialize-database` applies them after loading the base SQL schema.

## Module Descriptions

| Module | Responsibility |
|---|---|
| `app.py` | Creates the Flask application, registers blueprints, configures CSRF and error handling, validates required configuration, and provides the `initialize-database`, migration, and `create-admin` commands. |
| `config.py` | Reads the secret key, MySQL connection settings, session settings, and debug mode from environment variables. |
| `database.py` | Creates one MySQL connection per request, supplies dictionary cursors, commits successful transactions, rolls back failures, closes connections, and initializes the configured database from the existing schema without dropping data. |
| `routes/auth.py` | Registration, customer login, administrator login delegation, logout, CSRF-token endpoint, password hashing, and login timestamp updates. |
| `routes/services.py` | Public service listing and administrator service create, update, archive, and management listing. |
| `routes/counters.py` | Public active-counter listing and administrator counter create, update, archive, and management listing. |
| `routes/tokens.py` | Token creation, customer token/history queries, live status and estimates, token cancellation, and owner-authenticated QR image generation. |
| `routes/queue.py` | Privacy-safe public queue board, administrator queue listing, call-next and recall operations, token status transitions, priority changes, signed QR verification, and QR check-in. |
| `routes/appointments.py` | Appointment slot discovery, booking, history, cancellation, rescheduling, administrator slot and booking management, and appointment check-in. |
| `routes/notifications.py` | Authenticated read/update operations for customer email, SMS, and event notification preferences. |
| `routes/admin.py` | Administrator login/logout, dashboard summary, user and token listings, QR activity summary, notification queue processing/history, and date parsing. |
| `routes/dashboard.py` | User-specific and administrator dashboard totals, summaries, and analytics data. |
| `routes/reports.py` | Validated date-range queue reports and per-service status/duration aggregates with supported exports. |
| `routes/pages.py` | Jinja page routes for authentication, customer pages, public queue/service/help/about pages, and administrator-protected operator, token verification, and analytics pages. |
| `routes/common.py` | Shared validation, pagination, authentication decorators, and JSON error responses. |
| `routes/token_verification.py` | Creates and resolves signed token verification references using the Flask secret key. |
| `services/appointment_service.py` | Transactional slot reservation, capacity and duplicate-booking checks, cancellation, rescheduling, and appointment history. |
| `services/queue_service.py` and `services/waiting_time_service.py` | Queue ordering, state transitions, and approximate wait-time calculations. |
| `services/analytics_service.py` | Date-range validation and aggregate dashboard, service, appointment, peak-hour, and customer analytics. |
| `services/notification_dispatcher.py`, `notification_service.py`, and `notification_worker.py` | Enqueues deduplicated messages, tracks retry/delivery attempts, and processes pending outbox work. |
| `services/email_service.py` and `sms_service.py` | Optional SMTP, MSG91, and Twilio delivery adapters configured through environment settings. |
| `services/digital_pass_service.py` | Issues or retrieves a user's persistent nonce-backed QR pass reference and its hashed database representation. |
| `services/feedback_service.py` | Abstract feedback service contract; the database table exists, but no concrete submission workflow is currently exposed. |
| `static/js/` and `static/css/` | Browser-side forms, AJAX requests, polling, queue controls, responsive layout, and presentation. |
| `templates/` | Jinja page structure for authentication, customer workflows, and administration. |

## Implementation Details

### Authentication and Request Security

Passwords are stored as Werkzeug-generated hashes and checked during sign-in. Customer and administrator sessions use Flask's signed session cookie. Administrator endpoints reload the account and verify its active state and administrator record rather than trusting a client-supplied role. State-changing API calls use Flask-WTF CSRF protection. Input is validated on the server before database writes.

### Token Numbering and Duplicate Prevention

When a customer requests a token, the application locks the active service row within a database transaction, reads the MySQL service date, and selects the next number for that service and date. It inserts the token and its creation event in the same transaction. The database unique key on service, date, and number is the final duplicate-number safeguard. A second unique key prevents a registered user from holding two active tokens for one service. Duplicate-key failures return a conflict response.

### Queue Operations and Priority

Each counter belongs to one service. The call-next operation validates and locks the active counter, checks whether it already has a serving token, then selects the highest-priority waiting token using a locking read. The token update and queue-history event are committed together. Priority order is emergency, senior, then normal; creation time and token number break ties. Status transitions are checked by the backend, including waiting-to-skipped and skipped-to-waiting transitions.

### Live Queue and Waiting Estimate

The browser obtains current serving, next waiting, and waiting-total data from API queries. The user panel refreshes the selected token while it is waiting or serving; the administrator dashboard polls queue summaries every ten seconds. These updates do not reload the complete page.

For a waiting token, the predictor uses valid completed-token history from the previous 30 days to estimate service duration and historical wait. It combines customers ahead, the remaining work of currently serving tokens, active counters, and a priority factor (emergency 0.75, senior 0.85, normal 1.00). When usable history is unavailable, it uses the configured `PREDICTION_FALLBACK_MINUTES_PER_CUSTOMER` value, defaulting to five minutes per customer. If there are no active counters, the estimated wait and call time are unavailable. Predictions are rounded up to whole minutes and are not guaranteed service times.

### QR Verification

The QR image is generated with the Python `qrcode` package. Its payload is a signed reference containing a token identifier and nonce; it does not include a customer's name, email, phone number, or password. The pass record stores the nonce and its SHA-256 hash, while verification history stores a hash of the submitted signed reference. The image endpoint is restricted to the token owner. An administrator submits the scanned reference to the Flask API, which verifies the signature, nonce, token status, check-in status, and token date using MySQL's current date before returning operational details. Verification attempts and check-ins are stored in separate audit tables. The dashboard uses browser camera scanning where `BarcodeDetector` is available and also permits scanner input through the reference field.

### Appointment Booking

Administrators create dated service slots with start/end times and a capacity. Customers can view available slots, reserve one, and later review, cancel, or reschedule their own booking. The service validates that a slot is active, in the future, and has remaining capacity; it locks the slot during reservation and relies on a generated active-booking key with a unique constraint as a second duplicate-booking safeguard. Check-in links the appointment to a queue token. The optional `tokens.appointment_id` reference and generated active-appointment key prevent duplicate active tokens for one appointment.

### Notifications

Customers can independently enable email/SMS channels and token, appointment, or queue event notifications. The dispatcher checks preferences and validates recipient formats before inserting a deduplicated message into `notification_outbox`. The worker attempts delivery through configured SMTP, MSG91, or Twilio adapters and stores each attempt in `notification_logs`; failed items retain error and retry data. External delivery is not guaranteed until a provider is configured and reachable. Appointment and token actions continue even if an optional notification cannot be enqueued.

### Analytics and Reports

The administrator analytics service validates preset or custom date ranges, capped at 366 days, and calculates queue totals, completion and cancellation counts, average wait/service durations, service rankings, appointment trends, and peak hours. Customer analytics summarizes personal queue/appointment history and frequent services. The reports API validates filters before database access and provides supported data exports; results are aggregates over persisted queue and appointment records.

## Development Phases (1–7)

The project was developed as seven integrated phases. Each phase builds on the database, routes, services, templates, and tests already in place; the combined result is one Flask application rather than seven separate applications.

### Phase 1 — Database and Backend Architecture

- Added the migration runner and `schema_migrations` tracking, with additive migrations for appointment and notification tables, feedback storage, indexes, and the optional appointment reference on tokens.
- Added service contracts and backend foundations for appointment handling, notifications, waiting-time data, and feedback while preserving existing authentication and token workflows.
- Enforced key database rules such as unique booking references, one active booking per user/slot, notification deduplication, and one active token per appointment.

### Phase 2 — Waiting-Time Prediction

- Implemented statistical predictions from recent token history, using queue position, service and wait durations, priority, serving tokens, and active counter capacity.
- Added a configurable per-customer fallback when historical data is insufficient and an unavailable result when no active counter exists.
- Exposed owner-authorized prediction data to customer queue views and service-level prediction summaries to administrators. The estimate is informational, not an ML-based guarantee.

### Phase 3 — Email and SMS Notifications

- Implemented user channel/event preferences, a deduplicated database outbox, delivery-attempt logs, and best-effort notification hooks for token and queue events.
- Added SMTP email and provider-neutral SMS adapters for MSG91 and Twilio; credentials are supplied through environment configuration, not stored in the database.
- Added customer preference controls and administrator notification activity/processing. Processing is admin-triggered; a scheduled background worker and verified live provider delivery are not part of the current demonstration.

### Phase 4 — Voice Announcements

- Added browser-native Web Speech announcements for called queue tokens, including English/Hindi selection, rate and volume controls, optional customer-name setting, mute controls, and serialized playback.
- Reads recent call events from queue history and uses browser session storage to reduce repeat announcements after refresh.
- Voice settings are held in application-process memory, so they reset on restart. Speech availability and pronunciation depend on browser support and installed system voices.

### Phase 5 — Appointment Booking

- Added administrator-managed service slots and authenticated customer booking, history, cancellation, and rescheduling.
- Validates date/time, overlapping slots, duplicate active bookings, and capacity; booking transactions lock and recheck slot availability.
- Appointment check-in creates a normal-priority queue token linked through `appointment_id`; existing walk-in token flows remain available. Appointment notifications use the Phase 3 outbox when preferences and configuration permit.

### Phase 6 — Advanced Queue Management and Live Tracking

- Added owner-specific queue position/tracking, customer-ahead totals, booking-type identification, administrator queue statistics, and recent-call views.
- Added start, pause, resume, and stop controls while retaining existing counter validation, priority ordering, locking, recall, skip, cancellation, and requeue behavior.
- Reuses prediction, appointment, and notification services from earlier phases. Live pages poll existing APIs every ten seconds rather than using WebSockets; queue-operation state is process-memory based and resets when the application restarts.

### Phase 7 — Analytics and Reporting

- Added date-range and service-filtered administrative analytics for users, tokens, appointments, completion rates, wait/service durations, daily trends, peak hours, and service rankings.
- Added customer-specific token/appointment summaries, frequently used services, and recent activity.
- Added CSV and Excel-compatible `.xls` exports, plus a printable HTML report for browser print/save-to-PDF. The PDF option is not a server-generated binary PDF.

## Testing

The automated suite is located in the `tests/` directory and can be run with either `python -m unittest discover -s tests` or `python -m pytest -q`.

| Test area | Coverage in the current suite |
|---|---|
| Application and CSRF | Health response, CSRF token creation, rejection of state changes without a CSRF token, and actionable MySQL credential-error responses. |
| Database initialization | Uses the configured database name, create-if-missing behavior, existing base schema, no-drop behavior, tracked migrations, and actionable unknown-database errors. |
| User authentication | Six-character registration minimum, password hashing/session setup, successful user sign-in, and user rejection at the administrator login endpoint. |
| Administrator access | Unauthenticated and non-administrator access checks, plus administrator login behavior. |
| Token creation | Service-row lock and sequential-number query, generated token response, and duplicate-key conflict handling. |
| Queue behavior | Priority-ordered locking query, calls using distinct counters, occupied-counter conflict, skip/requeue transitions, privacy-safe public display, and serving-token recall. |
| Appointments and reports | Appointment time/date, overlap, capacity, and request validation; report date and service-filter validation. |
| Notifications | Notification preference validation and safe handling of optional enqueue/delivery failures. |
| QR verification | Signed-reference tampering check, owner QR PNG response, and administrator verification response without user contact fields. |
| Page and asset rendering | User, public information/display, operator, verification, analytics, and administrator pages plus selected static assets. |

At the time this document was prepared, **49 automated tests passed** with both pytest and unittest. Coverage includes API validation, authentication and authorization, token conflicts, queue ordering and multiple counters, appointment slot validation, reports, QR handling, database initialization and credential-error messaging, and page rendering. Most route tests mock MySQL access. A live connection attempt from this development environment was rejected with authentication error 1045, so database-backed workflows and real transaction isolation have not been verified here. Before final submission, configure valid local credentials and perform a live database setup, end-to-end registration/admin provisioning, appointment and token flow, QR check-in, and concurrent queue test. Browser smoke checks confirmed that selected pages render without horizontal overflow at mobile widths and that registration rejects mismatched passwords and malformed phone input; these checks do not replace testing on the target deployment.

## Screenshots

Insert application screenshots in the spaces below before submitting the report. Use screenshots captured from the running project and remove any real passwords, private email addresses, or other sensitive information.

1. **Customer sign-in page** - [Insert screenshot here]
2. **Customer registration page** - [Insert screenshot here]
3. **Customer dashboard** - [Insert screenshot here]
4. **Service list and token booking form** - [Insert screenshot here]
5. **Live queue with token status and QR code** - [Insert screenshot here]
6. **Appointment slots, booking, and appointment history** - [Insert screenshot here]
7. **Notification preferences** - [Insert screenshot here]
8. **Token history and queue events** - [Insert screenshot here]
9. **Administrator dashboard, analytics, and queue controls** - [Insert screenshot here]
10. **QR verification and check-in result** - [Insert screenshot here]

## Advantages and Limitations

### Advantages

- Customers can book and track a service token through a browser.
- Queues are separated by service, and services can use multiple counters.
- Token numbers and queue events are stored persistently in MySQL.
- Database constraints and transactions protect important queue operations.
- Priority handling and token-status transitions are validated by the backend.
- Administrators have service, counter, queue, user, and reporting tools in one interface.
- Appointment capacity, booking status, and notification preferences are managed through dedicated workflows.
- QR verification uses a signed reference rather than customer personal data.
- Responsive Bootstrap layouts support desktop and mobile screens.

### Limitations

- Live changes use periodic polling rather than push-based updates, so changes may take up to one polling interval to appear.
- Waiting-time figures are estimates derived from recent completed records and may differ from actual service times.
- Camera scanning depends on browser support, camera permission, and a secure context; scanner-input fallback is available.
- The application requires a reachable MySQL database for authenticated and data-backed workflows.
- Email and SMS depend on valid provider settings and external network availability; the local test environment did not verify real delivery.
- CDN-hosted front-end assets require network access unless they are served locally.
- Feedback storage is present, but a user-facing feedback workflow has not yet been implemented.
- The current project is a teaching/demo application and is not configured as a production deployment.

## Future Scope

- Replace periodic polling with Server-Sent Events or WebSockets for lower-latency queue updates.
- Add scheduled reminder delivery and delivery monitoring for the existing email/SMS notification outbox.
- Provide a cross-browser QR scanning library and more detailed scan diagnostics.
- Add configurable business hours, queue capacity, service calendars, and holidays.
- Add finer-grained administrator roles and a detailed audit interface.
- Add operational dashboards for wait-time distributions, counter utilization, and peak periods.
- Add integration tests that run against a disposable MySQL instance and concurrent booking/call scenarios.
- Add deployment configuration for HTTPS, production WSGI hosting, backups, and monitoring.

## Conclusion

The Smart Queue Management System demonstrates how a small web application can coordinate customer token requests, appointments, and staff queue operations using Flask, MySQL, and a responsive Bootstrap interface. Its database schema separates users, administrators, services, counters, tokens, appointments, notification records, QR passes, and queue events. Transactions and constraints support sequential numbering, appointment capacity, and queue consistency; priority order, polling-based status updates, waiting estimates, notification preferences, analytics, and signed QR check-in extend the core workflow.

The automated tests provide useful coverage of validation and route behavior, although most database access is mocked. Final acceptance should include a live MySQL setup, end-to-end registration and administrator provisioning, and a concurrent queue test in the target demonstration environment. Further development can add push-based queue updates, scheduled reminders, expanded analytics, and production deployment controls.

## Bibliography

1. Pallets Projects. *Flask Documentation*. https://flask.palletsprojects.com/
2. Oracle. *MySQL 8.0 Reference Manual*. https://dev.mysql.com/doc/refman/8.0/en/
3. Bootstrap Team. *Bootstrap 5.3 Documentation*. https://getbootstrap.com/docs/5.3/
4. Python Software Foundation. *Python 3 Documentation*. https://docs.python.org/3/
5. Pallets Projects. *ItsDangerous Documentation*. https://itsdangerous.palletsprojects.com/
6. Lincoln Loop. *python-qrcode project*. https://github.com/lincolnloop/python-qrcode
7. Mozilla. *MDN Web Docs: Fetch API*. https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API
8. Smart Queue Management System project source code: `app.py`, `routes/`, `database/smart_queue.sql`, `templates/`, `static/`, and `tests/`.