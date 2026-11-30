from datetime import date, datetime, timedelta
from typing import Any

from database import dict_cursor


class AnalyticsService:
    MAX_DAYS = 366

    @staticmethod
    def parse_date(value: str | None, field_name: str) -> date | None:
        if value is None or value == "":
            return None
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a date in YYYY-MM-DD format.")
        try:
            parsed = date.fromisoformat(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{field_name} must be in YYYY-MM-DD format.") from error
        if parsed.isoformat() != value:
            raise ValueError(f"{field_name} must be in YYYY-MM-DD format.")
        return parsed

    def resolve_range(
        self,
        period: str | None,
        start_value: str | None,
        end_value: str | None,
        today: date,
    ) -> tuple[date, date]:
        start = self.parse_date(start_value, "from_date")
        end = self.parse_date(end_value, "to_date")

        if period:
            period = period.lower()
            ranges = {
                "today": (today, today),
                "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
                "7d": (today - timedelta(days=6), today),
                "30d": (today - timedelta(days=29), today),
                "this_month": (today.replace(day=1), today),
                "previous_month": self._previous_month_range(today),
            }
            if period not in ranges:
                raise ValueError("period is not supported.")
            start, end = ranges[period]

        end = end or today
        start = start or (end - timedelta(days=29))
        if start > end:
            raise ValueError("from_date must be on or before to_date.")
        if (end - start).days >= self.MAX_DAYS:
            raise ValueError("Report date range cannot exceed 366 days.")
        return start, end

    @staticmethod
    def _previous_month_range(today: date) -> tuple[date, date]:
        first_this_month = today.replace(day=1)
        last_previous = first_this_month - timedelta(days=1)
        return last_previous.replace(day=1), last_previous

    def dashboard(self, start: date, end: date, service_id: int | None = None) -> dict[str, Any]:
        token_filter = "t.token_date BETWEEN %s AND %s"
        values: tuple[Any, ...] = (start, end)
        service_token_filter = ""
        appointment_filter = ""
        appointment_values: tuple[Any, ...] = (start, end)
        if service_id:
            service_token_filter = " AND t.service_id = %s"
            appointment_filter = " AND a.service_id = %s"
            values += (service_id,)
            appointment_values += (service_id,)

        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS total_users "
                "FROM users AS u "
                "LEFT JOIN admins AS a ON a.user_id = u.user_id "
                "WHERE u.is_active = TRUE AND a.user_id IS NULL"
            )
            total_users = cursor.fetchone()["total_users"]

            cursor.execute(
                "SELECT COUNT(*) AS total_tokens, "
                "COALESCE(SUM(t.status = 'completed'), 0) AS completed, "
                "COALESCE(SUM(t.status = 'waiting'), 0) AS waiting, "
                "COALESCE(SUM(t.status = 'cancelled'), 0) AS cancelled, "
                "COALESCE(SUM(t.status = 'skipped'), 0) AS skipped, "
                "COALESCE(SUM(t.appointment_id IS NOT NULL), 0) AS appointments, "
                "COALESCE(SUM(t.appointment_id IS NULL), 0) AS walk_ins, "
                "ROUND(AVG(TIMESTAMPDIFF(MINUTE, t.created_at, t.called_at)), 2) "
                "AS average_wait_minutes, "
                "ROUND(AVG(TIMESTAMPDIFF(MINUTE, t.called_at, t.completed_at)), 2) "
                "AS average_service_minutes "
                "FROM tokens AS t "
                f"WHERE {token_filter}{service_token_filter}",
                values,
            )
            tokens = cursor.fetchone()

            cursor.execute(
                "SELECT COUNT(*) AS total, "
                "COALESCE(SUM(a.status = 'completed'), 0) AS completed, "
                "COALESCE(SUM(a.status = 'cancelled'), 0) AS cancelled, "
                "COALESCE(SUM(a.status = 'confirmed'), 0) AS confirmed, "
                "COALESCE(SUM(a.status = 'booked'), 0) AS pending "
                "FROM appointments AS a "
                "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                "WHERE s.appointment_date BETWEEN %s AND %s"
                f"{appointment_filter}",
                appointment_values,
            )
            appointments = cursor.fetchone()

        total = tokens["total_tokens"] or 0
        completed = tokens["completed"] or 0
        appointment_total = appointments["total"] or 0
        appointment_completed = appointments["completed"] or 0
        return {
            "total_registered_users": total_users,
            "total_tokens": total,
            "customers_served": completed,
            "waiting_customers": tokens["waiting"] or 0,
            "cancelled_tokens": tokens["cancelled"] or 0,
            "total_appointments": appointment_total,
            "completed_appointments": appointment_completed,
            "cancelled_appointments": appointments["cancelled"] or 0,
            "confirmed_appointments": appointments["confirmed"] or 0,
            "pending_appointments": appointments["pending"] or 0,
            "average_wait_minutes": tokens["average_wait_minutes"],
            "average_service_minutes": tokens["average_service_minutes"],
            "queue_completion_rate": round(completed * 100 / total, 2) if total else 0,
            "appointment_completion_rate": (
                round(appointment_completed * 100 / appointment_total, 2)
                if appointment_total
                else 0
            ),
            "walk_in_tokens": tokens["walk_ins"] or 0,
            "appointment_tokens": tokens["appointments"] or 0,
            "skipped_tokens": tokens["skipped"] or 0,
        }

    def daily_trend(self, start: date, end: date, service_id: int | None = None) -> list[dict[str, Any]]:
        filters = ["t.token_date BETWEEN %s AND %s"]
        values: tuple[Any, ...] = (start, end)
        if service_id:
            filters.append("t.service_id = %s")
            values += (service_id,)
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT t.token_date AS date, COUNT(*) AS total, "
                "COALESCE(SUM(t.status = 'completed'), 0) AS completed, "
                "COALESCE(SUM(t.status = 'cancelled'), 0) AS cancelled "
                "FROM tokens AS t "
                f"WHERE {' AND '.join(filters)} "
                "GROUP BY t.token_date ORDER BY t.token_date",
                values,
            )
            return cursor.fetchall()

    def peak_hours(self, start: date, end: date, service_id: int | None = None) -> list[dict[str, Any]]:
        filters = ["t.token_date BETWEEN %s AND %s"]
        values: tuple[Any, ...] = (start, end)
        if service_id:
            filters.append("t.service_id = %s")
            values += (service_id,)
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT HOUR(t.created_at) AS hour, COUNT(*) AS total "
                "FROM tokens AS t "
                f"WHERE {' AND '.join(filters)} "
                "GROUP BY HOUR(t.created_at) ORDER BY total DESC, hour",
                values,
            )
            return cursor.fetchall()

    def service_ranking(
        self,
        start: date,
        end: date,
    ) -> list[dict[str, Any]]:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT s.service_id, s.service_code, s.name, "
                "COUNT(t.token_id) AS total, "
                "COALESCE(SUM(t.status = 'completed'), 0) AS completed, "
                "COALESCE(SUM(t.status = 'cancelled'), 0) AS cancelled, "
                "ROUND(AVG(TIMESTAMPDIFF(MINUTE, t.created_at, t.called_at)), 2) "
                "AS average_wait_minutes, "
                "ROUND(AVG(TIMESTAMPDIFF(MINUTE, t.called_at, t.completed_at)), 2) "
                "AS average_service_minutes "
                "FROM services AS s "
                "LEFT JOIN tokens AS t ON t.service_id = s.service_id "
                "AND t.token_date BETWEEN %s AND %s "
                "GROUP BY s.service_id, s.service_code, s.name "
                "ORDER BY total DESC, s.name",
                (start, end),
            )
            return cursor.fetchall()

    def appointment_trend(
        self,
        start: date,
        end: date,
        service_id: int | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        filters = ["s.appointment_date BETWEEN %s AND %s"]
        values: tuple[Any, ...] = (start, end)
        if service_id:
            filters.append("a.service_id = %s")
            values += (service_id,)
        if status:
            filters.append("a.status = %s")
            values += (status,)
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT s.appointment_date AS date, COUNT(*) AS total, "
                "COALESCE(SUM(a.status = 'completed'), 0) AS completed, "
                "COALESCE(SUM(a.status = 'cancelled'), 0) AS cancelled "
                "FROM appointments AS a "
                "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                f"WHERE {' AND '.join(filters)} "
                "GROUP BY s.appointment_date ORDER BY s.appointment_date",
                values,
            )
            return cursor.fetchall()

    def customer_analytics(self, user_id: int) -> dict[str, Any]:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS total_tokens, "
                "COALESCE(SUM(t.status = 'completed'), 0) AS completed_tokens, "
                "COALESCE(SUM(t.status = 'cancelled'), 0) AS cancelled_tokens "
                "FROM tokens AS t WHERE t.user_id = %s",
                (user_id,),
            )
            tokens = cursor.fetchone()
            cursor.execute(
                "SELECT COUNT(*) AS total_appointments, "
                "COALESCE(SUM(a.status = 'completed'), 0) AS completed_appointments, "
                "COALESCE(SUM(a.status = 'cancelled'), 0) AS cancelled_appointments "
                "FROM appointments AS a WHERE a.user_id = %s",
                (user_id,),
            )
            appointments = cursor.fetchone()
            cursor.execute(
                "SELECT s.service_id, s.name, COUNT(*) AS visits "
                "FROM tokens AS t JOIN services AS s ON s.service_id = t.service_id "
                "WHERE t.user_id = %s GROUP BY s.service_id, s.name "
                "ORDER BY visits DESC, s.name LIMIT 5",
                (user_id,),
            )
            services = cursor.fetchall()
            cursor.execute(
                "SELECT 'token' AS activity_type, t.token_id AS activity_id, "
                "t.status, t.token_date AS activity_date, t.created_at "
                "FROM tokens AS t WHERE t.user_id = %s "
                "UNION ALL "
                "SELECT 'appointment' AS activity_type, a.appointment_id AS activity_id, "
                "a.status, s.appointment_date AS activity_date, a.created_at "
                "FROM appointments AS a "
                "JOIN appointment_time_slots AS s ON s.slot_id = a.slot_id "
                "WHERE a.user_id = %s "
                "ORDER BY created_at DESC LIMIT 10",
                (user_id, user_id),
            )
            activity = cursor.fetchall()
        return {
            "tokens": tokens,
            "appointments": appointments,
            "frequent_services": services,
            "recent_activity": activity,
        }
