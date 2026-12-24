-- Version: 006
-- Purpose: Add per-event notification preference switches.
-- Safe rerun: Migration tracking prevents repeated execution.
-- Rollback: Remove the added preference columns.

ALTER TABLE notification_preferences
    ADD COLUMN token_status_enabled INTEGER NOT NULL DEFAULT 1;
ALTER TABLE notification_preferences
    ADD COLUMN appointment_reminder_enabled INTEGER NOT NULL DEFAULT 1;
ALTER TABLE notification_preferences
    ADD COLUMN queue_updates_enabled INTEGER NOT NULL DEFAULT 1;
