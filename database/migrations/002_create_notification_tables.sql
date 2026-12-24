-- Version: 002
-- Purpose: Add notification preferences, retry-safe outbox, and delivery logs.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: Drop logs, outbox, then preferences.

CREATE TABLE IF NOT EXISTS notification_preferences (
    preference_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    email_enabled INTEGER NOT NULL DEFAULT 1,
    sms_enabled INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notification_outbox (
    outbox_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    notification_type TEXT NOT NULL CHECK (notification_type IN ('token', 'appointment', 'reminder')),
    delivery_channel TEXT NOT NULL CHECK (delivery_channel IN ('email', 'sms')),
    recipient TEXT NOT NULL,
    subject TEXT,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'sent', 'failed')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    provider_reference TEXT,
    error_details TEXT,
    deduplication_key TEXT UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TEXT,
    next_attempt_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_notification_outbox_work
    ON notification_outbox (status, next_attempt_at, created_at);
CREATE INDEX IF NOT EXISTS idx_notification_outbox_user_type
    ON notification_outbox (user_id, notification_type);

CREATE TABLE IF NOT EXISTS notification_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    outbox_id INTEGER NOT NULL REFERENCES notification_outbox (outbox_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('processing', 'sent', 'failed')),
    provider_reference TEXT,
    error_details TEXT,
    attempt_number INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_notification_logs_outbox
    ON notification_logs (outbox_id, created_at);
