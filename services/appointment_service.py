from abc import ABC, abstractmethod
from datetime import date, datetime, time
from secrets import token_hex
from typing import Any

import mysql.connector

from database import dict_cursor, transaction


APPOINTMENT_STATUSES = {
    "booked",
    "confirmed",
    "checked_in",
    "completed",
    "cancelled",
    "no_show",
}


class AppointmentServiceInterface(ABC):
    @abstractmethod
    def reserve_slot(self, user_id: int, service_id: int, slot_id: int) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def cancel(self, appointment_id: int, user_id: int) -> dict[str, Any]:
        raise NotImplementedError


class AppointmentConflict(Exception):
    pass


class AppointmentNotFound(Exception):
    pass


class AppointmentService(AppointmentServiceInterface):
    def reserve_slot(self, user_id: int, service_id: int, slot_id: int) -> dict[str, Any]:
        try:
            with transaction() as connection:
                with dict_cursor(connection) as cursor:
                    cursor.execute(
                        "SELECT slot_id, service_id, appointment_date, start_time, "
                        "end_time, capacity, is_active "
                        "FROM appointment_time_slots "
                        "WHERE slot_id = %s AND service_id = %s FOR UPDATE",
                        (slot_id, service_id),
                    )
                    slot = cursor.fetchone()
                    if slot is None or not slot["is_active"]:
                        raise AppointmentConflict("Active appointment slot not found.")

                    cursor.execute(
                        "SELECT CURDATE() AS today, CURRENT_TIME() AS current_time"
                    )
                    now = cursor.fetchone()
                    appointment_date = slot["appointment_date"]
                    if isinstance(appointment_date, str):
                        appointment_date = date.fromisoformat(appointment_date)
                    if appointment_date < now["today"]:
                        raise AppointmentConflict("Past appointment dates are not allowed.")
                    if (
                        appointment_date == now["today"]
                        and slot["start_time"] <= now["current_time"]
                    ):
                        raise AppointmentConflict("This appointment slot has already started.")

                    cursor.execute(
                        "SELECT COUNT(*) AS count FROM appointments "
                        "WHERE slot_id = %s "
                        "AND status IN ('booked', 'confirmed', 'checked_in')",
                        (slot_id,),
                    )
                    count = cursor.fetchone()["count"]
                    if count >= slot["capacity"]:
                        raise AppointmentConflict("This appointment slot is fully booked.")

                    cursor.execute(
                        "SELECT appointment_id FROM appointments "
                        "WHERE user_id = %s AND slot_id = %s "
                        "AND status IN ('booked', 'confirmed', 'checked_in') "
                        "FOR UPDATE",
                        (user_id, slot_id),
                    )
                    if cursor.fetchone() is not None:
                        raise AppointmentConflict("You already have an active appointment in this slot.")

                    cursor.execute(
                        "INSERT INTO appointments "
                        "(user_id, service_id, slot_id, booking_reference, status) "
                        "VALUES (%s, %s, %s, %s, 'booked')",
                        (user_id, service_id, slot_id, f"APT-{token_hex(8).upper()}"),
                    )
                    appointment_id = cursor.lastrowid
                    cursor.execute(
                        "SELECT a.appointment_id, a.booking_reference, a.status, "
                        "a.created_at, a.updated_at, s.slot_id, s.appointment_date, "
                        "s.start_time, s.end_time, s.capacity, s.service_id, "
                        "sv.name AS service_name "
                        "FROM appointments AS a "
                        "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                        "JOIN services AS sv ON sv.service_id = s.service_id "
                        "WHERE a.appointment_id = %s",
                        (appointment_id,),
                    )
                    return cursor.fetchone()
        except mysql.connector.IntegrityError as error:
            if getattr(error, "errno", None) == 1062:
                raise AppointmentConflict("Duplicate or concurrent appointment booking.") from error
            raise

    def cancel(self, appointment_id: int, user_id: int) -> dict[str, Any]:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT appointment_id, status FROM appointments "
                    "WHERE appointment_id = %s AND user_id = %s FOR UPDATE",
                    (appointment_id, user_id),
                )
                appointment = cursor.fetchone()
                if appointment is None:
                    raise AppointmentNotFound("Appointment not found.")
                if appointment["status"] in {"cancelled", "completed", "no_show"}:
                    raise AppointmentConflict("This appointment cannot be cancelled.")
                cursor.execute(
                    "UPDATE appointments SET status = 'cancelled' "
                    "WHERE appointment_id = %s",
                    (appointment_id,),
                )
                return {"appointment_id": appointment_id, "status": "cancelled"}

    def reschedule(
        self,
        appointment_id: int,
        user_id: int,
        service_id: int,
        slot_id: int,
    ) -> dict[str, Any]:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT appointment_id, status FROM appointments "
                    "WHERE appointment_id = %s AND user_id = %s FOR UPDATE",
                    (appointment_id, user_id),
                )
                appointment = cursor.fetchone()
                if appointment is None:
                    raise AppointmentNotFound("Appointment not found.")
                if appointment["status"] in {"cancelled", "completed", "no_show"}:
                    raise AppointmentConflict("This appointment cannot be rescheduled.")

                cursor.execute(
                    "SELECT slot_id, appointment_date, start_time, capacity, is_active "
                    "FROM appointment_time_slots "
                    "WHERE slot_id = %s AND service_id = %s FOR UPDATE",
                    (slot_id, service_id),
                )
                slot = cursor.fetchone()
                if slot is None or not slot["is_active"]:
                    raise AppointmentConflict("Active appointment slot not found.")

                cursor.execute(
                    "SELECT CURDATE() AS today, CURRENT_TIME() AS current_time"
                )
                now = cursor.fetchone()
                appointment_date = slot["appointment_date"]
                if isinstance(appointment_date, str):
                    appointment_date = date.fromisoformat(appointment_date)
                if appointment_date < now["today"] or (
                    appointment_date == now["today"]
                    and slot["start_time"] <= now["current_time"]
                ):
                    raise AppointmentConflict("Past or started appointment slots are not allowed.")

                cursor.execute(
                    "SELECT COUNT(*) AS count FROM appointments "
                    "WHERE slot_id = %s "
                    "AND appointment_id <> %s "
                    "AND status IN ('booked', 'confirmed', 'checked_in')",
                    (slot_id, appointment_id),
                )
                if cursor.fetchone()["count"] >= slot["capacity"]:
                    raise AppointmentConflict("This appointment slot is fully booked.")

                cursor.execute(
                    "SELECT appointment_id FROM appointments "
                    "WHERE user_id = %s AND slot_id = %s "
                    "AND appointment_id <> %s "
                    "AND status IN ('booked', 'confirmed', 'checked_in') "
                    "FOR UPDATE",
                    (user_id, slot_id, appointment_id),
                )
                if cursor.fetchone() is not None:
                    raise AppointmentConflict("You already have an active appointment in this slot.")

                cursor.execute(
                    "UPDATE appointments SET service_id = %s, slot_id = %s "
                    "WHERE appointment_id = %s",
                    (service_id, slot_id, appointment_id),
                )
                cursor.execute(
                    "SELECT a.appointment_id, a.booking_reference, a.status, "
                    "a.updated_at, s.appointment_date, s.start_time, s.end_time, "
                    "sv.name AS service_name "
                    "FROM appointments AS a "
                    "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                    "JOIN services AS sv ON sv.service_id = a.service_id "
                    "WHERE a.appointment_id = %s",
                    (appointment_id,),
                )
                return cursor.fetchone()

    def available_slots(self, service_id: int, appointment_date: date) -> list[dict[str, Any]]:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT s.slot_id, s.service_id, s.appointment_date, s.start_time, "
                "s.end_time, s.capacity, s.is_active, "
                "COUNT(a.appointment_id) AS booked_count "
                "FROM appointment_time_slots AS s "
                "LEFT JOIN appointments AS a "
                "ON a.slot_id = s.slot_id "
                "AND a.status IN ('booked', 'confirmed', 'checked_in') "
                "WHERE s.service_id = %s AND s.appointment_date = %s "
                "AND s.is_active = TRUE "
                "AND (s.appointment_date > CURDATE() "
                "OR (s.appointment_date = CURDATE() AND s.start_time > CURRENT_TIME())) "
                "GROUP BY s.slot_id, s.service_id, s.appointment_date, s.start_time, "
                "s.end_time, s.capacity, s.is_active "
                "HAVING COUNT(a.appointment_id) < s.capacity "
                "ORDER BY s.start_time",
                (service_id, appointment_date),
            )
            return cursor.fetchall()

    def appointment_history(
        self,
        user_id: int,
        upcoming: bool | None = None,
    ) -> list[dict[str, Any]]:
        filters = ["a.user_id = %s"]
        values: list[Any] = [user_id]
        if upcoming is True:
            filters.append(
                "(s.appointment_date > CURDATE() "
                "OR (s.appointment_date = CURDATE() AND s.start_time >= CURRENT_TIME()))"
            )
            filters.append("a.status IN ('booked', 'confirmed', 'checked_in')")
        elif upcoming is False:
            filters.append(
                "(s.appointment_date < CURDATE() "
                "OR (s.appointment_date = CURDATE() AND s.end_time < CURRENT_TIME()))"
            )

        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT a.appointment_id, a.booking_reference, a.status, "
                "a.created_at, a.updated_at, s.slot_id, s.appointment_date, "
                "s.start_time, s.end_time, sv.service_id, sv.service_code, "
                "sv.name AS service_name "
                "FROM appointments AS a "
                "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                "JOIN services AS sv ON sv.service_id = a.service_id "
                f"WHERE {' AND '.join(filters)} "
                "ORDER BY s.appointment_date DESC, s.start_time DESC",
                tuple(values),
            )
            return cursor.fetchall()
