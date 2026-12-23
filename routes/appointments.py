import re
from datetime import date, time, timedelta

import mysql.connector
from flask import Blueprint, current_app, g, jsonify, request

from database import dict_cursor, transaction
from routes.common import auth_required, fail, pagination, parse_positive_int, read_json
from services.appointment_service import (
    APPOINTMENT_STATUSES,
    AppointmentConflict,
    AppointmentNotFound,
    AppointmentService,
)
from services.notification_dispatcher import NotificationDispatcher

appointments_bp = Blueprint("appointments", __name__, url_prefix="/api/appointments")
TIME_PATTERN = re.compile(r"^\d{2}:\d{2}(?::\d{2})?$")


def parse_appointment_date(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.isoformat() == value else None


@appointments_bp.get("/slots")
@auth_required()
def available_slots():
    service_id, error = parse_positive_int(request.args.get("service_id"), "service_id")
    if error:
        return fail(error)
    appointment_date = parse_appointment_date(request.args.get("date"))
    if appointment_date is None:
        return fail("date must be in YYYY-MM-DD format.")
    if appointment_date < date.today():
        return fail("Past appointment dates are not allowed.")

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT service_id FROM services "
            "WHERE service_id = %s AND is_active = TRUE",
            (service_id,),
        )
        if cursor.fetchone() is None:
            return fail("Active service not found.", 404, "not_found")
    slots = AppointmentService().available_slots(service_id, appointment_date)
    return jsonify(slots=slots)


@appointments_bp.post("")
@auth_required()
def create_appointment():
    payload, error = read_json()
    if error:
        return error
    if set(payload) - {"service_id", "slot_id"}:
        return fail("Provide only service_id and slot_id.")
    service_id, error = parse_positive_int(payload.get("service_id"), "service_id")
    if error:
        return fail(error)
    slot_id, error = parse_positive_int(payload.get("slot_id"), "slot_id")
    if error:
        return fail(error)
    try:
        appointment = AppointmentService().reserve_slot(
            g.current_user["user_id"],
            service_id,
            slot_id,
        )
    except AppointmentConflict as conflict:
        return fail(str(conflict), 409, "conflict")
    try:
        NotificationDispatcher().enqueue_appointment_event(
            user_id=g.current_user["user_id"],
            appointment_id=appointment["appointment_id"],
            event_name="booked",
            service_name=appointment["service_name"],
            appointment_date=str(appointment["appointment_date"]),
            appointment_time=str(appointment["start_time"]),
        )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the appointment booking notification.")
    return jsonify(message="Appointment booked successfully.", appointment=appointment), 201


@appointments_bp.get("")
@auth_required()
def my_appointments():
    upcoming_value = request.args.get("upcoming")
    upcoming = None
    if upcoming_value:
        if upcoming_value not in {"true", "false"}:
            return fail("upcoming must be true or false.")
        upcoming = upcoming_value == "true"
    appointments = AppointmentService().appointment_history(
        g.current_user["user_id"],
        upcoming,
    )
    return jsonify(appointments=appointments)


@appointments_bp.patch("/<int:appointment_id>/cancel")
@auth_required()
def cancel_appointment(appointment_id):
    try:
        result = AppointmentService().cancel(
            appointment_id,
            g.current_user["user_id"],
        )
    except AppointmentNotFound as not_found:
        return fail(str(not_found), 404, "not_found")
    except AppointmentConflict as conflict:
        return fail(str(conflict), 409, "conflict")
    try:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT s.appointment_date, s.start_time, sv.name AS service_name "
                "FROM appointments AS a "
                "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                "JOIN services AS sv ON sv.service_id = a.service_id "
                "WHERE a.appointment_id = %s",
                (appointment_id,),
            )
            details = cursor.fetchone()
        if details:
            NotificationDispatcher().enqueue_appointment_event(
                user_id=g.current_user["user_id"],
                appointment_id=appointment_id,
                event_name="cancelled",
                service_name=details["service_name"],
                appointment_date=str(details["appointment_date"]),
                appointment_time=str(details["start_time"]),
            )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the appointment cancellation notification.")
    return jsonify(message="Appointment cancelled.", **result)


