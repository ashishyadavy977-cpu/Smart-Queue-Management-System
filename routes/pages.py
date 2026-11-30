from functools import wraps

from flask import Blueprint, redirect, render_template, session, url_for

from routes.common import load_user, parse_positive_int

pages_bp = Blueprint("pages", __name__)


def user_page(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("pages.login_page"))
        return view(*args, **kwargs)

    return wrapped


def admin_page(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id, error = parse_positive_int(session.get("user_id"), "user_id")
        if error:
            session.clear()
            return redirect(url_for("pages.admin_login_page"))

        user = load_user(user_id)
        if user is None or not user["is_active"]:
            session.clear()
            return redirect(url_for("pages.admin_login_page"))
        if user["admin_role"] is None:
            return render_template("errors/forbidden.html"), 403
        return view(user, *args, **kwargs)

    return wrapped


@pages_bp.get("/register")
def register_page():
    if session.get("user_id"):
        return redirect(url_for("pages.dashboard_page"))
    return render_template("auth/register.html", page="register")


@pages_bp.get("/login")
def login_page():
    if session.get("user_id"):
        return redirect(url_for("pages.dashboard_page"))
    return render_template("auth/login.html", page="login")


@pages_bp.get("/admin/login")
def admin_login_page():
    user_id, error = parse_positive_int(session.get("user_id"), "user_id")
    if not error:
        user = load_user(user_id)
        if user and user["is_active"] and user["admin_role"]:
            return redirect(url_for("pages.admin_dashboard_page"))
    return render_template("auth/admin_login.html", page="admin-login")


@pages_bp.get("/admin")
def admin_dashboard_page():
    user_id, error = parse_positive_int(session.get("user_id"), "user_id")
    if error:
        session.clear()
        return redirect(url_for("pages.admin_login_page"))

    user = load_user(user_id)
    if user is None or not user["is_active"]:
        session.clear()
        return redirect(url_for("pages.admin_login_page"))
    if user["admin_role"] is None:
        return render_template("errors/forbidden.html"), 403
    return render_template(
        "admin/dashboard.html",
        page="admin-dashboard",
        admin_name=user["full_name"],
    )


@pages_bp.get("/dashboard")
@user_page
def dashboard_page():
    return render_template("dashboard.html", page="dashboard")


@pages_bp.get("/services")
@user_page
def services_page():
    return render_template("services.html", page="services")


@pages_bp.get("/book-token")
@user_page
def book_token_page():
    return render_template("book_token.html", page="book-token")


@pages_bp.get("/appointments")
@user_page
def appointments_page():
    return render_template("appointments.html", page="appointments")


@pages_bp.get("/history")
@user_page
def history_page():
    return render_template("token_history.html", page="history")


@pages_bp.get("/live-queue")
@user_page
def live_queue_page():
    return render_template("live_queue.html", page="live-queue")


@pages_bp.get("/live-display")
def public_live_display_page():
    return render_template("live_queue_display.html", page="live-display")


@pages_bp.get("/operator")
@admin_page
def counter_operator_page(user):
    return render_template(
        "admin/counter_operator.html",
        page="counter-operator",
        admin_name=user["full_name"],
    )


@pages_bp.get("/verify-token")
@admin_page
def token_verification_page(user):
    return render_template(
        "admin/token_verification.html",
        page="token-verification",
        admin_name=user["full_name"],
    )


@pages_bp.get("/service-info")
def service_information_page():
    return render_template("service_information.html", page="service-info")


@pages_bp.get("/help")
def help_support_page():
    return render_template("help_support.html", page="help")


@pages_bp.get("/about")
def about_system_page():
    return render_template("about_system.html", page="about")


@pages_bp.get("/admin/analytics")
@admin_page
def admin_analytics_page(user):
    return render_template(
        "admin/analytics.html",
        page="admin-analytics",
        admin_name=user["full_name"],
    )
