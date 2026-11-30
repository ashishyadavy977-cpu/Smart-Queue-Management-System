-- Version: 005
-- Purpose: Add an optional appointment reference to tokens and prevent
--          multiple active tokens from being generated for one appointment.
-- Safe rerun: CREATE TABLE migration logic verifies columns/indexes.
-- Rollback: DROP INDEX uq_tokens_one_appointment; ALTER TABLE tokens
--           DROP FOREIGN KEY fk_tokens_appointment,
--           DROP COLUMN appointment_id;
--           Run only after restoring appointment records if required.

ALTER TABLE tokens
    ADD COLUMN appointment_id BIGINT UNSIGNED NULL,
    ADD INDEX idx_tokens_appointment (appointment_id);

ALTER TABLE tokens
    ADD CONSTRAINT fk_tokens_appointment
        FOREIGN KEY (appointment_id) REFERENCES appointments (appointment_id)
        ON UPDATE CASCADE ON DELETE RESTRICT;

ALTER TABLE tokens
    ADD COLUMN active_appointment_key
        VARCHAR(64) GENERATED ALWAYS AS (
            CASE WHEN appointment_id IS NOT NULL
                  AND status IN ('waiting', 'serving')
            THEN CAST(appointment_id AS CHAR)
            ELSE NULL END
        ) STORED;

ALTER TABLE tokens
    ADD UNIQUE KEY uq_tokens_one_active_per_appointment
        (active_appointment_key);
