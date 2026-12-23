import math
from io import BytesIO

import mysql.connector
import qrcode
from flask import Blueprint, g, jsonify, make_response, request, current_app

from database import dict_cursor, transaction
from routes.common import (
    TOKEN_STATUSES,
    auth_required,
    fail,
    is_duplicate_key,
    pagination,
    parse_positive_int,
    read_json,
)
from services.waiting_time_service import WaitingTimeService
from services.notification_dispatcher import NotificationDispatcher
from services.queue_service import QueueService
from services.digital_pass_service import DigitalPassService

tokens_bp = Blueprint("tokens", __name__, url_prefix="/api")
TOKEN_COLUMNS = (
    "t.token_id, t.service_id, s.name AS service_name, t.token_date, "
    "t.token_number, t.user_id, t.counter_id, c.name AS counter_name, "
    "t.priority_type, t.status, "
    "t.created_at, t.updated_at, t.called_at, t.completed_at, t.appointment_id"
)


@tokens_bp.post("/tokens")
@auth_required()
def create_token():
    payload, error = read_json()
    if error:
        return error
    if set(payload) - {"service_id", "priority_type"}:
        return fail("Only service_id and priority_type are supported.")
    service_id, error = parse_positive_int(payload.get("service_id"), "service_id")
    if error:
        return fail(error)
    if payload.get("priority_type", "normal") != "normal":
        return fail("Priority tokens must be assigned by an administrator.", 403, "forbidden")

    user_id = g.current_user["user_id"]
    try:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT service_id FROM services "
                    "WHERE service_id = %s AND is_active = TRUE FOR UPDATE",
                    (service_id,),
                )
                if cursor.fetchone() is None:
                    return fail("Active service not found.", 404, "not_found")

                cursor.execute("SELECT CURDATE() AS token_date")
                token_date = cursor.fetchone()["token_date"]
                cursor.execute(
                    "SELECT token_id, counter_id FROM tokens "
                    "WHERE service_id = %s AND user_id = %s "
                    "AND token_date < %s AND status IN ('waiting', 'serving') "
                    "FOR UPDATE",
                    (service_id, user_id, token_date),
                )
                expired_tokens = cursor.fetchall()
                for expired_token in expired_tokens:
                    cursor.execute(
                        "UPDATE tokens SET status = 'cancelled' WHERE token_id = %s",
                        (expired_token["token_id"],),
                    )
                    cursor.execute(
                        "INSERT INTO queue_history "
                        "(token_id, event_type, status, counter_id, "
                        "changed_by_user_id, note) "
                        "VALUES (%s, 'cancelled', 'cancelled', %s, %s, %s)",
                        (
                            expired_token["token_id"],
                            expired_token["counter_id"],
                            user_id,
                            "Expired when a new service-day token was requested.",
                        ),
                    )
                cursor.execute(
                    "SELECT COALESCE(MAX(token_number), 0) + 1 AS next_number "
                    "FROM tokens WHERE service_id = %s AND token_date = %s",
                    (service_id, token_date),
                )
                token_number = cursor.fetchone()["next_number"]
                cursor.execute(
                    "INSERT INTO tokens "
                    "(service_id, token_date, token_number, user_id, priority_type) "
                    "VALUES (%s, %s, %s, %s, 'normal')",
                    (service_id, token_date, token_number, user_id),
                )
                token_id = cursor.lastrowid
                cursor.execute(
                    "INSERT INTO queue_history "
                    "(token_id, event_type, status, changed_by_user_id) "
                    "VALUES (%s, 'created', 'waiting', %s)",
                    (token_id, user_id),
                )
    except mysql.connector.IntegrityError as exception:
        if is_duplicate_key(exception):
            return fail(
                "An active token already exists for this user and service, or the number was claimed. "
                "Refresh and try again.",
                409,
                "conflict",
            )
        raise

    try:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT name FROM services WHERE service_id = %s",
                (service_id,),
            )
            service = cursor.fetchone()
        NotificationDispatcher().enqueue_token_event(
            user_id=user_id,
            token_id=token_id,
            token_number=token_number,
            service_name=service["name"] if service else "Queue service",
            status="waiting",
            event_name="generated",
        )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the token creation notification.")

    return jsonify(
        token={
            "token_id": token_id,
            "service_id": service_id,
            "token_date": token_date,
            "token_number": token_number,
            "priority_type": "normal",
            "status": "waiting",
        }
    ), 201


