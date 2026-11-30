-- Version: 006
-- Purpose: Add per-event notification preference switches to existing preferences.
-- Safe rerun: CREATE migration tracking prevents repeated execution.
-- Rollback: ALTER TABLE notification_preferences
--           DROP COLUMN queue_updates_enabled,
--           DROP COLUMN appointment_reminder_enabled,
--           DROP COLUMN token_status_enabled;

ALTER TABLE notification_preferences
    ADD COLUMN IF NOT EXISTS token_status_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS appointment_reminder_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS queue_updates_enabled BOOLEAN NOT NULL DEFAULT TRUE;
