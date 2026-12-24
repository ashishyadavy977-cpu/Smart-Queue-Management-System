-- Version: 003
-- Purpose: Store one owner-verified rating per completed token.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: Drop feedback.

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    token_id INTEGER NOT NULL UNIQUE REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    service_id INTEGER NOT NULL REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    moderation_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (moderation_status IN ('pending', 'approved', 'rejected')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_feedback_service_moderation
    ON feedback (service_id, moderation_status);
CREATE INDEX IF NOT EXISTS idx_feedback_user ON feedback (user_id);
