-- Version: 007
-- Purpose: Store digital pass references and administrative QR verification/check-in history.
-- Safe rerun: CREATE TABLE IF NOT EXISTS and migration tracking prevent repeat execution.
-- Rollback: DROP TABLE qr_check_ins, qr_verification_logs, qr_digital_passes.

CREATE TABLE IF NOT EXISTS qr_digital_passes (
    pass_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    token_id BIGINT UNSIGNED NOT NULL,
    reference_hash CHAR(64) NOT NULL,
    nonce VARCHAR(64) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    regenerated_at TIMESTAMP NULL,
    PRIMARY KEY (pass_id),
    UNIQUE KEY uq_qr_pass_token (token_id),
    UNIQUE KEY uq_qr_pass_reference_hash (reference_hash),
    UNIQUE KEY uq_qr_pass_nonce (nonce),
    KEY idx_qr_pass_created (created_at),
    CONSTRAINT fk_qr_pass_token
        FOREIGN KEY (token_id) REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS qr_verification_logs (
    verification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    token_id BIGINT UNSIGNED NULL,
    reference_hash CHAR(64) NULL,
    verification_result ENUM(
        'valid',
        'invalid',
        'expired',
        'cancelled',
        'completed',
        'checked_in',
        'not_found'
    ) NOT NULL,
    admin_user_id BIGINT UNSIGNED NULL,
    verified_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (verification_id),
    KEY idx_qr_verification_token (token_id, verified_at),
    KEY idx_qr_verification_admin (admin_user_id, verified_at),
    CONSTRAINT fk_qr_verification_token
        FOREIGN KEY (token_id) REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_qr_verification_admin
        FOREIGN KEY (admin_user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS qr_check_ins (
    check_in_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    token_id BIGINT UNSIGNED NOT NULL,
    admin_user_id BIGINT UNSIGNED NULL,
    check_in_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (check_in_id),
    UNIQUE KEY uq_qr_check_in_token (token_id),
    KEY idx_qr_check_in_time (check_in_at),
    CONSTRAINT fk_qr_check_in_token
        FOREIGN KEY (token_id) REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_qr_check_in_admin
        FOREIGN KEY (admin_user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;