@appointments_bp.patch("/<int:appointment_id>/reschedule")
@auth_required()
def reschedule_appointment(appointment_id):
    payload, error = read_json()
    if error:
        return error
    if set(payload) - {"service_id", "slot_id"}:
        return fail("Provide only service_id and slot_id.")
    service_id, error = parse_positive_int(payload.get("service_id"), "service_id")
    if error:
        return fail(error)
    slot_id, error = parse_positive_int(payload.get("slot_id"), "slot_id")
    if error:
        return fail(error)
    try:
        appointment = AppointmentService().reschedule(
            appointment_id,
            g.current_user["user_id"],
            service_id,
            slot_id,
        )
    except AppointmentNotFound as not_found:
        return fail(str(not_found), 404, "not_found")
    except AppointmentConflict as conflict:
        return fail(str(conflict), 409, "conflict")
    try:
        NotificationDispatcher().enqueue_appointment_event(
            user_id=g.current_user["user_id"],
            appointment_id=appointment_id,
            event_name="rescheduled",
            service_name=appointment["service_name"],
            appointment_date=str(appointment["appointment_date"]),
            appointment_time=str(appointment["start_time"]),
        )
    except mysql.connector.Error:
        current_app.logger.exception("Could not enqueue the appointment rescheduling notification.")
    return jsonify(message="Appointment rescheduled successfully.", appointment=appointment)


@appointments_bp.get("/admin")
@auth_required(admin=True)
def admin_appointments():
    limit, offset, error = pagination()
    if error:
        return error

    filters = []
    values = []
    date_value = request.args.get("date")
    if date_value:
        appointment_date = parse_appointment_date(date_value)
        if appointment_date is None:
            return fail("date must be in YYYY-MM-DD format.")
        filters.append("s.appointment_date = %s")
        values.append(appointment_date)

    service_value = request.args.get("service_id")
    if service_value:
        service_id, parse_error = parse_positive_int(service_value, "service_id")
        if parse_error:
            return fail(parse_error)
        filters.append("a.service_id = %s")
        values.append(service_id)

    status = request.args.get("status")
    if status:
        if status not in APPOINTMENT_STATUSES:
            return fail("status is not supported.")
        filters.append("a.status = %s")
        values.append(status)

    search = request.args.get("search", "").strip()
    if len(search) > 100:
        return fail("search must be at most 100 characters.")
    if search:
        filters.append(
            "LOCATE(%s, CONCAT_WS(' ', u.full_name, u.email, COALESCE(u.phone, ''), "
            "a.booking_reference)) > 0"
        )
        values.append(search)

    where_sql = f"WHERE {' AND '.join(filters)}" if filters else ""
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM appointments AS a "
            "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
            "JOIN users AS u ON u.user_id = a.user_id "
            f"{where_sql}",
            tuple(values),
        )
        total = cursor.fetchone()["total"]
        cursor.execute(
            "SELECT a.appointment_id, a.booking_reference, a.status, "
            "a.created_at, a.updated_at, u.user_id, u.full_name, u.email, u.phone, "
            "s.appointment_date, s.start_time, s.end_time, "
            "sv.service_id, sv.service_code, sv.name AS service_name "
            "FROM appointments AS a "
            "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
            "JOIN users AS u ON u.user_id = a.user_id "
            "JOIN services AS sv ON sv.service_id = a.service_id "
            f"{where_sql} "
            "ORDER BY s.appointment_date DESC, s.start_time DESC "
            "LIMIT %s OFFSET %s",
            tuple(values) + (limit, offset),
        )
        appointments = cursor.fetchall()
    return jsonify(
        appointments=appointments,
        total=total,
        limit=limit,
        offset=offset,
    )


@appointments_bp.patch("/admin/<int:appointment_id>/status")
@auth_required(admin=True)
def admin_appointment_status(appointment_id):
    payload, error = read_json()
    if error:
        return error
    if set(payload) != {"status"}:
        return fail("Provide only status.")
    status = payload["status"]
    if status not in APPOINTMENT_STATUSES:
        return fail("status is not supported.")
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT appointment_id, status FROM appointments "
                "WHERE appointment_id = %s FOR UPDATE",
                (appointment_id,),
            )
            appointment = cursor.fetchone()
            if appointment is None:
                return fail("Appointment not found.", 404, "not_found")
            cursor.execute(
                "UPDATE appointments SET status = %s WHERE appointment_id = %s",
                (status, appointment_id),
            )
    return jsonify(appointment_id=appointment_id, status=status)


