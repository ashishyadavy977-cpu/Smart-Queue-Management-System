-- Version: 005
-- Purpose: Link optional appointment references to tokens.
-- Safe rerun: Migration tracking prevents repeated execution.
-- Rollback: Remove the appointment indexes and columns.

ALTER TABLE tokens ADD COLUMN appointment_id INTEGER REFERENCES appointments (appointment_id)
    ON UPDATE CASCADE ON DELETE RESTRICT;
ALTER TABLE tokens ADD COLUMN active_appointment_key TEXT GENERATED ALWAYS AS (
    CASE WHEN appointment_id IS NOT NULL AND status IN ('waiting', 'serving')
    THEN CAST(appointment_id AS TEXT) ELSE NULL END
) VIRTUAL;
CREATE INDEX IF NOT EXISTS idx_tokens_appointment ON tokens (appointment_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_tokens_one_active_per_appointment
    ON tokens (active_appointment_key);
