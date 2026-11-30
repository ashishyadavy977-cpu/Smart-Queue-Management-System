# Phase 1 Report - Database and Backend Architecture Upgrade

## 1. Database Changes

Phase 1 adds additive database objects only. Existing tables and existing
columns are preserved. A migration tracking table and one optional appointment
reference on `tokens` were added.

Live disposable-MySQL execution was not available in this environment because
no MySQL/MariaDB server or configured MySQL environment variables were present.
Migration SQL and architecture tests were validated locally; no production or
destructive SQL was executed.

## 2. New Tables

- `schema_migrations`
- `appointment_time_slots`
- `appointments`
- `notification_preferences`
- `notification_outbox`
- `notification_logs`
- `feedback`

## 3. Relationships

- `appointment_time_slots.service_id -> services.service_id`
- `appointments.user_id -> users.user_id`
- `appointments.service_id -> services.service_id`
- `appointments.slot_id -> appointment_time_slots.slot_id`
- Composite appointment reference:
  `appointments(service_id, slot_id) -> appointment_time_slots(service_id, slot_id)`
- `notification_preferences.user_id -> users.user_id`
- `notification_outbox.user_id -> users.user_id`
- `notification_logs.outbox_id -> notification_outbox.outbox_id`
- `feedback.user_id -> users.user_id`
- `feedback.token_id -> tokens.token_id`
- `feedback.service_id -> services.service_id`
- Optional `tokens.appointment_id -> appointments.appointment_id`

Existing foreign-key relationships were not altered.

## 4. Migration Files

- `000_create_migration_tracking.sql`
- `001_create_appointment_tables.sql`
- `002_create_notification_tables.sql`
- `003_create_feedback_table.sql`
- `004_add_required_indexes.sql`
- `005_link_appointment_tokens.sql`

The migration runner uses SHA-256 checksums and records completed versions in
`schema_migrations`. Already recorded versions are skipped.


## 5. Backend Files Created

- `services/appointment_service.py`
- `services/notification_service.py`
- `services/waiting_time_service.py`
- `services/feedback_service.py`
- `services/__init__.py`

These files provide interfaces and prediction data access only. Full feature
implementations are intentionally deferred.

## 6. Existing Files Modified

- `database.py`: migration runner and tracking
- `app.py`: `migrate-database` CLI command
- `config.py`: application timezone and prediction fallback configuration
- `.env.example`: placeholder configuration only
- `tests/test_phase1_architecture.py`: Phase 1 architecture tests

No authentication or token-generation logic was changed.

## 7. Indexes and Constraints

Key constraints include:

- Unique appointment booking reference
- Unique active user/slot booking key
- Slot end-time and capacity checks
- One active appointment token per appointment
- Unique feedback per token
- Rating check from 1 through 5
- Unique notification deduplication key
- Notification status/check indexes
- Appointment and service indexes

Capacity greater than one is not represented by a simple unique constraint.
It must be enforced transactionally by locking the slot row and counting active
appointments before insert.

## 8. Test Results

Executed with the mock-based suite:

```text
python -m unittest discover -s tests
```

Result: 31 tests passed, 0 failed after Phase 1 and before Phase 2 work
started.

Coverage includes migration file numbering/documentation and waiting-time
input validation. Live MySQL migration tests remain pending in an environment
with disposable MySQL.

## 9. Errors Encountered

- No MySQL CLI/server was available in the workspace, so live schema execution
  could not be performed.
- No MySQL environment variables were configured.
- Migration 004 and 005 must be re-executed only through tracking or against a
  disposable database; manual reruns are not guaranteed to be idempotent.

## 10. Remaining Tasks

- Run migrations against a disposable MySQL 8 database.
- Confirm live foreign keys and generated-column constraints.
- Test concurrent appointment capacity.
- Implement appointment, notification, feedback, and AI feature logic in later
  phases.