@appointments_bp.post("/<int:appointment_id>/check-in")
@auth_required()
def check_in_appointment(appointment_id):
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT a.appointment_id, a.status, a.user_id, a.service_id, "
                "s.appointment_date, s.start_time "
                "FROM appointments AS a "
                "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                "WHERE a.appointment_id = %s AND a.user_id = %s FOR UPDATE",
                (appointment_id, g.current_user["user_id"]),
            )
            appointment = cursor.fetchone()
            if appointment is None:
                return fail("Appointment not found.", 404, "not_found")
            if appointment["status"] not in {"booked", "confirmed"}:
                return fail("Only booked or confirmed appointments can be checked in.", 409, "conflict")
            cursor.execute(
                "SELECT CURDATE() AS today, CURRENT_TIME() AS current_time"
            )
            now = cursor.fetchone()
            if appointment["appointment_date"] != now["today"]:
                return fail("Check-in is only available on the appointment date.", 409, "conflict")

            cursor.execute(
                "SELECT token_id FROM tokens "
                "WHERE appointment_id = %s "
                "AND status IN ('waiting', 'serving') "
                "FOR UPDATE",
                (appointment_id,),
            )
            if cursor.fetchone() is not None:
                return fail("A queue token already exists for this appointment.", 409, "conflict")

            cursor.execute(
                "SELECT COALESCE(MAX(token_number), 0) + 1 AS next_number "
                "FROM tokens "
                "WHERE service_id = %s AND token_date = CURDATE()",
                (appointment["service_id"],),
            )
            token_number = cursor.fetchone()["next_number"]
            cursor.execute(
                "INSERT INTO tokens "
                "(service_id, token_date, token_number, user_id, counter_id, "
                "priority_type, status, appointment_id) "
                "VALUES (%s, CURDATE(), %s, %s, NULL, 'normal', 'waiting', %s)",
                (
                    appointment["service_id"],
                    token_number,
                    g.current_user["user_id"],
                    appointment_id,
                ),
            )
            token_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO queue_history "
                "(token_id, event_type, status, changed_by_user_id, note) "
                "VALUES (%s, 'created', 'waiting', %s, 'Appointment check-in.')",
                (token_id, g.current_user["user_id"]),
            )
            cursor.execute(
                "UPDATE appointments SET status = 'checked_in' "
                "WHERE appointment_id = %s",
                (appointment_id,),
            )
    return jsonify(
        message="Appointment checked in.",
        appointment_id=appointment_id,
        token_id=token_id,
        token_number=token_number,
        status="checked_in",
    ), 201


@appointments_bp.get("/admin/stats")
@auth_required(admin=True)
def appointment_stats():
    date_value = request.args.get("date")
    appointment_date = parse_appointment_date(date_value) if date_value else date.today()
    if appointment_date is None:
        return fail("date must be in YYYY-MM-DD format.")
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(a.status = 'booked'), 0) AS booked, "
            "COALESCE(SUM(a.status = 'confirmed'), 0) AS confirmed, "
            "COALESCE(SUM(a.status = 'checked_in'), 0) AS checked_in, "
            "COALESCE(SUM(a.status = 'completed'), 0) AS completed, "
            "COALESCE(SUM(a.status = 'cancelled'), 0) AS cancelled, "
            "COALESCE(SUM(a.status = 'no_show'), 0) AS no_show "
            "FROM appointments AS a "
            "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
            "WHERE s.appointment_date = %s",
            (appointment_date,),
        )
        stats = cursor.fetchone()
    return jsonify(date=appointment_date, stats=stats)


@appointments_bp.get("/admin/slots")
@auth_required(admin=True)
def admin_slots():
    service_value = request.args.get("service_id")
    date_value = request.args.get("date")
    filters = []
    values = []
    if service_value:
        service_id, parse_error = parse_positive_int(service_value, "service_id")
        if parse_error:
            return fail(parse_error)
        filters.append("service_id = %s")
        values.append(service_id)
    if date_value:
        appointment_date = parse_appointment_date(date_value)
        if appointment_date is None:
            return fail("date must be in YYYY-MM-DD format.")
        filters.append("appointment_date = %s")
        values.append(appointment_date)
    where_sql = f"WHERE {' AND '.join(filters)}" if filters else ""
    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT slot_id, service_id, appointment_date, start_time, end_time, "
            "capacity, is_active, created_at "
            "FROM appointment_time_slots "
            f"{where_sql} ORDER BY appointment_date DESC, start_time",
            tuple(values),
        )
        slots = cursor.fetchall()
    return jsonify(slots=slots)


