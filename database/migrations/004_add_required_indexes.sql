-- Version: 004
-- Purpose: Add indexes for future notification and appointment queries.
-- Safe rerun: This migration is skipped automatically after its version is
--             recorded. Manual rerun can return duplicate-index errors.
-- Rollback: DROP INDEX idx_appointment_slots_active_date ON appointment_time_slots;
--           DROP INDEX idx_appointments_user_created ON appointments;

CREATE INDEX idx_appointment_slots_active_date
    ON appointment_time_slots (is_active, appointment_date);

CREATE INDEX idx_appointments_user_created
    ON appointments (user_id, created_at);
