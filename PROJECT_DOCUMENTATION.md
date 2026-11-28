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

The application uses HTML, CSS, JavaScript, and Bootstrap 5 for its browser interface. JavaScript requests update queue information without a full-page refresh. Automated tests cover validation, authentication behavior, token and queue route logic, QR handling, and page rendering. Database integration must be verified in an environment with a configured MySQL server.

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
- Allocate sequential token numbers per service and service date.
- Prevent a registered customer from holding multiple active tokens for the same service.
- Maintain independent queues for different services and support multiple counters per service.
- Allow authorized staff to call the next token and update a token's status.
- Apply emergency, senior, and normal priority ordering to waiting tokens.
- Display current serving tokens, the next waiting token, and the total waiting count.
- Estimate waiting time using completed service-duration records and the number of active counters.
- Provide a signed QR verification reference without embedding personal information in the QR payload.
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

- **Customer panel:** registration, sign-in, service browsing, token booking, token history, live queue status, cancellation of a waiting token, and display of the token QR image.
- **Administrator panel:** account and token views, service and counter management, queue operations, priority assignment, QR verification, and reports.

Token data is stored in MySQL. The customer panel requests queue status through the Flask API; the browser polls while the selected token is waiting or serving. The administrator dashboard also refreshes queue and summary data periodically. These are polling updates rather than a WebSocket connection.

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
| Development tools | Visual Studio Code or another code editor; MySQL command-line client for database setup |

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

3. Create the database, tables, sample services, and disabled administrator seed record:

   ```bash
   mysql -u root -p < database/smart_queue.sql
   ```

4. Configure the application in the same terminal. Use a fresh secret key and your local MySQL credentials. The cookie setting shown is for local HTTP development only.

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

For convenience, direct `python app.py` execution supplies a temporary development secret, standard local MySQL defaults, and `SESSION_COOKIE_SECURE=0` when those environment variables are missing. The secret changes at each restart, so sessions do not persist across restarts. A MySQL server and initialized schema are still required for database-backed features. Flask CLI and WSGI imports continue to require explicit environment configuration.

## System Architecture

The system follows a browser-client, application-server, and relational-database architecture. The browser renders server templates and performs JSON requests. Flask blueprints validate requests and enforce access rules. The database helper provides a request-scoped MySQL connection and transaction context manager. MySQL stores persistent system records.

```mermaid
flowchart LR
    CUSTOMER[Customer browser]
    ADMIN[Administrator browser]
    UI[HTML, CSS, JavaScript, Bootstrap 5]
    FLASK[Flask application and route blueprints]
    AUTH[Session authentication and CSRF checks]
    DBLAYER[MySQL connector and transaction helpers]
    MYSQL[(MySQL database)]

    CUSTOMER --> UI
    ADMIN --> UI
    UI <-->|HTTP pages and JSON requests| FLASK
    FLASK --> AUTH
    AUTH --> FLASK
    FLASK <--> DBLAYER
    DBLAYER <--> MYSQL
```

## Data Flow Diagrams

### DFD Level 0: Context Diagram

The application is shown as one process. Customers and administrators exchange data with it; persistence is handled internally by the application.

```mermaid
flowchart LR
    CUSTOMER[Customer]
    SYSTEM((0. Smart Queue Management System))
    ADMIN[Administrator]

    CUSTOMER -->|Registration, sign-in, service choice, token request| SYSTEM
    SYSTEM -->|Token number, queue position, status, QR image| CUSTOMER
    ADMIN -->|Sign-in, service and counter changes, queue actions| SYSTEM
    SYSTEM -->|Queue view, reports, verification result| ADMIN
```

### DFD Level 1: Main Processes and Data Stores

```mermaid
flowchart LR
    CUSTOMER[Customer]
    ADMIN[Administrator]

    P1((1.0 Account and authentication))
    P2((2.0 Service and counter management))
    P3((3.0 Token and queue processing))
    P4((4.0 Reporting and history))
    P5((5.0 QR verification))

    D1[(D1 Users and admins)]
    D2[(D2 Services and counters)]
    D3[(D3 Tokens)]
    D4[(D4 Queue history)]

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

    ADMIN -->|Date range and report request| P4
    P4 --> D3
    P4 --> D4
    P4 -->|Summary and history| ADMIN

    CUSTOMER -->|Token QR image request| P5
    ADMIN -->|Scanned signed reference| P5
    P5 --> D3
    P5 -->|QR image or verification result| CUSTOMER
    P5 -->|Verification result| ADMIN
```

## Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o| ADMINS : has
    USERS o|--o{ TOKENS : books
    SERVICES ||--o{ COUNTERS : provides
    SERVICES ||--o{ TOKENS : categorizes
    COUNTERS o|--o{ TOKENS : serves
    TOKENS ||--o{ QUEUE_HISTORY : records
    USERS o|--o{ QUEUE_HISTORY : changes
    COUNTERS o|--o{ QUEUE_HISTORY : referenced_by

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
    QUEUE_HISTORY {
        bigint queue_history_id PK
        bigint token_id FK
        int counter_id FK
        bigint changed_by_user_id FK
        enum event_type
        enum status
    }
```

`user_id` is optional on a token to support walk-in records. A counter may be unassigned while a token is waiting. The diagram omits timestamp and descriptive attributes to remain readable; the data dictionary below lists them.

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

Important indexes include the service/date/status/priority/creation queue index, a counter/status index, a user-token index, and a token-history/time index. Foreign-key delete rules preserve referenced token and service history. Services and counters are normally archived by setting `is_active` to false rather than physically deleting them.

## Module Descriptions

| Module | Responsibility |
|---|---|
| `app.py` | Creates the Flask application, registers blueprints, configures CSRF and error handling, validates required configuration, and provides the `create-admin` command. |
| `config.py` | Reads the secret key, MySQL connection settings, session settings, and debug mode from environment variables. |
| `database.py` | Creates one MySQL connection per request, supplies dictionary cursors, commits successful transactions, rolls back failures, and closes connections. |
| `routes/auth.py` | Registration, customer login, administrator login delegation, logout, CSRF-token endpoint, password hashing, and login timestamp updates. |
| `routes/services.py` | Public service listing and administrator service create, update, archive, and management listing. |
| `routes/counters.py` | Public active-counter listing and administrator counter create, update, archive, and management listing. |
| `routes/tokens.py` | Token creation, customer token/history queries, live status and estimates, token cancellation, and owner-authenticated QR image generation. |
| `routes/queue.py` | Privacy-safe public queue board, administrator queue listing, call-next and recall operations, token status transitions, priority changes, and signed QR verification. |
| `routes/admin.py` | Administrator login/logout, dashboard summary, user listing, token listing, and date parsing. |
| `routes/dashboard.py` | User-specific or administrator dashboard totals and service summaries. |
| `routes/reports.py` | Date-range queue reports and per-service status/duration aggregates. |
| `routes/pages.py` | Jinja page routes for authentication, customer pages, public queue/service/help/about pages, and administrator-protected operator, token verification, and analytics pages. |
| `routes/common.py` | Shared validation, pagination, authentication decorators, and JSON error responses. |
| `routes/token_verification.py` | Creates and resolves signed token verification references using the Flask secret key. |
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

For a waiting token, the estimate uses the average duration between `called_at` and `completed_at` for completed tokens in the previous 30 days. It combines the token's priority-aware queue position with the number of currently serving tokens and divides the estimated work by the count of active counters for that service. The estimate is unavailable when there is no completed-duration history or no active counter. It is an approximation, not a guaranteed service time.

### QR Verification

The QR image is generated with the Python `qrcode` package. Its payload is a signed reference containing a token identifier; it does not include a customer's name, email, phone number, or password. The image endpoint is restricted to the token owner. An administrator submits the scanned reference to the Flask API, which verifies the signature and then checks the token record in MySQL before returning operational details and status. The dashboard uses browser camera scanning where `BarcodeDetector` is available and also permits scanner input through the reference field.

## Testing

The automated suite is located in `tests/test_api.py` and is run with `python -m unittest discover -s tests`.

| Test area | Coverage in the current suite |
|---|---|
| Application and CSRF | Health response, CSRF token creation, and rejection of state changes without a CSRF token. |
| User authentication | Registration validation, password hashing/session setup, successful user sign-in, and user rejection at the administrator login endpoint. |
| Administrator access | Unauthenticated and non-administrator access checks, plus administrator login behavior. |
| Token creation | Service-row lock and sequential-number query, generated token response, and duplicate-key conflict handling. |
| Queue behavior | Priority-ordered locking query, calls using distinct counters, occupied-counter conflict, skip/requeue transitions, privacy-safe public display, and serving-token recall. |
| QR verification | Signed-reference tampering check, owner QR PNG response, and administrator verification response without user contact fields. |
| Page and asset rendering | User, public information/display, operator, verification, analytics, and administrator pages plus selected static assets. |

At the time this document was prepared, **27 automated tests passed**. The route tests mock most MySQL access; a live database smoke test was also performed during development. A production database setup and end-to-end concurrent-transaction test must still be run in the target environment. Mocked tests cannot prove deployment connectivity or real transaction isolation under production load.

## Screenshots

Insert application screenshots in the spaces below before submitting the report. Use screenshots captured from the running project and remove any real passwords, private email addresses, or other sensitive information.

1. **Customer sign-in page** - [Insert screenshot here]
2. **Customer registration page** - [Insert screenshot here]
3. **Customer dashboard** - [Insert screenshot here]
4. **Service list and token booking form** - [Insert screenshot here]
5. **Live queue with token status and QR code** - [Insert screenshot here]
6. **Token history and queue events** - [Insert screenshot here]
7. **Administrator dashboard and queue controls** - [Insert screenshot here]
8. **QR verification result** - [Insert screenshot here]

## Advantages and Limitations

### Advantages

- Customers can book and track a service token through a browser.
- Queues are separated by service, and services can use multiple counters.
- Token numbers and queue events are stored persistently in MySQL.
- Database constraints and transactions protect important queue operations.
- Priority handling and token-status transitions are validated by the backend.
- Administrators have service, counter, queue, user, and reporting tools in one interface.
- QR verification uses a signed reference rather than customer personal data.
- Responsive Bootstrap layouts support desktop and mobile screens.

### Limitations

- Live changes use periodic polling rather than push-based updates, so changes may take up to one polling interval to appear.
- Waiting-time figures are estimates derived from recent completed records and may differ from actual service times.
- Camera scanning depends on browser support, camera permission, and a secure context; scanner-input fallback is available.
- The application requires a reachable MySQL database for authenticated and data-backed workflows.
- CDN-hosted front-end assets require network access unless they are served locally.
- The current project is a teaching/demo application and is not configured as a production deployment.

## Future Scope

- Replace periodic polling with Server-Sent Events or WebSockets for lower-latency queue updates.
- Add SMS, email, or browser notifications for token calls and status changes.
- Provide a cross-browser QR scanning library and more detailed scan diagnostics.
- Add configurable business hours, queue capacity, service calendars, and holidays.
- Add finer-grained administrator roles and a detailed audit interface.
- Add operational dashboards for wait-time distributions, counter utilization, and peak periods.
- Add integration tests that run against a disposable MySQL instance and concurrent booking/call scenarios.
- Add deployment configuration for HTTPS, production WSGI hosting, backups, and monitoring.

## Conclusion

The Smart Queue Management System demonstrates how a small web application can coordinate customer token requests and staff queue operations using Flask, MySQL, and a responsive Bootstrap interface. Its database schema separates users, administrators, services, counters, tokens, and queue events. Transactions and constraints support sequential numbering and queue consistency; priority order, polling-based status updates, waiting estimates, and signed QR verification extend the core workflow.

The automated tests provide useful coverage of validation and route behavior. Final acceptance should include a live MySQL setup, end-to-end registration and administrator provisioning, and a concurrent queue test in the target demonstration environment. The project provides a practical foundation for further work in real-time notification, reporting, and production deployment.

## Bibliography

1. Pallets Projects. *Flask Documentation*. https://flask.palletsprojects.com/
2. Oracle. *MySQL 8.0 Reference Manual*. https://dev.mysql.com/doc/refman/8.0/en/
3. Bootstrap Team. *Bootstrap 5.3 Documentation*. https://getbootstrap.com/docs/5.3/
4. Python Software Foundation. *Python 3 Documentation*. https://docs.python.org/3/
5. Pallets Projects. *ItsDangerous Documentation*. https://itsdangerous.palletsprojects.com/
6. Lincoln Loop. *python-qrcode project*. https://github.com/lincolnloop/python-qrcode
7. Mozilla. *MDN Web Docs: Fetch API*. https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API
8. Smart Queue Management System project source code: `app.py`, `routes/`, `database/smart_queue.sql`, `templates/`, `static/`, and `tests/`.