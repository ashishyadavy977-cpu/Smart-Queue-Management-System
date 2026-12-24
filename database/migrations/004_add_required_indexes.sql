-- Version: 004
-- Purpose: Add indexes for future notification and appointment queries.
-- Safe rerun: Migration tracking prevents repeated execution.
-- Rollback: Drop both indexes.

CREATE INDEX IF NOT EXISTS idx_appointment_slots_active_date
    ON appointment_time_slots (is_active, appointment_date);
CREATE INDEX IF NOT EXISTS idx_appointments_user_created
    ON appointments (user_id, created_at);
