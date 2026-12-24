-- Version: 007
-- Purpose: Store digital pass references and QR verification/check-in history.
-- Safe rerun: CREATE TABLE IF NOT EXISTS and migration tracking prevent repeats.
-- Rollback: Drop check-ins, verification logs, then digital passes.

CREATE TABLE IF NOT EXISTS qr_digital_passes (
    pass_id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id INTEGER NOT NULL UNIQUE REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    reference_hash TEXT NOT NULL UNIQUE,
    nonce TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    regenerated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_qr_pass_created ON qr_digital_passes (created_at);

CREATE TABLE IF NOT EXISTS qr_verification_logs (
    verification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id INTEGER REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    reference_hash TEXT,
    verification_result TEXT NOT NULL CHECK (verification_result IN (
        'valid', 'invalid', 'expired', 'cancelled', 'completed', 'checked_in', 'not_found'
    )),
    admin_user_id INTEGER REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    verified_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_qr_verification_token
    ON qr_verification_logs (token_id, verified_at);
CREATE INDEX IF NOT EXISTS idx_qr_verification_admin
    ON qr_verification_logs (admin_user_id, verified_at);

CREATE TABLE IF NOT EXISTS qr_check_ins (
    check_in_id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id INTEGER NOT NULL UNIQUE REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    admin_user_id INTEGER REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    check_in_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_qr_check_in_time ON qr_check_ins (check_in_at);
