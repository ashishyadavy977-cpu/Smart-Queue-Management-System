from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from database import dict_cursor
from routes.common import auth_required, fail

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")
MAX_REPORT_DAYS = 366


@reports_bp.get("")
@auth_required(admin=True)
def queue_report():
    with dict_cursor() as cursor:
        cursor.execute("SELECT CURDATE() AS today")
        today = cursor.fetchone()["today"]
    start_date, error = _parse_date(request.args.get("from_date"), "from_date")
    if error:
        return fail(error)
    end_date, error = _parse_date(request.args.get("to_date"), "to_date")
    if error:
        return fail(error)
    end_date = end_date or today
    start_date = start_date or (end_date - timedelta(days=29))
    if start_date > end_date:
        return fail("from_date must be on or before to_date.")
    if (end_date - start_date).days >= MAX_REPORT_DAYS:
        return fail(f"Report date range cannot exceed {MAX_REPORT_DAYS} days.")

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT s.service_id, s.service_code, s.name, COUNT(t.token_id) AS total, "
            "COALESCE(SUM(t.status = 'waiting'), 0) AS waiting, "
            "COALESCE(SUM(t.status = 'serving'), 0) AS serving, "
            "COALESCE(SUM(t.status = 'completed'), 0) AS completed, "
            "COALESCE(SUM(t.status = 'skipped'), 0) AS skipped, "
            "COALESCE(SUM(t.status = 'cancelled'), 0) AS cancelled, "
            "ROUND(AVG(TIMESTAMPDIFF(SECOND, t.created_at, t.called_at)) / 60, 2) "
            "AS average_wait_minutes, "
            "ROUND(AVG(TIMESTAMPDIFF(SECOND, t.called_at, t.completed_at)) / 60, 2) "
            "AS average_service_minutes "
            "FROM services AS s "
            "LEFT JOIN tokens AS t ON t.service_id = s.service_id "
            "AND t.token_date BETWEEN %s AND %s "
            "GROUP BY s.service_id, s.service_code, s.name "
            "ORDER BY s.name",
            (start_date, end_date),
        )
        services = cursor.fetchall()
    totals = {
        key: sum(service[key] for service in services)
        for key in ("total", "waiting", "serving", "completed", "skipped", "cancelled")
    }
    return jsonify(
        from_date=start_date,
        to_date=end_date,
        totals=totals,
        services=services,
    )


def _parse_date(value, field_name):
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, f"{field_name} must be a date in YYYY-MM-DD format."
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be a date in YYYY-MM-DD format."
    if parsed.isoformat() != value:
        return None, f"{field_name} must be a date in YYYY-MM-DD format."
    return parsed, None
