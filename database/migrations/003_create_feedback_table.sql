-- Version: 003
-- Purpose: Store one owner-verified rating per completed token.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: DROP TABLE feedback.

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    token_id BIGINT UNSIGNED NOT NULL,
    service_id INT UNSIGNED NOT NULL,
    rating TINYINT UNSIGNED NOT NULL,
    comment VARCHAR(2000) NULL,
    moderation_status ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (feedback_id),
    UNIQUE KEY uq_feedback_token (token_id),
    KEY idx_feedback_service_moderation (service_id, moderation_status),
    KEY idx_feedback_user (user_id),
    CONSTRAINT chk_feedback_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT fk_feedback_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_feedback_token
        FOREIGN KEY (token_id) REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_feedback_service
        FOREIGN KEY (service_id) REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;
