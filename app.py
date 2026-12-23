import getpass
import logging
import os
import secrets

import click
import mysql.connector
from flask import Flask, jsonify, redirect, session, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException

from config import Config
from database import close_db
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.counters import counters_bp
from routes.dashboard import dashboard_bp
from routes.appointments import appointments_bp
from routes.notifications import notifications_bp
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
    app.extensions["voice_settings"] = {
        "enabled": True,
        "language": "en-IN",
        "rate": 1.0,
        "volume": 1.0,
        "include_customer_name": False,
    }
    app.teardown_appcontext(close_db)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(services_bp)
    app.register_blueprint(counters_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tokens_bp)
    app.register_blueprint(queue_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(appointments_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(reports_bp)

    @app.get("/")
    def index():
        if session.get("user_id"):
            endpoint = "pages.admin_dashboard_page" if session.get("role") == "admin" else "pages.dashboard_page"
            return redirect(url_for(endpoint))
        return redirect(url_for("pages.login_page"))

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return jsonify(error="csrf_failed", message="A valid CSRF token is required."), 400

    @app.errorhandler(mysql.connector.Error)
    def handle_database_error(error):
        app.logger.exception("Database operation failed")
        messages = {
            1045: (
                "MySQL rejected the configured credentials. "
                "Check MYSQL_USER and MYSQL_PASSWORD in your local environment."
            ),
            1049: (
                "The configured MySQL database was not found. From the project "
                "directory, run `flask --app app initialize-database`, then restart "
                "the Flask server."
            ),
            1146: (
                "A required database table was not found. "
                "Import the project schema and apply the database migrations."
            ),
            2002: (
                "Could not connect to MySQL. Check that the database server is running "
                "and MYSQL_HOST and MYSQL_PORT are correct."
            ),
            2003: (
                "Could not connect to MySQL. Check that the database server is running "
                "and MYSQL_HOST and MYSQL_PORT are correct."
            ),
        }
        message = messages.get(
            getattr(error, "errno", None),
            "A database operation failed. Check the MySQL server logs.",
        )
        return jsonify(error="database_error", message=message), 500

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

    @app.cli.command("migrate-database")
    @click.option("--dry-run", is_flag=True, help="Show pending migrations without applying them.")
    def migrate_database(dry_run):
        """Apply pending additive MySQL migrations once."""
        from database import (
            get_pending_migrations,
            run_pending_migrations,
        )
        try:
            pending = get_pending_migrations()
        except mysql.connector.Error as error:
            raise click.ClickException(f"Could not connect to MySQL: {error}") from error
        if dry_run:
            if pending:
                click.echo("Pending migrations:")
                for version, name in pending:
                    click.echo(f"  {version} - {name}")
            else:
                click.echo("No pending migrations.")
            return
        if not pending:
            click.echo("No pending migrations to apply.")
            return
        try:
            applied = run_pending_migrations()
        except mysql.connector.Error as error:
            raise click.ClickException(f"Migration failed: {error}") from error
        click.echo(f"Migration tracking table is ready; {applied} migrations are recorded.")

    @app.cli.command("initialize-database")
    def initialize_database_command():
        """Create the configured database and apply the existing schema and migrations."""
        from database import initialize_database

        try:
            applied = initialize_database(app.config)
        except FileNotFoundError as error:
            raise click.ClickException(str(error)) from error
        except ValueError as error:
            raise click.ClickException(str(error)) from error
        except mysql.connector.Error as error:
            app.logger.exception("Database initialization failed")
            if error.errno == 1045:
                message = "MySQL rejected MYSQL_USER or MYSQL_PASSWORD."
            elif error.errno == 1044:
                message = "The MySQL account needs permission to create the configured database."
            elif error.errno == 1049:
                message = (
                    "The configured MySQL database is still unavailable after initialization; "
                    "verify MYSQL_DATABASE and CREATE DATABASE privileges."
                )
            else:
                message = f"Database initialization failed with MySQL error {error.errno}."
            raise click.ClickException(message) from error
        click.echo(
            f"Database '{app.config['MYSQL_DATABASE']}' is initialized; "
            f"{applied} migration versions are recorded."
        )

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


def _set_local_development_defaults():
    if not os.environ.get("SECRET_KEY"):
        os.environ["SECRET_KEY"] = secrets.token_hex(32)
        print("WARNING: using a temporary development secret; sessions reset when the server restarts.")

    defaults = {
        "MYSQL_HOST": "127.0.0.1",
        "MYSQL_PORT": "3306",
        "MYSQL_USER": "root",
        "MYSQL_DATABASE": "smart_queue_db",
    }
    missing_settings = [key for key in defaults if key not in os.environ]
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
    if not os.environ.get("MYSQL_PASSWORD"):
        os.environ["MYSQL_PASSWORD"] = getpass.getpass(
            f"MySQL password for {os.environ['MYSQL_USER']} (input is hidden; Enter if none): "
        )
    os.environ.setdefault("SESSION_COOKIE_SECURE", "0")
    if missing_settings:
        print(
            "WARNING: using local MySQL defaults. Set MYSQL_* environment variables "
            "if your database uses different connection details."
        )


if __name__ == "__main__":
    _set_local_development_defaults()
    for key in ("SECRET_KEY", "MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE"):
        setattr(Config, key, os.environ[key])
    Config.SESSION_COOKIE_SECURE = os.environ["SESSION_COOKIE_SECURE"].lower() in {
        "1",
        "true",
        "yes",
    }

app = create_app()
configure_logging(app)


if __name__ == "__main__":
    from database import initialize_database

    try:
        initialize_database(app.config)
    except mysql.connector.Error as error:
        app.logger.exception("Database initialization failed")
        raise SystemExit(
            f"Could not initialize MySQL (error {error.errno}); "
            "check database credentials and CREATE privileges."
        ) from error
    except (FileNotFoundError, ValueError) as error:
        app.logger.exception("Database initialization failed")
        raise SystemExit(str(error)) from error
    app.run(debug=app.config["DEBUG"])
