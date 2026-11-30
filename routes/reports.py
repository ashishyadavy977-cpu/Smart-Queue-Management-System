from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request, Response
import csv
from io import StringIO

from database import dict_cursor
from routes.common import auth_required, fail
from services.analytics_service import AnalyticsService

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


def _analytics_range():
    analytics = AnalyticsService()
    try:
        with dict_cursor() as cursor:
            cursor.execute("SELECT CURDATE() AS today")
            today = cursor.fetchone()["today"]
        start, end = analytics.resolve_range(
            request.args.get("period"),
            request.args.get("from_date"),
            request.args.get("to_date"),
            today,
        )
    except ValueError as error:
        return None, None, fail(str(error))
    return analytics, (start, end), None


@reports_bp.get("/advanced")
@auth_required(admin=True)
def advanced_analytics():
    analytics, date_range, error = _analytics_range()
    if error:
        return error
    start, end = date_range
    service_id = None
    if request.args.get("service_id"):
        try:
            service_id = int(request.args.get("service_id"))
            if service_id < 1:
                raise ValueError
        except (TypeError, ValueError):
            return fail("service_id must be a positive integer.")
    status = request.args.get("status")
    if status:
        token_statuses = {"waiting", "serving", "completed", "skipped", "cancelled"}
        if status not in token_statuses:
            return fail("status is not supported.")

    dashboard = analytics.dashboard(start, end, service_id)
    daily = analytics.daily_trend(start, end, service_id)
    peak = analytics.peak_hours(start, end, service_id)
    services = analytics.service_ranking(start, end)
    appointments = analytics.appointment_trend(
        start,
        end,
        service_id,
        request.args.get("appointment_status"),
    )
    return jsonify(
        from_date=start,
        to_date=end,
        dashboard=dashboard,
        daily=daily,
        peak_hours=peak,
        services=services,
        appointments=appointments,
    )


@reports_bp.get("/customer")
@auth_required()
def customer_analytics():
    from flask import g

    data = AnalyticsService().customer_analytics(g.current_user["user_id"])
    return jsonify(data)


@reports_bp.get("/export/csv")
@auth_required(admin=True)
def export_csv():
    analytics, date_range, error = _analytics_range()
    if error:
        return error
    start, end = date_range
    service_id = None
    if request.args.get("service_id"):
        try:
            service_id = int(request.args.get("service_id"))
        except (TypeError, ValueError):
            return fail("service_id must be a positive integer.")

    dashboard = analytics.dashboard(start, end, service_id)
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Queuewise Analytics", start.isoformat(), end.isoformat()])
    writer.writerow(["Metric", "Value"])
    for key, value in dashboard.items():
        writer.writerow([key, value])
    response = Response(buffer.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = (
        f'attachment; filename="analytics-{start.isoformat()}-{end.isoformat()}.csv"'
    )
    return response


@reports_bp.get("/export/excel")
@auth_required(admin=True)
def export_excel():
    analytics, date_range, error = _analytics_range()
    if error:
        return error
    start, end = date_range
    dashboard = analytics.dashboard(
        start,
        end,
        int(request.args["service_id"])
        if request.args.get("service_id")
        else None,
    )
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Queuewise Analytics", start.isoformat(), end.isoformat()])
    writer.writerow(["Metric", "Value"])
    for key, value in dashboard.items():
        writer.writerow([key, value])
    response = Response(
        "\ufeff" + buffer.getvalue(),
        mimetype="application/vnd.ms-excel",
    )
    response.headers["Content-Disposition"] = (
        f'attachment; filename="analytics-{start.isoformat()}-{end.isoformat()}.xls"'
    )
    return response


@reports_bp.get("/export/pdf")
@auth_required(admin=True)
def export_pdf():
    analytics, date_range, error = _analytics_range()
    if error:
        return error
    start, end = date_range
    dashboard = analytics.dashboard(
        start,
        end,
        int(request.args["service_id"])
        if request.args.get("service_id")
        else None,
    )
    rows = "".join(
        f"<tr><td>{key}</td><td>{value if value is not None else ''}</td></tr>"
        for key, value in dashboard.items()
    )
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Queuewise Analytics</title>"
        "<style>body{font-family:Arial,sans-serif}table{border-collapse:collapse}"
        "td,th{border:1px solid #ccc;padding:8px}</style></head><body>"
        "<h1>Queuewise Analytics Report</h1>"
        f"<p>Generated: {datetime.utcnow().isoformat()}Z</p>"
        f"<p>Range: {start.isoformat()} to {end.isoformat()}</p>"
        f"<table><thead><tr><th>Metric</th><th>Value</th></tr></thead><tbody>{rows}</tbody></table>"
        "<script>window.print()</script></body></html>"
    )
    response = Response(html, mimetype="text/html")
    response.headers["Content-Disposition"] = "inline"
    return response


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