@appointments_bp.post("/admin/slots")
@auth_required(admin=True)
def create_slot():
    payload, error = read_json()
    if error:
        return error
    required = {"service_id", "appointment_date", "start_time", "end_time", "capacity"}
    if set(payload) - required:
        return fail("Unsupported slot field.")
    if not required.issubset(payload):
        return fail("service_id, appointment_date, start_time, end_time, and capacity are required.")
    service_id, parse_error = parse_positive_int(payload["service_id"], "service_id")
    if parse_error:
        return fail(parse_error)
    appointment_date = parse_appointment_date(payload["appointment_date"])
    if appointment_date is None:
        return fail("appointment_date must be in YYYY-MM-DD format.")
    if appointment_date < date.today():
        return fail("Past appointment dates are not allowed.")
    start_time_value = payload["start_time"]
    end_time_value = payload["end_time"]
    start_time = _parse_time(start_time_value)
    end_time = _parse_time(end_time_value)
    if start_time is None or end_time is None:
        return fail("start_time and end_time must use HH:MM or HH:MM:SS format.")
    if end_time <= start_time:
        return fail("end_time must be after start_time.")
    capacity = payload["capacity"]
    if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
        return fail("capacity must be a positive integer.")

    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT service_id FROM services "
                "WHERE service_id = %s AND is_active = TRUE FOR UPDATE",
                (service_id,),
            )
            if cursor.fetchone() is None:
                return fail("Active service not found.", 404, "not_found")
            cursor.execute(
                "SELECT slot_id FROM appointment_time_slots "
                "WHERE service_id = %s AND appointment_date = %s "
                "AND start_time < %s AND end_time > %s "
                "FOR UPDATE",
                (service_id, appointment_date, end_time, start_time),
            )
            if cursor.fetchone() is not None:
                return fail("This time range overlaps an existing slot.", 409, "conflict")
            cursor.execute(
                "INSERT INTO appointment_time_slots "
                "(service_id, appointment_date, start_time, end_time, capacity) "
                "VALUES (%s, %s, %s, %s, %s)",
                (service_id, appointment_date, start_time_value, end_time_value, capacity),
            )
            slot_id = cursor.lastrowid
    return jsonify(slot_id=slot_id, service_id=service_id, appointment_date=appointment_date,
                   start_time=start_time_value, end_time=end_time_value, capacity=capacity), 201


@appointments_bp.patch("/admin/slots/<int:slot_id>")
@auth_required(admin=True)
def update_slot(slot_id):
    payload, error = read_json()
    if error:
        return error
    if not payload or set(payload) - {"capacity", "is_active", "start_time", "end_time"}:
        return fail("Unsupported slot field.")
    fields = {}
    parsed_times = {}
    if "capacity" in payload:
        capacity = payload["capacity"]
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            return fail("capacity must be a positive integer.")
        fields["capacity"] = capacity
    if "is_active" in payload:
        if not isinstance(payload["is_active"], bool):
            return fail("is_active must be a boolean.")
        fields["is_active"] = payload["is_active"]
    if "start_time" in payload:
        start_time = _parse_time(payload["start_time"])
        if start_time is None:
            return fail("start_time must use HH:MM or HH:MM:SS format.")
        fields["start_time"] = payload["start_time"]
        parsed_times["start_time"] = start_time
    if "end_time" in payload:
        end_time = _parse_time(payload["end_time"])
        if end_time is None:
            return fail("end_time must use HH:MM or HH:MM:SS format.")
        fields["end_time"] = payload["end_time"]
        parsed_times["end_time"] = end_time

    assignments = ", ".join(f"{field} = %s" for field in fields)
    with transaction() as connection:
        with dict_cursor(connection) as cursor:
            cursor.execute(
                "SELECT service_id, appointment_date, start_time, end_time "
                "FROM appointment_time_slots WHERE slot_id = %s FOR UPDATE",
                (slot_id,),
            )
            slot = cursor.fetchone()
            if slot is None:
                return fail("Time slot not found.", 404, "not_found")

            start_time = parsed_times.get("start_time", slot["start_time"])
            end_time = parsed_times.get("end_time", slot["end_time"])
            if _time_seconds(end_time) <= _time_seconds(start_time):
                return fail("end_time must be after start_time.")
            if "start_time" in fields or "end_time" in fields:
                cursor.execute(
                    "SELECT slot_id FROM appointment_time_slots "
                    "WHERE service_id = %s AND appointment_date = %s "
                    "AND slot_id <> %s AND start_time < %s AND end_time > %s "
                    "FOR UPDATE",
                    (
                        slot["service_id"],
                        slot["appointment_date"],
                        slot_id,
                        end_time,
                        start_time,
                    ),
                )
                if cursor.fetchone() is not None:
                    return fail("This time range overlaps an existing slot.", 409, "conflict")
            if "capacity" in fields:
                cursor.execute(
                    "SELECT COUNT(*) AS count FROM appointments "
                    "WHERE slot_id = %s "
                    "AND status IN ('booked', 'confirmed', 'checked_in')",
                    (slot_id,),
                )
                if fields["capacity"] < cursor.fetchone()["count"]:
                    return fail("capacity cannot be less than the number of active bookings.")
            cursor.execute(
                f"UPDATE appointment_time_slots SET {assignments} WHERE slot_id = %s",
                tuple(fields.values()) + (slot_id,),
            )
    return jsonify(slot_id=slot_id, message="Appointment time slot updated.")


def _parse_time(value):
    if not isinstance(value, str) or not TIME_PATTERN.fullmatch(value):
        return None
    try:
        return time.fromisoformat(value)
    except ValueError:
        return None


def _time_seconds(value):
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, time):
        return (
            value.hour * 3600
            + value.minute * 60
            + value.second
            + value.microsecond / 1_000_000
        )
    raise TypeError("Appointment slot times must be Python time or timedelta values.")
