from flask import Blueprint, jsonify, session
from flask_wtf.csrf import generate_csrf
from mysql.connector import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from database import dict_cursor, transaction
from routes.common import (
    PHONE_PATTERN,
    fail,
    is_duplicate_key,
    is_valid_email,
    read_json,
    validate_password,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.get("/csrf")
def csrf_token():
    return jsonify(csrf_token=generate_csrf())


@auth_bp.post("/register")
def register():
    payload, error = read_json()
    if error:
        return error

    full_name = payload.get("full_name")
    email = payload.get("email")
    password = payload.get("password")
    phone = payload.get("phone")
    if set(payload) - {"full_name", "email", "password", "phone"}:
        return fail("Unsupported registration field.")

    if not isinstance(full_name, str) or not full_name.strip() or len(full_name.strip()) > 120:
        return fail("full_name must contain 1 to 120 characters.")
    full_name = full_name.strip()
    if not is_valid_email(email):
        return fail("A valid email address is required.")
    email = email.strip().lower()
    password_error = validate_password(password)
    if password_error:
        return fail(password_error)
    if phone is not None:
        if not isinstance(phone, str) or not phone.strip():
            return fail("phone must be a non-empty string when supplied.")
        phone = phone.strip()
        if not PHONE_PATTERN.fullmatch(phone):
            return fail("phone must contain 7 to 25 valid phone characters.")

    password_hash = generate_password_hash(password)
    try:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "INSERT INTO users (full_name, email, phone, password_hash) "
                    "VALUES (%s, %s, %s, %s)",
                    (full_name, email, phone, password_hash),
                )
                user_id = cursor.lastrowid
    except IntegrityError as error:
        if is_duplicate_key(error):
            return fail("An account with that email or phone already exists.", 409, "conflict")
        raise

    session.clear()
    session["user_id"] = user_id
    session["role"] = "user"
    session.permanent = True
    return jsonify(
        user={"user_id": user_id, "full_name": full_name, "email": email, "role": "user"},
        csrf_token=generate_csrf(),
    ), 201


@auth_bp.post("/login")
def login():
    return _login(admin_only=False)


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify(message="Logged out.", csrf_token=generate_csrf())


def _login(admin_only):
    payload, error = read_json()
    if error:
        return error
    email = payload.get("email")
    password = payload.get("password")
    if not is_valid_email(email) or not isinstance(password, str) or not password:
        return fail("Invalid email or password.", 401, "unauthenticated")

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT u.user_id, u.full_name, u.email, u.password_hash, "
            "u.is_active, a.role AS admin_role "
            "FROM users AS u "
            "LEFT JOIN admins AS a ON a.user_id = u.user_id "
            "WHERE u.email = %s",
            (email.strip().lower(),),
        )
        user = cursor.fetchone()

    valid_password = False
    if user and user["password_hash"]:
        try:
            valid_password = check_password_hash(user["password_hash"], password)
        except (TypeError, ValueError):
            valid_password = False
    if (
        not user
        or not user["is_active"]
        or not valid_password
        or (admin_only and user["admin_role"] is None)
    ):
        return fail("Invalid email or password.", 401, "unauthenticated")

    with dict_cursor() as cursor:
        cursor.execute(
            "UPDATE users SET last_login_at = CURRENT_TIMESTAMP WHERE user_id = %s",
            (user["user_id"],),
        )

    session.clear()
    session["user_id"] = user["user_id"]
    session["role"] = "admin" if user["admin_role"] else "user"
    session.permanent = True
    return jsonify(
        user={
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "role": session["role"],
        },
        csrf_token=generate_csrf(),
    )
