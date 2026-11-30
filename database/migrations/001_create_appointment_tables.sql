-- Version: 001
-- Purpose: Add appointment slots and bookings without changing existing tables.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: DROP TABLE appointments, appointment_time_slots after removing
--           the optional tokens.appointment_id foreign key and column.

CREATE TABLE IF NOT EXISTS appointment_time_slots (
    slot_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    service_id INT UNSIGNED NOT NULL,
    appointment_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    capacity INT UNSIGNED NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (slot_id),
    UNIQUE KEY uq_appointment_slots_service_slot (service_id, slot_id),
    KEY idx_appointment_slots_service_date (service_id, appointment_date, is_active),
    KEY idx_appointment_slots_time_range (appointment_date, start_time, end_time),
    CONSTRAINT chk_appointment_slot_time
        CHECK (end_time > start_time),
    CONSTRAINT chk_appointment_slot_capacity
        CHECK (capacity >= 1),
    CONSTRAINT fk_appointment_slot_service
        FOREIGN KEY (service_id) REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS appointments (
    appointment_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    service_id INT UNSIGNED NOT NULL,
    slot_id BIGINT UNSIGNED NOT NULL,
    booking_reference VARCHAR(64) NOT NULL,
    status ENUM('booked', 'confirmed', 'checked_in', 'completed', 'cancelled', 'no_show')
        NOT NULL DEFAULT 'booked',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    active_booking_key VARCHAR(96)
        GENERATED ALWAYS AS (
            CASE WHEN status IN ('booked', 'confirmed', 'checked_in')
            THEN CONCAT(user_id, ':', slot_id)
            ELSE NULL END
        ) STORED,
    PRIMARY KEY (appointment_id),
    UNIQUE KEY uq_appointments_booking_reference (booking_reference),
    UNIQUE KEY uq_appointments_active_user_slot (active_booking_key),
    KEY idx_appointments_user_status (user_id, status),
    KEY idx_appointments_service_status (service_id, status),
    KEY idx_appointments_slot_status (slot_id, status),
    CONSTRAINT fk_appointments_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_appointments_service
        FOREIGN KEY (service_id) REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_appointments_slot
        FOREIGN KEY (service_id, slot_id)
        REFERENCES appointment_time_slots (service_id, slot_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;
