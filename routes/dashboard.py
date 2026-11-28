from flask import Blueprint, g, jsonify

from database import dict_cursor
from routes.common import auth_required

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


@dashboard_bp.get("/dashboard")
@auth_required()
def dashboard():
    if g.current_user["admin_role"]:
        with dict_cursor() as cursor:
            cursor.execute(
                "SELECT s.service_id, s.service_code, s.name, "
                "COALESCE(SUM(t.status = 'waiting'), 0) AS waiting, "
                "COALESCE(SUM(t.status = 'serving'), 0) AS serving, "
                "COALESCE(SUM(t.status = 'completed'), 0) AS completed "
                "FROM services AS s "
                "LEFT JOIN tokens AS t ON t.service_id = s.service_id "
                "AND t.token_date = CURDATE() "
                "WHERE s.is_active = TRUE "
                "GROUP BY s.service_id, s.service_code, s.name "
                "ORDER BY s.name"
            )
            services = cursor.fetchall()
        totals = {
            key: sum(service[key] for service in services)
            for key in ("waiting", "serving", "completed")
        }
        return jsonify(
            scope="admin",
            user={
                "user_id": g.current_user["user_id"],
                "full_name": g.current_user["full_name"],
                "email": g.current_user["email"],
            },
            totals=totals,
            services=services,
        )

    with dict_cursor() as cursor:
        cursor.execute(
            "SELECT status, COUNT(*) AS count FROM tokens "
            "WHERE user_id = %s AND token_date = CURDATE() GROUP BY status",
            (g.current_user["user_id"],),
        )
        rows = cursor.fetchall()
    counts = {status: 0 for status in ("waiting", "serving", "completed", "skipped", "cancelled")}
    counts.update({row["status"]: row["count"] for row in rows})
    return jsonify(
        scope="user",
        user={
            "user_id": g.current_user["user_id"],
            "full_name": g.current_user["full_name"],
            "email": g.current_user["email"],
        },
        counts=counts,
    )
