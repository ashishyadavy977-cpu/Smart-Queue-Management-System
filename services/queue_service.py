from datetime import datetime, timezone
from math import ceil
from typing import Any

from database import dict_cursor
from services.waiting_time_service import WaitingTimeService


class QueueService:
    """Reusable read/query helpers for advanced queue tracking."""

    def get_queue_status(self, token_id: int, user_id: int) -> dict[str, Any] | None:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT t.token_id, t.service_id, s.name AS service_name, "
                "t.token_date, t.token_number, t.counter_id, c.name AS counter_name, "
                "t.priority_type, t.status, t.created_at, t.called_at, "
                "t.completed_at, t.appointment_id "
                "FROM tokens AS t "
                "JOIN services AS s ON s.service_id = t.service_id "
                "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
                "WHERE t.token_id = %s AND t.user_id = %s",
                (token_id, user_id),
            )
            token = cursor.fetchone()
            if token is None:
                return None

            cursor.execute(
                "SELECT COUNT(*) AS count FROM tokens "
                "WHERE service_id = %s AND token_date = CURDATE() "
                "AND status = 'waiting'",
                (token["service_id"],),
            )
            waiting_total = cursor.fetchone()["count"]

            cursor.execute(
                "SELECT COUNT(*) AS count FROM tokens "
                "WHERE service_id = %s AND token_date = CURDATE() "
                "AND status = 'completed'",
                (token["service_id"],),
            )
            total_served = cursor.fetchone()["count"]

            cursor.execute(
                "SELECT COUNT(*) AS count FROM counters "
                "WHERE service_id = %s AND is_active = TRUE",
                (token["service_id"],),
            )
            active_counters = cursor.fetchone()["count"]

            customers_ahead = 0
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
                customers_ahead = cursor.fetchone()["count"]
            elif token["status"] == "serving":
                customers_ahead = 0

            cursor.execute(
                "SELECT t.token_number, t.counter_id, c.name AS counter_name "
                "FROM tokens AS t "
                "LEFT JOIN counters AS c ON c.counter_id = t.counter_id "
                "WHERE t.service_id = %s AND t.token_date = CURDATE() "
                "AND t.status = 'serving'",
                (token["service_id"],),
            )
            currently_serving = cursor.fetchall()

        prediction = WaitingTimeService().predict_for_token(
            token,
            customers_ahead,
            active_counters,
            currently_serving,
        )
        return {
            "token": token,
            "booking_type": "Appointment" if token["appointment_id"] else "Walk-in",
            "queue_position": customers_ahead + 1 if token["status"] == "waiting" else None,
            "customers_ahead": customers_ahead,
            "waiting_total": waiting_total,
            "total_served_today": total_served,
            "active_counters": active_counters,
            "currently_serving": currently_serving,
            "estimated_wait_minutes": prediction["estimated_wait_minutes"],
            "estimated_call_time": prediction["estimated_call_time"],
            "confidence_level": prediction["confidence_level"],
            "prediction_method": prediction["prediction_method"],
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
