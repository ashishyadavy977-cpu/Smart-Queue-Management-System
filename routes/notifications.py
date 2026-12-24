from flask import Blueprint, g, jsonify

from database import dict_cursor, transaction
from routes.common import auth_required, fail, read_json

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.get("/preferences")
@auth_required()
def get_preferences():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT email_enabled, sms_enabled, "
            "COALESCE(token_status_enabled, TRUE) AS token_status_enabled, "
            "COALESCE(appointment_reminder_enabled, TRUE) AS appointment_reminder_enabled, "
            "COALESCE(queue_updates_enabled, TRUE) AS queue_updates_enabled "
            "FROM notification_preferences WHERE user_id = %s",
            (g.current_user["user_id"],),
        )
        preferences = cursor.fetchone()
    if preferences is None:
        preferences = {
            "email_enabled": True,
            "sms_enabled": False,
            "token_status_enabled": True,
            "appointment_reminder_enabled": True,
            "queue_updates_enabled": True,
        }
    return jsonify(preferences=preferences)


@notifications_bp.patch("/preferences")
@auth_required()
def update_preferences():
    payload, error = read_json()
    if error:
        return error
    allowed = {
        "email_enabled",
        "sms_enabled",
        "token_status_enabled",
        "appointment_reminder_enabled",
        "queue_updates_enabled",
    }
    if not payload or set(payload) - allowed:
        return fail("Provide supported notification preference fields.")

    fields = {}
    for field in allowed:
        if field in payload:
            if not isinstance(payload[field], bool):
                return fail(f"{field} must be a boolean.")
            fields[field] = payload[field]

    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT email_enabled, sms_enabled, token_status_enabled, "
                "appointment_reminder_enabled, queue_updates_enabled "
                "FROM notification_preferences WHERE user_id = %s FOR UPDATE",
                (g.current_user["user_id"],),
            )
            existing = cursor.fetchone() or {
                "email_enabled": True,
                "sms_enabled": False,
                "token_status_enabled": True,
                "appointment_reminder_enabled": True,
                "queue_updates_enabled": True,
            }
            merged = {
                field: payload[field] if field in payload else existing[field]
                for field in allowed
            }
            cursor.execute(
                "INSERT INTO notification_preferences "
                "(user_id, email_enabled, sms_enabled, token_status_enabled, "
                "appointment_reminder_enabled, queue_updates_enabled) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT(user_id) DO UPDATE SET "
                "email_enabled = excluded.email_enabled, "
                "sms_enabled = excluded.sms_enabled, "
                "token_status_enabled = excluded.token_status_enabled, "
                "appointment_reminder_enabled = excluded.appointment_reminder_enabled, "
                "queue_updates_enabled = excluded.queue_updates_enabled",
                (
                    g.current_user["user_id"],
                    merged["email_enabled"],
                    merged["sms_enabled"],
                    merged["token_status_enabled"],
                    merged["appointment_reminder_enabled"],
                    merged["queue_updates_enabled"],
                ),
            )
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT email_enabled, sms_enabled, "
            "COALESCE(token_status_enabled, TRUE) AS token_status_enabled, "
            "COALESCE(appointment_reminder_enabled, TRUE) AS appointment_reminder_enabled, "
            "COALESCE(queue_updates_enabled, TRUE) AS queue_updates_enabled "
            "FROM notification_preferences WHERE user_id = %s",
            (g.current_user["user_id"],),
        )
        preferences = cursor.fetchone()
    return jsonify(preferences=preferences)
