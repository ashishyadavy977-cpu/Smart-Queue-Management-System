-- Version: 002
-- Purpose: Add notification preferences, retry-safe outbox, and delivery logs.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: DROP TABLE notification_logs, notification_outbox,
--           notification_preferences in that order.

CREATE TABLE IF NOT EXISTS notification_preferences (
    preference_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    sms_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (preference_id),
    UNIQUE KEY uq_notification_preferences_user (user_id),
    CONSTRAINT fk_notification_preferences_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notification_outbox (
    outbox_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NULL,
    notification_type ENUM('token', 'appointment', 'reminder') NOT NULL,
    delivery_channel ENUM('email', 'sms') NOT NULL,
    recipient VARCHAR(320) NOT NULL,
    subject VARCHAR(255) NULL,
    message VARCHAR(2000) NOT NULL,
    status ENUM('pending', 'processing', 'sent', 'failed') NOT NULL DEFAULT 'pending',
    retry_count INT UNSIGNED NOT NULL DEFAULT 0,
    provider_reference VARCHAR(255) NULL,
    error_details VARCHAR(1000) NULL,
    deduplication_key VARCHAR(128) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMP NULL,
    next_attempt_at TIMESTAMP NULL,
    PRIMARY KEY (outbox_id),
    UNIQUE KEY uq_notification_outbox_deduplication (deduplication_key),
    KEY idx_notification_outbox_work (status, next_attempt_at, created_at),
    KEY idx_notification_outbox_user_type (user_id, notification_type),
    CONSTRAINT fk_notification_outbox_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notification_logs (
    log_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    outbox_id BIGINT UNSIGNED NOT NULL,
    status ENUM('processing', 'sent', 'failed') NOT NULL,
    provider_reference VARCHAR(255) NULL,
    error_details VARCHAR(1000) NULL,
    attempt_number INT UNSIGNED NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (log_id),
    KEY idx_notification_logs_outbox (outbox_id, created_at),
    CONSTRAINT fk_notification_logs_outbox
        FOREIGN KEY (outbox_id) REFERENCES notification_outbox (outbox_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB;
