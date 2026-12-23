import mysql.connector
from flask import Blueprint, g, jsonify, request, current_app

from database import dict_cursor, transaction
from routes.token_verification import (
    resolve_token_verification_payload,
)
from routes.common import (
    PRIORITY_TYPES,
    TOKEN_STATUSES,
    auth_required,
    fail,
    pagination,
    parse_positive_int,
    read_json,
)
from services.waiting_time_service import WaitingTimeService
from services.notification_dispatcher import NotificationDispatcher
from services.queue_service import QueueService

queue_bp = Blueprint("queue", __name__, url_prefix="/api/queue")


@queue_bp.get("/tracking/<int:token_id>")
@auth_required()
def queue_tracking(token_id):
    status = QueueService().get_queue_status(token_id, g.current_user["user_id"])
    if status is None:
        return fail("Token not found.", 404, "not_found")
    return jsonify(status)


@queue_bp.post("/operations/<string:action>")
@auth_required(admin=True)
def queue_operation(action):
    if action not in {"start", "pause", "resume", "stop"}:
        return fail("Unsupported queue operation.")
    state = current_app.extensions.setdefault(
        "queue_operation_state",
        {"status": "running", "service_status": {}},
    )
    if action == "start":
        state["status"] = "running"
    elif action == "stop":
        state["status"] = "stopped"
    elif action == "pause":
        state["status"] = "paused"
    elif action == "resume":
        state["status"] = "running"
    current_app.extensions["queue_operation_state"] = state
    if action in {"pause", "resume"}:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT u.user_id FROM users AS u "
                "JOIN admins AS a ON a.user_id = u.user_id "
                "WHERE u.is_active = TRUE",
                (),
            )
            cursor.fetchall()
    return jsonify(queue_status=state["status"])


@queue_bp.get("/operations/status")
@auth_required(admin=True)
def queue_operation_status():
    state = current_app.extensions.setdefault(
        "queue_operation_state",
        {"status": "running", "service_status": {}},
    )
    return jsonify(queue_status=state["status"])


@queue_bp.get("/stats")
@auth_required(admin=True)
def queue_stats():
    service_id = None
    if request.args.get("service_id"):
        service_id, error = parse_positive_int(
            request.args.get("service_id"),
            "service_id",
        )
        if error:
            return fail(error)

    filters = ["t.token_date = CURDATE()"]
    values = []
    if service_id:
        filters.append("t.service_id = %s")
        values.append(service_id)
    where_sql = " AND ".join(filters)
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT "
            "COALESCE(SUM(t.status = 'waiting'), 0) AS waiting, "
            "COALESCE(SUM(t.status = 'serving'), 0) AS serving, "
            "COALESCE(SUM(t.status = 'completed'), 0) AS completed, "
            "COALESCE(SUM(t.status = 'cancelled'), 0) AS cancelled, "
            "COALESCE(SUM(t.status = 'skipped'), 0) AS skipped "
            "FROM tokens AS t "
            f"WHERE {where_sql}",
            tuple(values),
        )
        totals = cursor.fetchone()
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
    operation_state = current_app.extensions.setdefault(
        "queue_operation_state",
        {"status": "running"},
    )
    return jsonify(
        queue_status=operation_state["status"],
        totals=totals,
        services=services,
    )


@queue_bp.get("/recent-calls")
@auth_required(admin=True)
def recent_calls():
    limit, offset, error = pagination(default_limit=20, max_limit=100)
    if error:
        return error
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT h.queue_history_id, h.token_id, h.changed_at, h.status, "
            "h.counter_id, t.token_number, t.priority_type, t.appointment_id, "
            "s.name AS service_name, c.name AS counter_name "
            "FROM queue_history AS h "
            "JOIN tokens AS t ON t.token_id = h.token_id "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN counters AS c ON c.counter_id = h.counter_id "
            "WHERE h.event_type = 'called' "
            "ORDER BY h.changed_at DESC, h.queue_history_id DESC "
            "LIMIT %s OFFSET %s",
            (limit, offset),
        )
        calls = cursor.fetchall()
    return jsonify(calls=calls, limit=limit, offset=offset)


@queue_bp.get("/voice/settings")
@auth_required(admin=True)
def get_voice_settings():
    settings = dict(current_app.extensions.get("voice_settings", {}))
    return jsonify(settings=settings)


@queue_bp.patch("/voice/settings")
@auth_required(admin=True)
def update_voice_settings():
    payload, error = read_json()
    if error:
        return error
    allowed = {"enabled", "language", "rate", "volume", "include_customer_name"}
    if not payload or set(payload) - allowed:
        return fail("Unsupported voice setting.")

    settings = dict(current_app.extensions.get("voice_settings", {}))
    if "enabled" in payload:
        if not isinstance(payload["enabled"], bool):
            return fail("enabled must be a boolean.")
        settings["enabled"] = payload["enabled"]
    if "include_customer_name" in payload:
        if not isinstance(payload["include_customer_name"], bool):
            return fail("include_customer_name must be a boolean.")
        settings["include_customer_name"] = payload["include_customer_name"]
    if "language" in payload:
        if payload["language"] not in {"en-IN", "hi-IN"}:
            return fail("language must be en-IN or hi-IN.")
        settings["language"] = payload["language"]
    if "rate" in payload:
        if not isinstance(payload["rate"], (int, float)) or not 0.5 <= payload["rate"] <= 2.0:
            return fail("rate must be between 0.5 and 2.0.")
        settings["rate"] = float(payload["rate"])
    if "volume" in payload:
        if not isinstance(payload["volume"], (int, float)) or not 0 <= payload["volume"] <= 1:
            return fail("volume must be between 0 and 1.")
        settings["volume"] = float(payload["volume"])
    current_app.extensions["voice_settings"] = settings
    return jsonify(settings=settings)


