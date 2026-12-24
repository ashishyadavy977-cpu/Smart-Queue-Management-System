import sqlite3
import re
from functools import wraps

from flask import g, jsonify, request, session

from database import dict_cursor

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^[0-9+(). -]{7,25}$")
CODE_PATTERN = re.compile(r"^[A-Z0-9_-]{2,20}$")
TOKEN_STATUSES = {"waiting", "serving", "completed", "skipped", "cancelled"}
PRIORITY_TYPES = {"normal", "senior", "emergency"}


def fail(message, status=400, error="invalid_request"):
    return jsonify(error=error, message=message), status


def read_json():
    if not request.is_json:
        return None, fail("Content-Type must be application/json.", 415, "unsupported_media_type")
    payload = request.get_json()
    if not isinstance(payload, dict):
        return None, fail("A JSON object is required.")
    return payload, None


def is_valid_email(value):
    return isinstance(value, str) and len(value) <= 254 and EMAIL_PATTERN.fullmatch(value) is not None


def validate_password(value):
    if not isinstance(value, str):
        return "Password must be a string."
    if len(value) < 6:
        return "Password must be at least 6 characters long."
    if len(value) > 1024:
        return "Password must not exceed 1024 characters."
    return None


def parse_positive_int(value, field_name):
    if isinstance(value, bool):
        return None, f"{field_name} must be a positive integer."
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.isdecimal():
        parsed = int(value)
    else:
        return None, f"{field_name} must be a positive integer."
    if parsed < 1:
        return None, f"{field_name} must be a positive integer."
    return parsed, None


def load_user(user_id):
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT u.user_id, u.full_name, u.email, u.is_active, "
            "a.role AS admin_role "
            "FROM users AS u "
            "LEFT JOIN admins AS a ON a.user_id = u.user_id "
            "WHERE u.user_id = %s",
            (user_id,),
        )
        return cursor.fetchone()


def auth_required(admin=False):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user_id, error = parse_positive_int(session.get("user_id"), "user_id")
            if error:
                session.clear()
                return fail("Authentication is required.", 401, "unauthenticated")

            user = load_user(user_id)
            if user is None or not user["is_active"]:
                session.clear()
                return fail("Authentication is required.", 401, "unauthenticated")
            if admin and user["admin_role"] is None:
                return fail("Administrator access is required.", 403, "forbidden")

            g.current_user = user
            return view(*args, **kwargs)

        return wrapped

    return decorator


def pagination(default_limit=50, max_limit=100):
    try:
        limit = int(request.args.get("limit", default_limit))
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        return None, None, fail("limit and offset must be integers.")
    if not 1 <= limit <= max_limit or not 0 <= offset <= 1_000_000:
        return None, None, fail(
            f"limit must be between 1 and {max_limit}; offset must be between 0 and 1000000."
        )
    return limit, offset, None


def is_duplicate_key(error):
    if isinstance(error, sqlite3.IntegrityError):
        return "UNIQUE constraint failed" in str(error) or "PRIMARY KEY constraint failed" in str(error)
    return getattr(error, "errno", None) == 1062
