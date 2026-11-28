import mysql.connector
from flask import Blueprint, jsonify

from database import dict_cursor, transaction
from routes.common import (
    CODE_PATTERN,
    auth_required,
    fail,
    is_duplicate_key,
    read_json,
)

services_bp = Blueprint("services", __name__, url_prefix="/api/services")
DESCRIPTION_LIMIT = 255
NAME_LIMIT = 100


@services_bp.get("")
def list_services():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT service_id, service_code, name, description "
            "FROM services WHERE is_active = TRUE ORDER BY name"
        )
        services = cursor.fetchall()
    return jsonify(services=services)


@services_bp.get("/<int:service_id>")
def get_service(service_id):
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT service_id, service_code, name, description "
            "FROM services WHERE service_id = %s AND is_active = TRUE",
            (service_id,),
        )
        service = cursor.fetchone()
    if service is None:
        return fail("Service not found.", 404, "not_found")
    return jsonify(service=service)


@services_bp.post("")
@auth_required(admin=True)
def create_service():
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
                    "INSERT INTO services (service_code, name, description) "
                    "VALUES (%s, %s, %s)",
                    (fields["service_code"], fields["name"], fields["description"]),
                )
                service_id = cursor.lastrowid
    except mysql.connector.IntegrityError as exception:
        if is_duplicate_key(exception):
            return fail("A service with that code or name already exists.", 409, "conflict")
        raise
    return jsonify(service_id=service_id, **fields), 201


@services_bp.patch("/<int:service_id>")
@auth_required(admin=True)
def update_service(service_id):
    payload, error = read_json()
    if error:
        return error
    if not payload or set(payload) - {"service_code", "name", "description", "is_active"}:
        return fail("Provide one or more supported service fields.")

    fields, error = _validate_fields(payload, create=False)
    if error:
        return error
    updates = [(key, value) for key, value in fields.items()]
    assignments = ", ".join(f"{key} = %s" for key, _ in updates)
    try:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    f"UPDATE services SET {assignments} WHERE service_id = %s",
                    tuple(value for _, value in updates) + (service_id,),
                )
                if cursor.rowcount == 0:
                    cursor.execute(
                        "SELECT service_id FROM services WHERE service_id = %s",
                        (service_id,),
                    )
                    if cursor.fetchone() is None:
                        return fail("Service not found.", 404, "not_found")
    except mysql.connector.IntegrityError as exception:
        if is_duplicate_key(exception):
            return fail("A service with that code or name already exists.", 409, "conflict")
        raise
    return jsonify(message="Service updated.")


@services_bp.delete("/<int:service_id>")
@auth_required(admin=True)
def archive_service(service_id):
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT service_id FROM services WHERE service_id = %s FOR UPDATE",
                (service_id,),
            )
            if cursor.fetchone() is None:
                return fail("Service not found.", 404, "not_found")
            cursor.execute(
                "UPDATE services SET is_active = FALSE WHERE service_id = %s",
                (service_id,),
            )
            cursor.execute(
                "UPDATE counters SET is_active = FALSE WHERE service_id = %s",
                (service_id,),
            )
    return jsonify(message="Service archived with its counters.", service_id=service_id)


@services_bp.get("/admin")
@auth_required(admin=True)
def list_all_services():
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT service_id, service_code, name, description, is_active, "
            "created_at, updated_at FROM services ORDER BY name"
        )
        services = cursor.fetchall()
    return jsonify(services=services)


def _validate_fields(payload, create):
    allowed = {"service_code", "name", "description"}
    if not create:
        allowed.add("is_active")
    if set(payload) - allowed:
        return None, fail("Unsupported service field.")
    if create and not {"service_code", "name"}.issubset(payload):
        return None, fail("service_code and name are required.")
    fields = {}
    if "service_code" in payload:
        code = payload["service_code"]
        if not isinstance(code, str) or not CODE_PATTERN.fullmatch(code.upper()):
            return None, fail("service_code must be 2 to 20 letters, digits, underscores, or hyphens.")
        fields["service_code"] = code.upper()
    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > NAME_LIMIT:
            return None, fail(f"name must contain 1 to {NAME_LIMIT} characters.")
        fields["name"] = name.strip()
    if "description" in payload:
        description = payload["description"]
        if description is not None and (
            not isinstance(description, str) or len(description) > DESCRIPTION_LIMIT
        ):
            return None, fail(f"description must be at most {DESCRIPTION_LIMIT} characters or null.")
        fields["description"] = description.strip() if description else description
    if "is_active" in payload:
        if not isinstance(payload["is_active"], bool):
            return None, fail("is_active must be a boolean.")
        fields["is_active"] = payload["is_active"]
    return fields, None