@tokens_bp.get("/tokens")
@auth_required()
def list_my_tokens():
    limit, offset, error = pagination()
    if error:
        return error
    with dict_cursor() as cursor:
        cursor.execute(
            f"SELECT {TOKEN_COLUMNS} FROM tokens AS t "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            "WHERE t.user_id = %s ORDER BY t.token_date DESC, t.token_number DESC "
            "LIMIT %s OFFSET %s",
            (g.current_user["user_id"], limit, offset),
        )
        tokens = cursor.fetchall()
    return jsonify(tokens=tokens, limit=limit, offset=offset)


@tokens_bp.get("/tokens/<int:token_id>/status")
@auth_required()
def token_live_status(token_id):
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT t.token_id, t.service_id, s.name AS service_name, "
            "t.token_date, t.token_number, t.counter_id, c.name AS counter_name, "
            "t.priority_type, t.status, t.created_at, t.called_at, t.completed_at, "
            "t.appointment_id "
            "FROM tokens AS t "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            "WHERE t.token_id = %s AND t.user_id = %s",
            (token_id, g.current_user["user_id"]),
        )
        token = cursor.fetchone()
        if token is None:
            return fail("Token not found.", 404, "not_found")

        cursor.execute(
            "SELECT t.token_number, t.counter_id, c.name AS counter_name, t.called_at "
            "FROM tokens AS t LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            "WHERE t.service_id = %s AND t.token_date = %s AND t.status = 'serving' "
            "ORDER BY t.counter_id, t.token_number",
            (token["service_id"], token["token_date"]),
        )
        serving = cursor.fetchall()

        cursor.execute(
            "SELECT COUNT(*) AS count FROM tokens "
            "WHERE service_id = %s AND token_date = %s AND status = 'waiting'",
            (token["service_id"], token["token_date"]),
        )
        waiting_total = cursor.fetchone()["count"]
        cursor.execute(
            "SELECT token_number, priority_type FROM tokens "
            "WHERE service_id = %s AND token_date = %s AND status = 'waiting' "
            "ORDER BY CASE priority_type "
            "WHEN 'emergency' THEN 0 WHEN 'senior' THEN 1 ELSE 2 END, "
            "created_at, token_number LIMIT 1",
            (token["service_id"], token["token_date"]),
        )
        next_waiting = cursor.fetchone()

        people_ahead = None
        average_service_seconds = None
        estimated_wait_minutes = None
        if token["status"] == "waiting":
            cursor.execute(
                "SELECT COUNT(*) AS count FROM tokens AS ahead "
                "WHERE ahead.service_id = %s AND ahead.token_date = %s "
                "AND ahead.status = 'waiting' AND ahead.token_id <> %s "
                "AND ("
                "FIELD(ahead.priority_type, 'emergency', 'senior', 'normal') "
                "< FIELD(%s, 'emergency', 'senior', 'normal') "
                "OR (ahead.priority_type = %s AND "
                "(ahead.created_at < %s OR "
                "(ahead.created_at = %s AND ahead.token_number < %s)))"
                ")",
                (
                    token["service_id"],
                    token["token_date"],
                    token_id,
                    token["priority_type"],
                    token["priority_type"],
                    token["created_at"],
                    token["created_at"],
                    token["token_number"],
                ),
            )
            people_ahead = cursor.fetchone()["count"]
            cursor.execute(
                "SELECT AVG(TIMESTAMPDIFF(SECOND, called_at, completed_at)) "
                "AS average_seconds FROM tokens "
                "WHERE service_id = %s AND status = 'completed' "
                "AND called_at IS NOT NULL AND completed_at IS NOT NULL "
                "AND completed_at > called_at "
                "AND completed_at >= CURRENT_TIMESTAMP - INTERVAL 30 DAY",
                (token["service_id"],),
            )
            average_service_seconds = cursor.fetchone()["average_seconds"]
            cursor.execute(
                "SELECT COUNT(*) AS count FROM counters "
                "WHERE service_id = %s AND is_active = TRUE",
                (token["service_id"],),
            )
            active_counters = cursor.fetchone()["count"]
            if average_service_seconds is not None and active_counters:
                work_ahead = people_ahead + len(serving)
                estimated_wait_minutes = math.ceil(
                    work_ahead * average_service_seconds / active_counters / 60
                )
        elif token["status"] == "serving":
            people_ahead = 0
            estimated_wait_minutes = 0

    try:
        prediction = WaitingTimeService().predict_for_token(
            token,
            people_ahead or 0,
            active_counters if token["status"] == "waiting" else 0,
            serving,
        )
    except mysql.connector.Error:
        current_app.logger.exception("Could not load token wait-time history; using the available estimate.")
        prediction = {
            "estimated_wait_minutes": estimated_wait_minutes,
            "estimated_call_time": None,
            "confidence_level": "unavailable",
            "customers_ahead": people_ahead or 0,
            "active_counters": 0,
            "prediction_method": "database_unavailable",
            "last_updated": None,
        }
    if token["status"] in {"completed", "cancelled"}:
        people_ahead = None if token["status"] == "completed" else 0
        estimated_wait_minutes = 0
    elif token["status"] == "serving":
        estimated_wait_minutes = 0

    live_tracking = QueueService().get_queue_status(token_id, g.current_user["user_id"])
    operation_state = current_app.extensions.setdefault(
        "queue_operation_state",
        {"status": "running"},
    )
    queue_state = operation_state["status"]
    return jsonify(
        token=token,
        current_serving=serving,
        next_waiting=next_waiting,
        waiting_total=waiting_total,
        people_ahead=people_ahead,
        estimated_wait_minutes=prediction["estimated_wait_minutes"]
        if prediction["estimated_wait_minutes"] is not None
        else estimated_wait_minutes,
        prediction=prediction,
        live_tracking=live_tracking,
        queue_status=queue_state,
    )


