from datetime import date

from flask import Blueprint, jsonify, request, session
from flask_wtf.csrf import generate_csrf

from database import dict_cursor
from routes.auth import _login
from routes.common import TOKEN_STATUSES, auth_required, fail, pagination, parse_positive_int
from services.waiting_time_service import WaitingTimeService

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/qr")
@auth_required(admin=True)
def qr_management():
    limit, offset, error = pagination()
    if error:
        return error
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT "
            "COALESCE((SELECT COUNT(*) FROM qr_digital_passes), 0) AS passes, "
            "COALESCE((SELECT COUNT(*) FROM qr_verification_logs "
            "WHERE verification_result = 'valid'), 0) AS successful, "
            "COALESCE((SELECT COUNT(*) FROM qr_verification_logs "
            "WHERE verification_result <> 'valid'), 0) AS failed, "
            "COALESCE((SELECT COUNT(*) FROM qr_check_ins), 0) AS checked_in"
        )
        summary = cursor.fetchone()
        cursor.execute(
            "SELECT v.verification_id, v.token_id, v.verification_result, "
            "v.verified_at, t.token_number, s.name AS service_name "
            "FROM qr_verification_logs AS v "
            "LEFT JOIN tokens AS t ON t.token_id = v.token_id "
            "LEFT JOIN services AS s ON s.service_id = t.service_id "
            "ORDER BY v.verified_at DESC, v.verification_id DESC "
            "LIMIT %s OFFSET %s",
            (limit, offset),
        )
        recent = cursor.fetchall()
    return jsonify(summary=summary, recent=recent, limit=limit, offset=offset)


@admin_bp.post("/notifications/process")
@auth_required(admin=True)
def process_notification():
    from services.notification_worker import NotificationWorker

    result = NotificationWorker().process_next()
    status = 200 if result["status"] != "failed" else 502
    return jsonify(result=result), status


@admin_bp.get("/notifications")
@auth_required(admin=True)
def notification_management():
    limit, offset, error = pagination()
    if error:
        return error
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT "
            "COUNT(*) AS total, "
            "COALESCE(SUM(status = 'sent'), 0) AS sent, "
            "COALESCE(SUM(status = 'failed'), 0) AS failed, "
            "COALESCE(SUM(delivery_channel = 'email'), 0) AS email_count, "
            "COALESCE(SUM(delivery_channel = 'sms'), 0) AS sms_count "
            "FROM notification_outbox"
        )
        summary = cursor.fetchone()
        cursor.execute(
            "SELECT o.outbox_id, o.notification_type, o.delivery_channel, "
            "o.recipient, o.status, o.retry_count, o.provider_reference, "
            "o.error_details, o.created_at, o.sent_at "
            "FROM notification_outbox AS o "
            "ORDER BY o.created_at DESC LIMIT %s OFFSET %s",
            (limit, offset),
        )
        activity = cursor.fetchall()
    return jsonify(summary=summary, activity=activity, limit=limit, offset=offset)


@admin_bp.get("/predictions")
@auth_required(admin=True)
def prediction_overview():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT service_id, service_code, name FROM services "
            "WHERE is_active = TRUE ORDER BY name"
        )
        services = cursor.fetchall()

    predictions = [
        WaitingTimeService().predict_service_overview(service["service_id"])
        | {
            "service_code": service["service_code"],
            "service_name": service["name"],
        }
        for service in services
    ]
    return jsonify(predictions=predictions)


@admin_bp.post("/login")
def login():
    return _login(admin_only=True)


@admin_bp.post("/logout")
@auth_required(admin=True)
def logout():
    session.clear()
    return jsonify(message="Logged out.", csrf_token=generate_csrf())


@admin_bp.get("/summary")
@auth_required(admin=True)
def summary():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total_users FROM users AS u "
            "LEFT JOIN admins AS a ON a.user_id = u.user_id "
            "WHERE u.is_active = TRUE AND a.user_id IS NULL"
        )
        total_users = cursor.fetchone()["total_users"]
        cursor.execute(
            "SELECT COUNT(*) AS total_tokens_today, "
            "COALESCE(SUM(status = 'waiting'), 0) AS waiting_tokens, "
            "COALESCE(SUM(status = 'serving'), 0) AS serving_tokens, "
            "COALESCE(SUM(status = 'completed'), 0) AS completed_tokens, "
            "COALESCE(SUM(status = 'cancelled'), 0) AS cancelled_tokens, "
            "COALESCE(SUM(status = 'skipped'), 0) AS skipped_tokens "
            "FROM tokens WHERE token_date = CURDATE()"
        )
        token_counts = cursor.fetchone()
        cursor.execute(
            "SELECT s.service_id, s.service_code, s.name, "
            "COALESCE(SUM(t.status = 'waiting'), 0) AS waiting, "
            "COALESCE(SUM(t.status = 'serving'), 0) AS serving, "
            "COALESCE(SUM(t.status = 'completed'), 0) AS completed "
            "FROM services AS s "
            "LEFT JOIN tokens AS t ON t.service_id = s.service_id "
            "AND t.token_date = CURDATE() "
            "WHERE s.is_active = TRUE "
            "GROUP BY s.service_id, s.service_code, s.name "
            "ORDER BY s.name"
        )
        services = cursor.fetchall()
    return jsonify(total_users=total_users, services=services, **token_counts)


