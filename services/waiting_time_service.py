from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import ceil
from os import getenv
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from database import dict_cursor


@dataclass(frozen=True)
class WaitingTimeFeatures:
    service_id: int
    people_ahead: int
    active_counters: int
    average_service_seconds: float | None
    priority_type: str
    observed_wait_seconds: float | None = None


class WaitingTimeService:
    """Read-only data access for future waiting-time predictions.

    The existing tokens table is sufficient for an initial model:
    created_at identifies queue arrival, called_at identifies service start,
    completed_at identifies completion, and service/counter/priority/status
    provide the current queue and historical feature dimensions.
    """

    def get_completed_service_history(
        self,
        service_id: int,
        lookback_days: int = 30,
        limit: int = 5000,
    ) -> list[dict[str, Any]]:
        if isinstance(service_id, bool) or not isinstance(service_id, int) or service_id < 1:
            return []
        if isinstance(lookback_days, bool) or not isinstance(lookback_days, int):
            return []
        if lookback_days < 1 or lookback_days > 366:
            return []
        if isinstance(limit, bool) or not isinstance(limit, int):
            return []
        limit = min(max(limit, 1), 10000)

        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT token_id, service_id, counter_id, priority_type, status, "
                "created_at, called_at, completed_at "
                "FROM tokens "
                "WHERE service_id = %s "
                "AND status = 'completed' "
                "AND created_at IS NOT NULL "
                "AND called_at IS NOT NULL "
                "AND completed_at IS NOT NULL "
                "AND called_at >= created_at "
                "AND completed_at >= called_at "
                "AND completed_at >= CURRENT_TIMESTAMP - INTERVAL %s DAY "
                "ORDER BY completed_at DESC LIMIT %s",
                (service_id, lookback_days, limit),
            )
            return cursor.fetchall()

    def build_features(
        self,
        service_id: int,
        people_ahead: int,
        active_counters: int,
        priority_type: str,
        average_service_seconds: float | None,
    ) -> WaitingTimeFeatures | None:
        if (
            isinstance(service_id, bool)
            or not isinstance(service_id, int)
            or service_id < 1
            or isinstance(people_ahead, bool)
            or not isinstance(people_ahead, int)
            or people_ahead < 0
            or isinstance(active_counters, bool)
            or not isinstance(active_counters, int)
            or active_counters < 1
            or priority_type not in {"normal", "senior", "emergency"}
        ):
            return None
        if average_service_seconds is not None:
            if not isinstance(average_service_seconds, (int, float)):
                return None
            if average_service_seconds < 0:
                return None
        return WaitingTimeFeatures(
            service_id=service_id,
            people_ahead=people_ahead,
            active_counters=active_counters,
            average_service_seconds=average_service_seconds,
            priority_type=priority_type,
        )

    @staticmethod
    def observed_duration_seconds(row: dict[str, Any]) -> timedelta | None:
        created_at = row.get("created_at")
        completed_at = row.get("completed_at")
        if created_at is None or completed_at is None:
            return None
        try:
            duration = completed_at - created_at
        except (TypeError, ValueError):
            return None
        if duration.total_seconds() < 0:
            return None
        return duration

    def predict_wait(
        self,
        *,
        token_status: str,
        customers_ahead: int,
        active_counters: int,
        priority_type: str,
        service_id: int,
        serving_tokens: list[dict[str, Any]] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Return a statistical, best-effort prediction with no ML dependency."""
        if token_status in {"completed", "cancelled"}:
            return self._prediction_response(
                estimated_wait_minutes=0,
                estimated_call_time=None,
                confidence_level="unavailable",
                customers_ahead=max(customers_ahead, 0),
                active_counters=max(active_counters, 0),
                prediction_method="terminal_state",
                now=now,
            )
        if token_status == "skipped":
            customers_ahead = max(customers_ahead, 1)

        counters = max(active_counters, 0)
        ahead = max(customers_ahead, 0)
        history = self.get_completed_service_history(service_id)

        service_wait_seconds: list[float] = []
        service_duration_seconds: list[float] = []
        for row in history:
            created_at = row.get("created_at")
            called_at = row.get("called_at")
            completed_at = row.get("completed_at")
            if not all(isinstance(value, datetime) for value in (created_at, called_at, completed_at)):
                continue
            if called_at >= created_at:
                service_wait_seconds.append((called_at - created_at).total_seconds())
            if completed_at >= called_at:
                service_duration_seconds.append((completed_at - called_at).total_seconds())

        median_wait = self._median(service_wait_seconds)
        average_service = self._average(service_duration_seconds)
        serving_remaining = self._serving_remaining_seconds(
            serving_tokens or [],
            average_service,
            now or datetime.now(timezone.utc),
        )

        if counters == 0:
            estimated_seconds = None
            method = "no_active_counters"
            confidence = "unavailable"
        elif not service_duration_seconds and not service_wait_seconds:
            fallback_per_customer = self._fallback_minutes()
            estimated_seconds = ahead * fallback_per_customer * 60 / counters
            method = "queue_length_fallback"
            confidence = "low"
        else:
            work_seconds = ahead * (average_service or median_wait or 300)
            work_seconds += sum(serving_remaining)
            priority_factor = {"emergency": 0.75, "senior": 0.85, "normal": 1.0}[priority_type]
            estimated_seconds = max(work_seconds * priority_factor / counters, 0)
            method = "statistical_history"
            confidence = "high" if len(history) >= 30 else "medium"

        if estimated_seconds is None:
            estimated_wait_minutes = None
            estimated_call_time = None
        else:
            estimated_wait_minutes = max(ceil(estimated_seconds / 60), 0)
            estimated_call_time = self._format_call_time(
                now or datetime.now(timezone.utc),
                timedelta(minutes=estimated_wait_minutes),
            )

        return self._prediction_response(
            estimated_wait_minutes=estimated_wait_minutes,
            estimated_call_time=estimated_call_time,
            confidence_level=confidence,
            customers_ahead=ahead,
            active_counters=counters,
            prediction_method=method,
            now=now,
        )

    def predict_for_token(
        self,
        token: dict[str, Any],
        customers_ahead: int,
        active_counters: int,
        serving_tokens: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return self.predict_wait(
            token_status=str(token.get("status", "")),
            customers_ahead=customers_ahead,
            active_counters=active_counters,
            priority_type=str(token.get("priority_type", "normal")),
            service_id=int(token["service_id"]),
            serving_tokens=serving_tokens,
        )

    def predict_service_overview(self, service_id: int) -> dict[str, Any]:
        waiting_count = 0
        active_counters = 0
        average_predicted_wait = None
        average_actual_wait = None
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM tokens "
                "WHERE service_id = %s AND token_date = CURDATE() AND status = 'waiting'",
                (service_id,),
            )
            waiting_count = cursor.fetchone()["count"]
            cursor.execute(
                "SELECT COUNT(*) AS count FROM counters "
                "WHERE service_id = %s AND is_active = TRUE",
                (service_id,),
            )
            active_counters = cursor.fetchone()["count"]
            cursor.execute(
                "SELECT ROUND(AVG(TIMESTAMPDIFF(MINUTE, created_at, called_at)), 2) "
                "AS average_actual_wait FROM tokens "
                "WHERE service_id = %s AND status = 'completed' "
                "AND created_at IS NOT NULL AND called_at IS NOT NULL "
                "AND called_at >= created_at "
                "AND completed_at >= CURRENT_TIMESTAMP - INTERVAL 30 DAY",
                (service_id,),
            )
            actual_wait = cursor.fetchone()
            average_actual_wait = actual_wait["average_actual_wait"] if actual_wait else None

        if waiting_count and active_counters:
            prediction = self.predict_wait(
                token_status="waiting",
                customers_ahead=waiting_count,
                active_counters=active_counters,
                priority_type="normal",
                service_id=service_id,
            )
            average_predicted_wait = prediction["estimated_wait_minutes"]

        return {
            "service_id": service_id,
            "waiting_count": waiting_count,
            "active_counters": active_counters,
            "average_predicted_wait_minutes": average_predicted_wait,
            "average_actual_wait_minutes": average_actual_wait,
        }

    @staticmethod
    def _median(values: list[float]) -> float | None:
        if not values:
            return None
        ordered = sorted(values)
        midpoint = len(ordered) // 2
        if len(ordered) % 2:
            return ordered[midpoint]
        return (ordered[midpoint - 1] + ordered[midpoint]) / 2

    @staticmethod
    def _average(values: list[float]) -> float | None:
        if not values:
            return None
        return sum(values) / len(values)

    @staticmethod
    def _fallback_minutes() -> float:
        try:
            return max(float(getenv("PREDICTION_FALLBACK_MINUTES_PER_CUSTOMER", "5")), 0)
        except (TypeError, ValueError):
            return 5.0

    @staticmethod
    def _serving_remaining_seconds(
        serving_tokens: list[dict[str, Any]],
        average_service: float | None,
        now: datetime,
    ) -> list[float]:
        remaining: list[float] = []
        if average_service is None:
            return [0.0 for _ in serving_tokens]
        for token in serving_tokens:
            called_at = token.get("called_at")
            if isinstance(called_at, datetime):
                if called_at.tzinfo is None:
                    now_for_comparison = now.replace(tzinfo=None)
                    called_for_comparison = called_at
                else:
                    now_for_comparison = now
                    called_for_comparison = called_at
                    if now_for_comparison.tzinfo is None:
                        now_for_comparison = now_for_comparison.replace(tzinfo=timezone.utc)
                elapsed = max(
                    (now_for_comparison - called_for_comparison).total_seconds(),
                    0,
                )
                remaining.append(max(average_service - elapsed, 0))
            else:
                remaining.append(average_service)
        return remaining

    @staticmethod
    def _format_call_time(now: datetime, duration: timedelta) -> str:
        timezone_name = getenv("APP_TIMEZONE", "UTC")
        try:
            target_timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError:
            target_timezone = timezone.utc
        return (now.astimezone(target_timezone) + duration).isoformat()

    @staticmethod
    def _prediction_response(
        *,
        estimated_wait_minutes: int | None,
        estimated_call_time: str | None,
        confidence_level: str,
        customers_ahead: int,
        active_counters: int,
        prediction_method: str,
        now: datetime | None,
    ) -> dict[str, Any]:
        return {
            "estimated_wait_minutes": estimated_wait_minutes,
            "estimated_call_time": estimated_call_time,
            "confidence_level": confidence_level,
            "customers_ahead": customers_ahead,
            "active_counters": active_counters,
            "prediction_method": prediction_method,
            "last_updated": (now or datetime.now(timezone.utc)).isoformat(),
        }
