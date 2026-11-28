from flask import Blueprint, g, jsonify, request

from database import dict_cursor, transaction
from routes.token_verification import resolve_token_verification_reference
from routes.common import (
    PRIORITY_TYPES,
    TOKEN_STATUSES,
    auth_required,
    fail,
    pagination,
    parse_positive_int,
    read_json,
)

queue_bp = Blueprint("queue", __name__, url_prefix="/api/queue")


@queue_bp.get("/display")
def public_queue_display():
    service_value = request.args.get("service_id")
    service_id = None
    if service_value:
        service_id, error = parse_positive_int(service_value, "service_id")
        if error:
            return fail(error)

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT service_id, service_code, name FROM services "
            "WHERE is_active = TRUE ORDER BY name"
        )
        services = cursor.fetchall()
        if service_id and not any(service["service_id"] == service_id for service in services):
            return fail("Active service not found.", 404, "not_found")

        filters = ["t.token_date = CURDATE()"]
        values = []
        if service_id:
            filters.append("t.service_id = %s")
            values.append(service_id)
        where_sql = " AND ".join(filters)
        cursor.execute(
            "SELECT t.token_number, t.service_id, s.name AS service_name, "
            "t.counter_id, c.name AS counter_name "
            "FROM tokens AS t JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            f"WHERE {where_sql} AND t.status = 'serving' "
            "ORDER BY t.service_id, t.counter_id, t.token_number",
            tuple(values),
        )
        currently_serving = cursor.fetchall()
        cursor.execute(
            "SELECT COUNT(*) AS waiting_total FROM tokens AS t "
            f"WHERE {where_sql} AND t.status = 'waiting'",
            tuple(values),
        )
        waiting_total = cursor.fetchone()["waiting_total"]
        cursor.execute(
            "SELECT t.token_number, t.service_id, s.name AS service_name, "
            "t.priority_type FROM tokens AS t "
            "JOIN services AS s ON s.service_id = t.service_id "
            f"WHERE {where_sql} AND t.status = 'waiting' "
            "ORDER BY CASE t.priority_type "
            "WHEN 'emergency' THEN 0 WHEN 'senior' THEN 1 ELSE 2 END, "
            "t.created_at, t.token_number LIMIT 12",
            tuple(values),
        )
        waiting_queue = cursor.fetchall()

    return jsonify(
        services=services,
        currently_serving=currently_serving,
        next_tokens=waiting_queue[:5],
        waiting_queue=waiting_queue,
        waiting_total=waiting_total,
        announcements=[
            "Keep your token visible and listen for your number to be called.",
            "Please proceed to the counter shown beside your token.",
        ],
    )


@queue_bp.get("")
@auth_required(admin=True)
def view_queue():
    limit, offset, error = pagination()
    if error:
        return error
    service_value = request.args.get("service_id")
    status = request.args.get("status", "waiting")
    if status not in TOKEN_STATUSES:
        return fail("status is not supported.")
    filters = ["t.token_date = CURDATE()", "t.status = %s"]
    values = [status]
    if service_value:
        service_id, error = parse_positive_int(service_value, "service_id")
        if error:
            return fail(error)
        filters.append("t.service_id = %s")
        values.append(service_id)

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT t.token_id, t.service_id, s.name AS service_name, "
            "t.token_date, t.token_number, t.user_id, u.full_name AS user_name, "
            "u.email AS user_email, "
            "t.counter_id, c.name AS counter_name, t.priority_type, t.status, t.created_at "
            "FROM tokens AS t "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN users AS u ON u.user_id = t.user_id "
            "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            f"WHERE {' AND '.join(filters)} "
            "ORDER BY CASE t.priority_type "
            "WHEN 'emergency' THEN 0 WHEN 'senior' THEN 1 ELSE 2 END, "
            "t.created_at, t.token_number LIMIT %s OFFSET %s",
            tuple(values) + (limit, offset),
        )
        tokens = cursor.fetchall()
    return jsonify(tokens=tokens, limit=limit, offset=offset)


@queue_bp.post("/verify")
@auth_required(admin=True)
def verify_token_qr():
    payload, error = read_json()
    if error:
        return error
    if set(payload) != {"verification_reference"}:
        return fail("Provide only verification_reference.")
    reference = payload["verification_reference"]
    if not isinstance(reference, str) or not reference or len(reference) > 512:
        return fail("A valid QR verification reference is required.")

    token_id = resolve_token_verification_reference(reference)
    if token_id is None:
        return fail("The QR code is invalid or has been altered.", 400, "invalid_qr")

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT t.token_number, t.token_date, t.status, t.priority_type, "
            "s.name AS service_name, c.name AS counter_name "
            "FROM tokens AS t "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
            "WHERE t.token_id = %s",
            (token_id,),
        )
        token = cursor.fetchone()
    if token is None:
        return fail("Token record not found.", 404, "not_found")
    return jsonify(valid=True, token=token)