@admin_bp.get("/users")
@auth_required(admin=True)
def users():
    limit, offset, error = pagination()
    if error:
        return error

    filters = []
    values = []
    search = request.args.get("search", "").strip()
    if len(search) > 100:
        return fail("search must be at most 100 characters.")
    if search:
        filters.append(
            "LOCATE(%s, CONCAT_WS(' ', u.full_name, u.email, COALESCE(u.phone, ''))) > 0"
        )
        values.append(search)
    active = request.args.get("active")
    if active:
        if active not in {"true", "false"}:
            return fail("active must be true or false.")
        filters.append("u.is_active = %s")
        values.append(active == "true")
    where_sql = f"WHERE {' AND '.join(filters)} " if filters else ""

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM users AS u "
            "LEFT JOIN admins AS a ON a.user_id = u.user_id "
            f"{where_sql}",
            tuple(values),
        )
        total = cursor.fetchone()["total"]
        cursor.execute(
            "SELECT u.user_id, u.full_name, u.email, u.phone, u.is_active, "
            "u.created_at, u.last_login_at, a.role AS admin_role "
            "FROM users AS u LEFT JOIN admins AS a ON a.user_id = u.user_id "
            f"{where_sql}"
            "ORDER BY u.created_at DESC, u.user_id DESC LIMIT %s OFFSET %s",
            tuple(values) + (limit, offset),
        )
        rows = cursor.fetchall()
    return jsonify(users=rows, total=total, limit=limit, offset=offset)


@admin_bp.get("/tokens")
@auth_required(admin=True)
def tokens():
    limit, offset, error = pagination()
    if error:
        return error

    filters = []
    values = []
    status = request.args.get("status")
    if status:
        if status not in TOKEN_STATUSES:
            return fail("status is not supported.")
        filters.append("t.status = %s")
        values.append(status)
    service_value = request.args.get("service_id")
    if service_value:
        service_id, error = parse_positive_int(service_value, "service_id")
        if error:
            return fail(error)
        filters.append("t.service_id = %s")
        values.append(service_id)

    from_value = request.args.get("from_date")
    to_value = request.args.get("to_date")
    from_date, error = _parse_date(from_value, "from_date")
    if error:
        return fail(error)
    to_date, error = _parse_date(to_value, "to_date")
    if error:
        return fail(error)
    if from_date:
        filters.append("t.token_date >= %s")
        values.append(from_date)
    if to_date:
        filters.append("t.token_date <= %s")
        values.append(to_date)
    if from_date and to_date and from_date > to_date:
        return fail("from_date must be on or before to_date.")

    where_sql = f"WHERE {' AND '.join(filters)} " if filters else ""
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM tokens AS t "
            f"{where_sql}",
            tuple(values),
        )
        total = cursor.fetchone()["total"]
        cursor.execute(
            "SELECT t.token_id, t.service_id, s.service_code, s.name AS service_name, "
            "t.token_date, t.token_number, t.user_id, u.full_name AS user_name, "
            "u.email AS user_email, t.counter_id, c.name AS counter_name, "
            "t.priority_type, t.status, t.created_at, t.called_at, t.completed_at "
            "FROM tokens AS t "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN users AS u ON u.user_id = t.user_id "
            "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            f"{where_sql}"
            "ORDER BY t.token_date DESC, t.created_at DESC, t.token_id DESC "
            "LIMIT %s OFFSET %s",
            tuple(values) + (limit, offset),
        )
        rows = cursor.fetchall()
    return jsonify(tokens=rows, total=total, limit=limit, offset=offset)


def _parse_date(value, field_name):
    if value is None or value == "":
        return None, None
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be a date in YYYY-MM-DD format."
    if parsed.isoformat() != value:
        return None, f"{field_name} must be a date in YYYY-MM-DD format."
    return parsed, None
