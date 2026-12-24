-- Version: 008
-- Purpose: Preserve automatic updated_at values after moving to SQLite.
-- Safe rerun: CREATE TRIGGER IF NOT EXISTS.
-- Rollback: Drop all seven updated_at triggers.

CREATE TRIGGER IF NOT EXISTS trg_users_updated_at
AFTER UPDATE ON users
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE users SET updated_at = CURRENT_TIMESTAMP WHERE user_id = NEW.user_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_services_updated_at
AFTER UPDATE ON services
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE services SET updated_at = CURRENT_TIMESTAMP WHERE service_id = NEW.service_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_counters_updated_at
AFTER UPDATE ON counters
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE counters SET updated_at = CURRENT_TIMESTAMP WHERE counter_id = NEW.counter_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_tokens_updated_at
AFTER UPDATE ON tokens
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE tokens SET updated_at = CURRENT_TIMESTAMP WHERE token_id = NEW.token_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_appointments_updated_at
AFTER UPDATE ON appointments
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE appointments
    SET updated_at = CURRENT_TIMESTAMP
    WHERE appointment_id = NEW.appointment_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_feedback_updated_at
AFTER UPDATE ON feedback
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE feedback SET updated_at = CURRENT_TIMESTAMP
    WHERE feedback_id = NEW.feedback_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_notification_preferences_updated_at
AFTER UPDATE ON notification_preferences
FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE notification_preferences
    SET updated_at = CURRENT_TIMESTAMP
    WHERE preference_id = NEW.preference_id;
END;
