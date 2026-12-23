from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import mysql.connector
from flask import current_app, g


def get_db_connection():
    """Return one reusable MySQL connection for the current Flask context."""
    if "db_connection" not in g:
        g.db_connection = mysql.connector.connect(
            host=current_app.config["MYSQL_HOST"],
            port=current_app.config["MYSQL_PORT"],
            user=current_app.config["MYSQL_USER"],
            password=current_app.config["MYSQL_PASSWORD"],
            database=current_app.config["MYSQL_DATABASE"],
            autocommit=True,
        )
    return g.db_connection


def close_db(error=None):
    connection = g.pop("db_connection", None)
    if connection is not None and connection.is_connected():
        if connection.in_transaction:
            connection.rollback()
        connection.close()


@contextmanager
def dict_cursor(connection=None):
    cursor = (connection or get_db_connection()).cursor(dictionary=True)
    try:
        yield cursor
    finally:
        cursor.close()


@contextmanager
def transaction():
    connection = get_db_connection()
    connection.start_transaction()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def get_pending_migrations(connection=None):
    """Return (version, filename) pairs not yet recorded as applied."""
    connection = connection or get_db_connection()
    migrations_dir = Path(__file__).resolve().parent / "database" / "migrations"
    migration_files = sorted(
        migrations_dir.glob("[0-9][0-9][0-9]_*.sql"),
        key=lambda path: path.name,
    )

    cursor = connection.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version VARCHAR(20) NOT NULL, "
            "name VARCHAR(255) NOT NULL, "
            "checksum CHAR(64) NOT NULL, "
            "applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (version)) ENGINE=InnoDB"
        )
        cursor.execute("SELECT version FROM schema_migrations")
        applied = {row[0] for row in cursor.fetchall()}
    finally:
        cursor.close()

    return [
        (migration_file.name[:3], migration_file.name)
        for migration_file in migration_files
        if migration_file.name[:3] not in applied
    ]




def run_pending_migrations(connection=None):
    """Apply numbered SQL migrations once and record each successful version."""
    connection = connection or get_db_connection()
    migrations_dir = Path(__file__).resolve().parent / "database" / "migrations"
    migration_files = sorted(
        migrations_dir.glob("[0-9][0-9][0-9]_*.sql"),
        key=lambda path: path.name,
    )

    cursor = connection.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version VARCHAR(20) NOT NULL, "
            "name VARCHAR(255) NOT NULL, "
            "checksum CHAR(64) NOT NULL, "
            "applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (version)) ENGINE=InnoDB"
        )
        applied_versions = set()
        cursor.execute("SELECT version FROM schema_migrations")
        for row in cursor.fetchall():
            applied_versions.add(row[0])

        for migration_file in migration_files:
            version = migration_file.name[:3]
            if version in applied_versions:
                continue

            sql = migration_file.read_text(encoding="utf-8")
            checksum = sha256(sql.encode("utf-8")).hexdigest()
            connection.start_transaction()
            try:
                statements = sql.split(";")
                for statement in statements:
                    statement = statement.strip()
                    if statement:
                        cursor.execute(statement)
                cursor.execute(
                    "INSERT INTO schema_migrations "
                    "(version, name, checksum) VALUES (%s, %s, %s)",
                    (version, migration_file.name, checksum),
                )
                connection.commit()
                applied_versions.add(version)
            except Exception:
                connection.rollback()
                raise
    finally:
        cursor.close()
    return len(applied_versions)


def initialize_database(config):
    """Create the configured database, apply the existing schema, and run migrations."""
    database_name = config["MYSQL_DATABASE"]
    if (
        not isinstance(database_name, str)
        or not database_name.strip()
        or len(database_name) > 64
        or "\x00" in database_name
    ):
        raise ValueError("MYSQL_DATABASE must be a valid MySQL database name.")

    schema_path = Path(__file__).resolve().parent / "database" / "smart_queue.sql"
    if not schema_path.is_file():
        raise FileNotFoundError(f"Project schema file not found: {schema_path}")
    schema_sql = schema_path.read_text(encoding="utf-8")

    connection_options = {
        "host": config["MYSQL_HOST"],
        "port": config["MYSQL_PORT"],
        "user": config["MYSQL_USER"],
        "password": config["MYSQL_PASSWORD"],
        "autocommit": True,
    }
    quoted_database_name = f"`{database_name.replace('`', '``')}`"

    server_connection = mysql.connector.connect(**connection_options)
    try:
        cursor = server_connection.cursor()
        try:
            cursor.execute(
                "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA "
                "WHERE SCHEMA_NAME = %s",
                (database_name,),
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS {quoted_database_name} "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
        finally:
            cursor.close()
    finally:
        server_connection.close()

    database_connection = mysql.connector.connect(
        **connection_options,
        database=database_name,
    )
    try:
        cursor = database_connection.cursor()
        try:
            for statement in schema_sql.split(";"):
                statement = statement.strip()
                if not statement:
                    continue
                keywords = statement.split(None, 2)
                if keywords[0].upper() == "USE":
                    continue
                if (
                    len(keywords) > 1
                    and keywords[0].upper() == "CREATE"
                    and keywords[1].upper() == "DATABASE"
                ):
                    continue
                cursor.execute(statement)
        finally:
            cursor.close()
        return run_pending_migrations(database_connection)
    finally:
        database_connection.close()
