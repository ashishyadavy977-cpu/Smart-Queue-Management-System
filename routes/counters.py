import mysql.connector
from flask import Blueprint, jsonify

from database import dict_cursor, transaction
from routes.common import CODE_PATTERN, auth_required, fail, is_duplicate_key, parse_positive_int, read_json

counters_bp = Blueprint("counters", __name__, url_prefix="/api/counters")
NAME_LIMIT = 100


@counters_bp.get("")
def list_counters():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT c.counter_id, c.counter_code, c.name, c.service_id, s.name AS service_name "
            "FROM counters AS c JOIN services AS s ON s.service_id = c.service_id "
            "WHERE c.is_active = TRUE AND s.is_active = TRUE "
            "ORDER BY s.name, c.name"
        )
        counters = cursor.fetchall()
    return jsonify(counters=counters)


@counters_bp.get("/admin")
@auth_required(admin=True)
def list_all_counters():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT c.counter_id, c.counter_code, c.name, c.service_id, "
            "s.name AS service_name, c.is_active, c.created_at, c.updated_at "
            "FROM counters AS c JOIN services AS s ON s.service_id = c.service_id "
            "ORDER BY s.name, c.name"
        )
        counters = cursor.fetchall()
    return jsonify(counters=counters)


@counters_bp.post("")
@auth_required(admin=True)
def create_counter():
    payload, error = read_json()
    if error:
        return error
    fields, error = _validate_fields(payload, create=True)
    if error:
        return error

    try:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT service_id FROM services "
                    "WHERE service_id = %s AND is_active = TRUE FOR UPDATE",
                    (fields["service_id"],),
                )
                if cursor.fetchone() is None:
                    return fail("Active service not found.", 404, "not_found")
                cursor.execute(
                    "INSERT INTO counters (service_id, counter_code, name) "
                    "VALUES (%s, %s, %s)",
                    (fields["service_id"], fields["counter_code"], fields["name"]),
                )
                counter_id = cursor.lastrowid
    except mysql.connector.IntegrityError as exception:
        if is_duplicate_key(exception):
            return fail("A counter with that code or name already exists for the service.", 409, "conflict")
        raise
    return jsonify(counter_id=counter_id, **fields), 201


@counters_bp.patch("/<int:counter_id>")
@auth_required(admin=True)
def update_counter(counter_id):
    payload, error = read_json()
    if error:
        return error
    if not payload or set(payload) - {"counter_code", "name", "is_active"}:
        return fail("Provide one or more supported counter fields.")
    fields, error = _validate_fields(payload, create=False)
    if error:
        return error

    updates = list(fields.items())
    assignments = ", ".join(f"{key} = %s" for key, _ in updates)
    try:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    f"UPDATE counters SET {assignments} WHERE counter_id = %s",
                    tuple(value for _, value in updates) + (counter_id,),
                )
                if cursor.rowcount == 0:
                    cursor.execute(
                        "SELECT counter_id FROM counters WHERE counter_id = %s",
                        (counter_id,),
                    )
                    if cursor.fetchone() is None:
                        return fail("Counter not found.", 404, "not_found")
    except mysql.connector.IntegrityError as exception:
        if is_duplicate_key(exception):
            return fail("A counter with that code or name already exists for the service.", 409, "conflict")
        raise
    return jsonify(message="Counter updated.")


@counters_bp.delete("/<int:counter_id>")
@auth_required(admin=True)
def archive_counter(counter_id):
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "UPDATE counters SET is_active = FALSE WHERE counter_id = %s",
                (counter_id,),
            )
            if cursor.rowcount == 0:
                cursor.execute(
                    "SELECT counter_id FROM counters WHERE counter_id = %s",
                    (counter_id,),
                )
                if cursor.fetchone() is None:
                    return fail("Counter not found.", 404, "not_found")
    return jsonify(message="Counter archived.", counter_id=counter_id)


def _validate_fields(payload, create):
    allowed = {"counter_code", "name"}
    if create:
        allowed.add("service_id")
    else:
        allowed.add("is_active")
    if set(payload) - allowed:
        return None, fail("Unsupported counter field.")
    if create and not {"service_id", "counter_code", "name"}.issubset(payload):
        return None, fail("service_id, counter_code, and name are required.")

    fields = {}
    if "service_id" in payload:
        service_id, error = parse_positive_int(payload["service_id"], "service_id")
        if error:
            return None, fail(error)
        fields["service_id"] = service_id
    if "counter_code" in payload:
        code = payload["counter_code"]
        if not isinstance(code, str) or not CODE_PATTERN.fullmatch(code.upper()):
            return None, fail("counter_code must be 2 to 20 letters, digits, underscores, or hyphens.")
        fields["counter_code"] = code.upper()
    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > NAME_LIMIT:
            return None, fail(f"name must contain 1 to {NAME_LIMIT} characters.")
        fields["name"] = name.strip()
    if "is_active" in payload:
        if not isinstance(payload["is_active"], bool):
            return None, fail("is_active must be a boolean.")
        fields["is_active"] = payload["is_active"]
    return fields, None