@queue_bp.get("/voice/events")
def voice_events():
    limit = request.args.get("limit", "10")
    try:
        limit = min(max(int(limit), 1), 50)
    except (TypeError, ValueError):
        return fail("limit must be an integer.")

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT h.queue_history_id AS event_id, h.token_id, h.status, "
            "h.counter_id, c.counter_code, c.name AS counter_name, "
            "h.changed_at, t.token_number, s.name AS service_name "
            "FROM queue_history AS h "
            "JOIN tokens AS t ON t.token_id = h.token_id "
            "JOIN services AS s ON s.service_id = t.service_id "
            "LEFT JOIN counters AS c ON c.counter_id = h.counter_id "
            "WHERE h.event_type = 'called' AND h.status = 'serving' "
            "AND h.changed_at >= CURRENT_TIMESTAMP - INTERVAL 24 HOUR "
            "ORDER BY h.changed_at DESC, h.queue_history_id DESC LIMIT %s",
            (limit,),
        )
        events = cursor.fetchall()

    settings = dict(current_app.extensions.get("voice_settings", {}))
    return jsonify(
        enabled=bool(settings.get("enabled", True)),
        language=settings.get("language", "en-IN"),
        rate=settings.get("rate", 1.0),
        volume=settings.get("volume", 1.0),
        include_customer_name=bool(settings.get("include_customer_name", False)),
        events=[
            {
                "event_id": event["event_id"],
                "token_id": event["token_id"],
                "token_number": event["token_number"],
                "counter_id": event["counter_id"],
                "counter_name": event["counter_name"],
                "counter_code": event["counter_code"],
                "service_name": event["service_name"],
                "changed_at": event["changed_at"],
                "status": "announced",
            }
            for event in events
        ],
    )


@queue_bp.get("/prediction/<int:token_id>")
@auth_required()
def token_waiting_prediction(token_id):
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT t.token_id, t.service_id, t.token_date, t.token_number, "
            "t.priority_type, t.status, t.created_at "
            "FROM tokens AS t "
            "WHERE t.token_id = %s AND t.user_id = %s",
            (token_id, g.current_user["user_id"]),
        )
        token = cursor.fetchone()
        if token is None:
            return fail("Token not found.", 404, "not_found")

        cursor.execute(
            "SELECT token_id, counter_id, called_at FROM tokens "
            "WHERE service_id = %s AND token_date = CURDATE() AND status = 'serving'",
            (token["service_id"],),
        )
        serving_tokens = cursor.fetchall()

        cursor.execute(
            "SELECT COUNT(*) AS count FROM counters "
            "WHERE service_id = %s AND is_active = TRUE",
            (token["service_id"],),
        )
        active_counters = cursor.fetchone()["count"]

        customers_ahead = 0
        if token["status"] in {"waiting", "skipped"}:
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
            customers_ahead = cursor.fetchone()["count"]

    prediction = WaitingTimeService().predict_for_token(
        token,
        customers_ahead,
        active_counters,
        serving_tokens,
    )
    return jsonify(
        token_id=token_id,
        service_id=token["service_id"],
        **prediction,
    )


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

    operation_state = current_app.extensions.setdefault(
        "queue_operation_state",
        {"status": "running"},
    )
    return jsonify(
        services=services,
        currently_serving=currently_serving,
        next_tokens=waiting_queue[:5],
        waiting_queue=waiting_queue,
        waiting_total=waiting_total,
        queue_status=operation_state["status"],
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

    import hashlib

    signed = resolve_token_verification_payload(reference)
    if signed is None:
        return fail("The QR code is invalid or has been altered.", 400, "invalid_qr")
    token_id = signed["token_id"]
    nonce = signed["nonce"]
    reference_hash = hashlib.sha256(reference.encode("utf-8")).hexdigest()

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT pass_id, nonce FROM qr_digital_passes "
            "WHERE token_id = %s FOR UPDATE",
            (token_id,),
        )
        pass_row = cursor.fetchone()
        if pass_row is None or pass_row["nonce"] != nonce:
            result = "invalid"
        else:
            cursor.execute(
                "SELECT t.token_id, t.token_number, t.token_date, "
                "(t.token_date < CURDATE()) AS is_expired, t.created_at, "
                "t.status, t.priority_type, t.appointment_id, "
                "u.full_name AS customer_name, s.name AS service_name, "
                "c.name AS counter_name "
                "FROM tokens AS t "
                "JOIN users AS u ON u.user_id = t.user_id "
                "JOIN services AS s ON s.service_id = t.service_id "
                "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
                "WHERE t.token_id = %s",
                (token_id,),
            )
            token = cursor.fetchone()
            if token is None:
                result = "not_found"
            elif token["status"] == "cancelled":
                result = "cancelled"
            elif token["status"] == "completed":
                result = "completed"
            else:
                cursor.execute(
                    "SELECT check_in_id FROM qr_check_ins "
                    "WHERE token_id = %s",
                    (token_id,),
                )
                if cursor.fetchone() is not None:
                    result = "checked_in"
                elif token["is_expired"]:
                    result = "expired"
                else:
                    result = "valid"

        cursor.execute(
            "INSERT INTO qr_verification_logs "
            "(token_id, reference_hash, verification_result, admin_user_id) "
            "VALUES (%s, %s, %s, %s)",
            (
                token_id if pass_row is not None else None,
                reference_hash,
                result,
                g.current_user["user_id"],
            ),
        )
    valid = result == "valid"
    return jsonify(
        valid=valid,
        result=result,
        token=token if "token" in locals() and token is not None else None,
    ), 200