@tokens_bp.get("/tokens/<int:token_id>/qr")
@auth_required()
def token_qr_code(token_id):
    pass_data = DigitalPassService().get_owner_pass(
        token_id,
        g.current_user["user_id"],
    )
    if pass_data is None:
        return fail("Token not found.", 404, "not_found")
    reference = pass_data["reference"]
    image = qrcode.make(reference)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    response = make_response(buffer.getvalue())
    response.headers["Content-Type"] = "image/png"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@tokens_bp.get("/tokens/<int:token_id>/pass")
@auth_required()
def digital_queue_pass(token_id):
    pass_data = DigitalPassService().get_owner_pass(
        token_id,
        g.current_user["user_id"],
    )
    if pass_data is None:
        return fail("Token not found.", 404, "not_found")
    token = pass_data["token"]
    return jsonify(
        pass_id=f"QP-{token_id}",
        customer_name=pass_data["customer_name"],
        token_id=token["token_id"],
        token_number=token["token_number"],
        service_name=token["service_name"],
        booking_type=pass_data["booking_type"],
        appointment=pass_data["appointment"],
        token_created_at=token["created_at"],
        token_date=token["token_date"],
        status=token["status"],
        verification_reference=pass_data["reference"],
    )


@tokens_bp.get("/tokens/<int:token_id>/pass/pdf")
@auth_required()
def digital_queue_pass_pdf(token_id):
    pass_data = DigitalPassService().get_owner_pass(
        token_id,
        g.current_user["user_id"],
    )
    if pass_data is None:
        return fail("Token not found.", 404, "not_found")
    token = pass_data["token"]
    appointment = pass_data["appointment"]
    appointment_html = ""
    if appointment:
        appointment_html = (
            f"<p>Appointment: {appointment['appointment_date']} "
            f"{appointment['start_time']}</p>"
        )
    html = (
        "<!doctype html><html><head><meta charset='utf-8'><title>Digital Queue Pass</title>"
        "<style>body{font-family:Arial,sans-serif}.pass{max-width:520px;margin:40px auto;"
        "border:2px solid #173d70;border-radius:12px;padding:24px}"
        ".token{font-size:34px;font-weight:bold}</style></head><body>"
        "<article class='pass'>"
        "<h1>Queuewise Digital Queue Pass</h1>"
        f"<p>Customer: {pass_data['customer_name']}</p>"
        f"<p>Token ID: {token['token_id']}</p>"
        f"<p class='token'>Token #{token['token_number']}</p>"
        f"<p>Service: {token['service_name']}</p>"
        f"<p>Booking type: {pass_data['booking_type']}</p>"
        f"{appointment_html}"
        f"<p>Status: {token['status']}</p>"
        f"<p>Created: {token['created_at']}</p>"
        "<script>window.print()</script></article></body></html>"
    )
    response = make_response(html)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.headers["Content-Disposition"] = "inline"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@tokens_bp.get("/tokens/history")