@queue_bp.post("/next")
@auth_required(admin=True)
def call_next_token():
    payload, error = read_json()
    if error:
        return error
    service_id, error = parse_positive_int(payload.get("service_id"), "service_id")
    if error:
        return fail(error)
    counter_id, error = parse_positive_int(payload.get("counter_id"), "counter_id")
    if error:
        return fail(error)
    if set(payload) - {"service_id", "counter_id"}:
        return fail("Only service_id and counter_id are supported.")

    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT counter_id FROM counters "
                "WHERE counter_id = %s AND service_id = %s AND is_active = TRUE "
                "FOR UPDATE",
                (counter_id, service_id),
            )
            if cursor.fetchone() is None:
                return fail("Active counter not found for this service.", 404, "not_found")

            cursor.execute(
                "SELECT token_id FROM tokens "
                "WHERE counter_id = %s AND token_date = CURDATE() "
                "AND status = 'serving' FOR UPDATE",
                (counter_id,),
            )
            if cursor.fetchone() is not None:
                return fail("This counter already has a serving token.", 409, "conflict")

            cursor.execute(
                "SELECT token_id, token_number, priority_type, user_id "
                "FROM tokens WHERE service_id = %s AND token_date = CURDATE() "
                "AND status = 'waiting' "
                "ORDER BY CASE priority_type "
                "WHEN 'emergency' THEN 0 WHEN 'senior' THEN 1 ELSE 2 END, "
                "created_at, token_number LIMIT 1 FOR UPDATE",
                (service_id,),
            )
            token = cursor.fetchone()
            if token is None:
                return fail("There are no waiting tokens for this service today.", 404, "not_found")

            cursor.execute(
                "UPDATE tokens SET status = 'serving', counter_id = %s, "
                "called_at = CURRENT_TIMESTAMP WHERE token_id = %s",
                (counter_id, token["token_id"]),
            )
            cursor.execute(
                "INSERT INTO queue_history "
                "(token_id, event_type, status, counter_id, changed_by_user_id) "
                "VALUES (%s, 'called', 'serving', %s, %s)",
                (token["token_id"], counter_id, g.current_user["user_id"]),
            )
    return jsonify(
        token={
            "token_id": token["token_id"],
            "token_number": token["token_number"],
            "service_id": service_id,
            "counter_id": counter_id,
            "priority_type": token["priority_type"],
            "status": "serving",
        }
    )


@queue_bp.post("/tokens/<int:token_id>/recall")
@auth_required(admin=True)
def recall_token(token_id):
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT status, counter_id FROM tokens WHERE token_id = %s FOR UPDATE",
                (token_id,),
            )
            token = cursor.fetchone()
            if token is None:
                return fail("Token not found.", 404, "not_found")
            if token["status"] != "serving":
                return fail("Only a serving token can be recalled.", 409, "conflict")

            cursor.execute(
                "UPDATE tokens SET called_at = CURRENT_TIMESTAMP WHERE token_id = %s",
                (token_id,),
            )
            cursor.execute(
                "INSERT INTO queue_history "
                "(token_id, event_type, status, counter_id, changed_by_user_id, note) "
                "VALUES (%s, 'called', 'serving', %s, %s, 'Token recalled by counter operator.')",
                (token_id, token["counter_id"], g.current_user["user_id"]),
            )
    return jsonify(token_id=token_id, status="serving", recalled=True)


@queue_bp.patch("/tokens/<int:token_id>/status")
@auth_required(admin=True)
def update_token_status(token_id):
    payload, error = read_json()
    if error:
        return error
    if set(payload) != {"status"}:
        return fail("Provide only the new status.")
    new_status = payload["status"]
    if not isinstance(new_status, str) or new_status not in TOKEN_STATUSES:
        return fail("status is not supported.")

    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT status, counter_id FROM tokens WHERE token_id = %s FOR UPDATE",
                (token_id,),
            )
            token = cursor.fetchone()
            if token is None:
                return fail("Token not found.", 404, "not_found")

            transitions = {
                "waiting": {"cancelled", "skipped"},
                "serving": {"completed", "skipped", "cancelled"},
                "skipped": {"waiting"},
            }
            if new_status not in transitions.get(token["status"], set()):
                return fail(
                    f"Token cannot transition from {token['status']} to {new_status}.",
                    409,
                    "conflict",
                )

            event_type = "requeued" if new_status == "waiting" else new_status
            counter_id = token["counter_id"]
            cursor.execute(
                "UPDATE tokens SET status = %s, "
                "counter_id = CASE WHEN %s = 'waiting' THEN NULL ELSE counter_id END, "
                "called_at = CASE WHEN %s = 'waiting' THEN NULL ELSE called_at END, "
                "completed_at = CASE WHEN %s = 'completed' "
                "THEN CURRENT_TIMESTAMP ELSE NULL END "
                "WHERE token_id = %s",
                (new_status, new_status, new_status, new_status, token_id),
            )
            cursor.execute(
                "INSERT INTO queue_history "
                "(token_id, event_type, status, counter_id, changed_by_user_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (token_id, event_type, new_status, counter_id, g.current_user["user_id"]),
            )
    return jsonify(token_id=token_id, status=new_status)


@queue_bp.patch("/tokens/<int:token_id>/priority")
@auth_required(admin=True)
def update_token_priority(token_id):
    payload, error = read_json()
    if error:
        return error
    if set(payload) != {"priority_type"}:
        return fail("Provide only priority_type.")
    priority_type = payload["priority_type"]
    if not isinstance(priority_type, str) or priority_type not in PRIORITY_TYPES:
        return fail("priority_type must be normal, senior, or emergency.")

    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT status FROM tokens WHERE token_id = %s FOR UPDATE",
                (token_id,),
            )
            token = cursor.fetchone()
            if token is None:
                return fail("Token not found.", 404, "not_found")
            if token["status"] != "waiting":
                return fail("Priority can only be changed for a waiting token.", 409, "conflict")

            cursor.execute(
                "UPDATE tokens SET priority_type = %s WHERE token_id = %s",
                (priority_type, token_id),
            )
            cursor.execute(
                "INSERT INTO queue_history "
                "(token_id, event_type, status, changed_by_user_id) "
                "VALUES (%s, 'priority_changed', 'waiting', %s)",
                (token_id, g.current_user["user_id"]),
            )
    return jsonify(token_id=token_id, priority_type=priority_type)