@queue_bp.post("/tokens/<int:token_id>/check-in")
@auth_required(admin=True)
def check_in_token(token_id):
    import hashlib

    payload, error = read_json()
    if error:
        return error
    if set(payload) != {"verification_reference"}:
        return fail("Provide only verification_reference.")
    signed = resolve_token_verification_payload(payload["verification_reference"])
    if signed is None or signed["token_id"] != token_id:
        return fail("The QR code is invalid or has been altered.", 400, "invalid_qr")

    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT pass_id, nonce FROM qr_digital_passes "
                "WHERE token_id = %s FOR UPDATE",
                (token_id,),
            )
            pass_row = cursor.fetchone()
            if pass_row is None or pass_row["nonce"] != signed["nonce"]:
                return fail("The QR pass is invalid.", 400, "invalid_qr")

            cursor.execute(
                "SELECT t.token_id, t.token_number, t.token_date, t.status, "
                "t.appointment_id, s.appointment_date, s.start_time "
                "FROM tokens AS t "
                "LEFT JOIN appointments AS a ON a.appointment_id = t.appointment_id "
                "LEFT JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                "WHERE t.token_id = %s FOR UPDATE",
                (token_id,),
            )
            token = cursor.fetchone()
            if token is None:
                return fail("Token not found.", 404, "not_found")
            if token["status"] in {"cancelled", "completed"}:
                return fail(
                    f"Token is already {token['status']}.",
                    409,
                    "conflict",
                )
            cursor.execute(
                "SELECT check_in_id FROM qr_check_ins "
                "WHERE token_id = %s FOR UPDATE",
                (token_id,),
            )
            if cursor.fetchone() is not None:
                return fail("Token is already checked in.", 409, "conflict")

            cursor.execute(
                "INSERT INTO qr_check_ins (token_id, admin_user_id) "
                "VALUES (%s, %s)",
                (token_id, g.current_user["user_id"]),
            )
            cursor.execute(
                "INSERT INTO qr_verification_logs "
                "(token_id, reference_hash, verification_result, admin_user_id) "
                "VALUES (%s, %s, 'checked_in', %s)",
                (
                    token_id,
                    hashlib.sha256(
                        payload["verification_reference"].encode("utf-8")
                    ).hexdigest(),
                    g.current_user["user_id"],
                ),
            )

    late = False
    if token["appointment_date"] is not None and token["start_time"] is not None:
        late = False
    return jsonify(
        checked_in=True,
        token_id=token_id,
        token_number=token["token_number"],
        status="checked_in",
        late=late,
    ), 200


@queue_bp.post("/next")
@auth_required(admin=True)
def call_next_token():
    payload, error = read_json()
    if error:
        return error
    operation_state = current_app.extensions.setdefault(
        "queue_operation_state",
        {"status": "running"},
    )
    if operation_state["status"] in {"paused", "stopped"}:
        return fail(
            f"Queue operations are {operation_state['status']}.",
            409,
            "conflict",
        )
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
    try:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT t.token_number, t.user_id, s.name "
                "FROM tokens AS t JOIN services AS s ON s.service_id = t.service_id "
                "WHERE t.token_id = %s",
                (token["token_id"],),
            )
            called = cursor.fetchone()
        if called:
            NotificationDispatcher().enqueue_token_event(
                user_id=called["user_id"],
                token_id=token["token_id"],
                token_number=called["token_number"],
                service_name=called["name"],
                status="called",
                event_name="called",
            )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the token call notification.")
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
    try:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT t.token_number, t.user_id, s.name "
                "FROM tokens AS t JOIN services AS s ON s.service_id = t.service_id "
                "WHERE t.token_id = %s",
                (token_id,),
            )
            changed = cursor.fetchone()
        if changed:
            NotificationDispatcher().enqueue_token_event(
                user_id=changed["user_id"],
                token_id=token_id,
                token_number=changed["token_number"],
                service_name=changed["name"],
                status=new_status,
                event_name=new_status,
            )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the token status notification.")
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