@auth_required()
def my_token_history():
    limit, offset, error = pagination()
    if error:
        return error
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT h.queue_history_id, h.token_id, t.service_id, s.name AS service_name, "
            "t.token_date, t.token_number, h.event_type, h.status, h.counter_id, "
            "h.changed_by_user_id, h.note, h.changed_at "
            "FROM queue_history AS h "
            "JOIN tokens AS t ON t.token_id = h.token_id "
            "JOIN services AS s ON s.service_id = t.service_id "
            "WHERE t.user_id = %s ORDER BY h.changed_at DESC, h.queue_history_id DESC "
            "LIMIT %s OFFSET %s",
            (g.current_user["user_id"], limit, offset),
        )
        history = cursor.fetchall()
    return jsonify(history=history, limit=limit, offset=offset)


@tokens_bp.get("/admin/tokens/history")
@auth_required(admin=True)
def all_token_history():
    limit, offset, error = pagination()
    if error:
        return error
    where = []
    values = []
    status = request.args.get("status")
    if status:
        if status not in TOKEN_STATUSES:
            return fail("status is not supported.")
        where.append("h.status = %s")
        values.append(status)
    service_value = request.args.get("service_id")
    if service_value:
        service_id, error = parse_positive_int(service_value, "service_id")
        if error:
            return fail(error)
        where.append("t.service_id = %s")
        values.append(service_id)

    where_sql = f"WHERE {' AND '.join(where)} " if where else ""
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT h.queue_history_id, h.token_id, t.service_id, s.name AS service_name, "
            "t.token_date, t.token_number, h.event_type, h.status, h.counter_id, "
            "h.changed_by_user_id, h.note, h.changed_at "
            "FROM queue_history AS h "
            "JOIN tokens AS t ON t.token_id = h.token_id "
            "JOIN services AS s ON s.service_id = t.service_id "
            f"{where_sql}"
            "ORDER BY h.changed_at DESC, h.queue_history_id DESC LIMIT %s OFFSET %s",
            tuple(values) + (limit, offset),
        )
        history = cursor.fetchall()
    return jsonify(history=history, limit=limit, offset=offset)


@tokens_bp.patch("/tokens/<int:token_id>/cancel")
@auth_required()
def cancel_my_token(token_id):
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT status, counter_id FROM tokens "
                "WHERE token_id = %s AND user_id = %s FOR UPDATE",
                (token_id, g.current_user["user_id"]),
            )
            token = cursor.fetchone()
            if token is None:
                return fail("Token not found.", 404, "not_found")
            if token["status"] != "waiting":
                return fail("Only a waiting token can be cancelled by its owner.", 409, "conflict")
            cursor.execute(
                "UPDATE tokens SET status = 'cancelled' WHERE token_id = %s",
                (token_id,),
            )
            cursor.execute(
                "INSERT INTO queue_history "
                "(token_id, event_type, status, counter_id, changed_by_user_id) "
                "VALUES (%s, 'cancelled', 'cancelled', %s, %s)",
                (token_id, token["counter_id"], g.current_user["user_id"]),
            )
    try:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT t.token_number, s.name FROM tokens AS t "
                "JOIN services AS s ON s.service_id = t.service_id "
                "WHERE t.token_id = %s",
                (token_id,),
            )
            service = cursor.fetchone()
        NotificationDispatcher().enqueue_token_event(
            user_id=g.current_user["user_id"],
            token_id=token_id,
            token_number=service["token_number"] if service else token_id,
            service_name=service["name"] if service else "Queue service",
            status="cancelled",
            event_name="cancelled",
        )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the token cancellation notification.")
    return jsonify(message="Token cancelled.", token_id=token_id, status="cancelled")
