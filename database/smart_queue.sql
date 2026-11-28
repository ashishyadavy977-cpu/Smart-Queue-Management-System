CREATE DATABASE IF NOT EXISTS smart_queue_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE smart_queue_db;

CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(254) NOT NULL,
    phone VARCHAR(25) NULL,
    password_hash VARCHAR(255) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    last_login_at TIMESTAMP NULL,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_users_email (email),
    UNIQUE KEY uq_users_phone (phone),
    CONSTRAINT chk_users_active_password_hash
        CHECK (is_active = FALSE OR password_hash IS NOT NULL)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS admins (
    admin_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    role ENUM('admin', 'super_admin') NOT NULL DEFAULT 'admin',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (admin_id),
    UNIQUE KEY uq_admins_user (user_id),
    CONSTRAINT fk_admins_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE
        ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS services (
    service_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    service_code VARCHAR(20) NOT NULL,
    name VARCHAR(100) NOT NULL,
    description VARCHAR(255) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (service_id),
    UNIQUE KEY uq_services_code (service_code),
    UNIQUE KEY uq_services_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS counters (
    counter_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    service_id INT UNSIGNED NOT NULL,
    counter_code VARCHAR(20) NOT NULL,
    name VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (counter_id),
    UNIQUE KEY uq_counters_service_code (service_id, counter_code),
    UNIQUE KEY uq_counters_service_name (service_id, name),
    UNIQUE KEY uq_counters_service_id (service_id, counter_id),
    CONSTRAINT fk_counters_service
        FOREIGN KEY (service_id) REFERENCES services (service_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tokens (
    token_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    service_id INT UNSIGNED NOT NULL,
    token_date DATE NOT NULL,
    token_number INT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NULL,
    counter_id INT UNSIGNED NULL,
    priority_type ENUM('normal', 'senior', 'emergency')
        NOT NULL DEFAULT 'normal',
    status ENUM('waiting', 'serving', 'completed', 'skipped', 'cancelled')
        NOT NULL DEFAULT 'waiting',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    called_at TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    active_user_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (
            CASE
                WHEN user_id IS NOT NULL
                    AND status IN ('waiting', 'serving')
                THEN user_id
                ELSE NULL
            END
        ) STORED,
    PRIMARY KEY (token_id),
    UNIQUE KEY uq_tokens_service_date_number
        (service_id, token_date, token_number),
    UNIQUE KEY uq_tokens_one_active_per_user_service
        (service_id, active_user_id),
    KEY idx_tokens_queue
        (service_id, token_date, status, priority_type, created_at),
    KEY idx_tokens_counter_status (counter_id, status),
    KEY idx_tokens_user (user_id),
    CONSTRAINT fk_tokens_service
        FOREIGN KEY (service_id) REFERENCES services (service_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_tokens_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON UPDATE RESTRICT
        ON DELETE RESTRICT,
    CONSTRAINT fk_tokens_service_counter
        FOREIGN KEY (service_id, counter_id)
        REFERENCES counters (service_id, counter_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS queue_history (
    queue_history_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    token_id BIGINT UNSIGNED NOT NULL,
    event_type ENUM(
        'created',
        'called',
        'completed',
        'skipped',
        'cancelled',
        'requeued',
        'priority_changed',
        'counter_assigned'
    ) NOT NULL,
    status ENUM('waiting', 'serving', 'completed', 'skipped', 'cancelled')
        NOT NULL,
    counter_id INT UNSIGNED NULL,
    changed_by_user_id BIGINT UNSIGNED NULL,
    note VARCHAR(255) NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (queue_history_id),
    KEY idx_queue_history_token_time (token_id, changed_at),
    KEY idx_queue_history_actor (changed_by_user_id),
    CONSTRAINT fk_queue_history_token
        FOREIGN KEY (token_id) REFERENCES tokens (token_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_queue_history_counter
        FOREIGN KEY (counter_id) REFERENCES counters (counter_id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,
    CONSTRAINT fk_queue_history_user
        FOREIGN KEY (changed_by_user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE
        ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO services (service_code, name, description)
SELECT 'GEN', 'General Enquiry', 'General information and assistance'
WHERE NOT EXISTS (
    SELECT 1 FROM services WHERE service_code = 'GEN'
);

INSERT INTO services (service_code, name, description)
SELECT 'STU', 'Student Services', 'Student records and academic assistance'
WHERE NOT EXISTS (
    SELECT 1 FROM services WHERE service_code = 'STU'
);

INSERT INTO services (service_code, name, description)
SELECT 'FEE', 'Fee Payment', 'Student fee and payment assistance'
WHERE NOT EXISTS (
    SELECT 1 FROM services WHERE service_code = 'FEE'
);

-- This disabled account has no password hash and cannot be used to log in.
-- Set a password hash from the Flask application before activating it.
INSERT INTO users (full_name, email, password_hash, is_active)
SELECT 'Sample Queue Administrator', 'queue-admin@example.test', NULL, FALSE
WHERE NOT EXISTS (
    SELECT 1 FROM users WHERE email = 'queue-admin@example.test'
);

INSERT INTO admins (user_id, role)
SELECT user_id, 'super_admin'
FROM users
WHERE email = 'queue-admin@example.test'
  AND NOT EXISTS (
      SELECT 1 FROM admins
      WHERE admins.user_id = users.user_id
  );
