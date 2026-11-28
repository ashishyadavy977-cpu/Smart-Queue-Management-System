import logging
import os

import click
import mysql.connector
from flask import Flask, jsonify
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException

from config import Config
from database import close_db
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.counters import counters_bp
from routes.dashboard import dashboard_bp
from routes.queue import queue_bp
from routes.pages import pages_bp
from routes.reports import reports_bp
from routes.services import services_bp
from routes.tokens import tokens_bp

csrf = CSRFProtect()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    _validate_config(app)

    csrf.init_app(app)
    app.teardown_appcontext(close_db)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(services_bp)
    app.register_blueprint(counters_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tokens_bp)
    app.register_blueprint(queue_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(reports_bp)

    @app.get("/")
    def index():
        return jsonify(
            message="Smart Queue Management System API",
            status="running",
        )

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return jsonify(error="csrf_failed", message="A valid CSRF token is required."), 400

    @app.errorhandler(mysql.connector.Error)
    def handle_database_error(error):
        app.logger.exception("Database operation failed")
        return jsonify(error="database_error", message="A database operation failed."), 500

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify(error=error.name.lower().replace(" ", "_"), message=error.description), error.code

    @app.cli.command("create-admin")
    def create_admin():
        """Create a super-admin account or provision the disabled SQL seed."""
        from database import transaction
        from werkzeug.security import generate_password_hash

        from routes.common import is_valid_email, validate_password

        email = click.prompt("Administrator email").strip().lower()
        if not is_valid_email(email):
            raise click.ClickException("Enter a valid email address.")

        full_name = click.prompt("Administrator full name").strip()
        if not full_name or len(full_name) > 120:
            raise click.ClickException("Name must contain 1 to 120 characters.")

        password = click.getpass("Administrator password")
        confirmation = click.getpass("Confirm password")
        if password != confirmation:
            raise click.ClickException("Passwords do not match.")
        password_error = validate_password(password)
        if password_error:
            raise click.ClickException(password_error)

        password_hash = generate_password_hash(password)
        with transaction() as connection:
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT user_id, is_active, password_hash "
                    "FROM users WHERE email = %s FOR UPDATE",
                    (email,),
                )
                user = cursor.fetchone()
                if user:
                    cursor.execute(
                        "SELECT admin_id FROM admins WHERE user_id = %s",
                        (user["user_id"],),
                    )
                    if cursor.fetchone():
                        raise click.ClickException("That account is already an administrator.")
                    if user["is_active"] or user["password_hash"] is not None:
                        raise click.ClickException(
                            "Refusing to promote an existing user account. "
                            "Choose a new email or provision the disabled seed account."
                        )
                    cursor.execute(
                        "UPDATE users SET full_name = %s, password_hash = %s, "
                        "is_active = TRUE WHERE user_id = %s",
                        (full_name, password_hash, user["user_id"]),
                    )
                    user_id = user["user_id"]
                else:
                    cursor.execute(
                        "INSERT INTO users (full_name, email, password_hash, is_active) "
                        "VALUES (%s, %s, %s, TRUE)",
                        (full_name, email, password_hash),
                    )
                    user_id = cursor.lastrowid
                cursor.execute(
                    "INSERT INTO admins (user_id, role) VALUES (%s, 'super_admin')",
                    (user_id,),
                )
            finally:
                cursor.close()

        click.echo("Administrator account created.")

    return app


def _validate_config(app):
    secret_key = app.config.get("SECRET_KEY")
    if not isinstance(secret_key, str) or len(secret_key) < 32:
        raise RuntimeError("Set SECRET_KEY to a randomly generated value of at least 32 characters.")

    required = ("MYSQL_HOST", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE")
    missing = [key for key in required if app.config.get(key) is None]
    if missing:
        raise RuntimeError(f"Missing required environment configuration: {', '.join(missing)}")

    try:
        app.config["MYSQL_PORT"] = int(app.config["MYSQL_PORT"])
    except (TypeError, ValueError) as error:
        raise RuntimeError("MYSQL_PORT must be an integer.") from error


def configure_logging(app):
    if not app.debug and not app.testing:
        logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))


app = create_app()
configure_logging(app)


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
