-- Version: 001
-- Purpose: Add appointment slots and bookings without changing existing tables.
-- Safe rerun: CREATE TABLE IF NOT EXISTS.
-- Rollback: Drop appointments before appointment_time_slots.

CREATE TABLE IF NOT EXISTS appointment_time_slots (
    slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_id INTEGER NOT NULL REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    appointment_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 1 CHECK (capacity >= 1),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (service_id, slot_id),
    CHECK (end_time > start_time)
);
CREATE INDEX IF NOT EXISTS idx_appointment_slots_service_date
    ON appointment_time_slots (service_id, appointment_date, is_active);
CREATE INDEX IF NOT EXISTS idx_appointment_slots_time_range
    ON appointment_time_slots (appointment_date, start_time, end_time);

CREATE TABLE IF NOT EXISTS appointments (
    appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    service_id INTEGER NOT NULL REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    slot_id INTEGER NOT NULL,
    booking_reference TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'booked'
        CHECK (status IN ('booked', 'confirmed', 'checked_in', 'completed', 'cancelled', 'no_show')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    active_booking_key TEXT GENERATED ALWAYS AS (
        CASE WHEN status IN ('booked', 'confirmed', 'checked_in')
        THEN CAST(user_id AS TEXT) || ':' || CAST(slot_id AS TEXT)
        ELSE NULL END
    ) STORED,
    UNIQUE (active_booking_key),
    FOREIGN KEY (service_id, slot_id)
        REFERENCES appointment_time_slots (service_id, slot_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_appointments_user_status ON appointments (user_id, status);
CREATE INDEX IF NOT EXISTS idx_appointments_service_status ON appointments (service_id, status);
CREATE INDEX IF NOT EXISTS idx_appointments_slot_status ON appointments (slot_id, status);
