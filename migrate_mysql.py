from datetime import date, datetime, time, timedelta
import os
from pathlib import Path
import tempfile


_TABLE_ORDER = (
    "users",
    "services",
    "admins",
    "counters",
    "appointment_time_slots",
    "appointments",
    "tokens",
    "queue_history",
    "notification_preferences",
    "notification_outbox",
    "notification_logs",
    "feedback",
    "qr_digital_passes",
    "qr_verification_logs",
    "qr_check_ins",
)


def _sqlite_value(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, timedelta):
        total_seconds = int(value.total_seconds())
        sign = "-" if total_seconds < 0 else ""
        hours, remainder = divmod(abs(total_seconds), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{sign}{hours:02}:{minutes:02}:{seconds:02}"
    return value


def copy_mysql_data(source_connection, sqlite_connection):
    """Copy known application tables from MySQL into an initialized SQLite database."""
    source_cursor = source_connection.cursor(dictionary=True)
    target_cursor = sqlite_connection.cursor()
    try:
        source_cursor.execute("SHOW TABLES")
        source_tables = {next(iter(row.values())) for row in source_cursor.fetchall()}

        sqlite_connection.start_transaction()
        target_cursor.execute("DELETE FROM admins")
        target_cursor.execute(
            "DELETE FROM users WHERE email = 'queue-admin@example.test'"
        )
        target_cursor.execute(
            "DELETE FROM services WHERE service_code IN ('GEN', 'STU', 'FEE')"
        )

        copied_counts = {}
        for table in _TABLE_ORDER:
            if table not in source_tables:
                continue

            source_cursor.execute(f"SELECT * FROM `{table}`")
            source_columns = [column[0] for column in source_cursor.description]
            target_cursor.execute(f'PRAGMA table_xinfo("{table}")')
            target_columns = {
                row["name"]
                for row in target_cursor.fetchall()
                if row["hidden"] == 0
            }
            columns = [column for column in source_columns if column in target_columns]
            if not columns:
                continue

            quoted_columns = ", ".join(f'"{column}"' for column in columns)
            placeholders = ", ".join("?" for _ in columns)
            insert_sql = (
                f'INSERT INTO "{table}" ({quoted_columns}) '
                f"VALUES ({placeholders})"
            )
            row_count = 0
            while source_rows := source_cursor.fetchmany(1000):
                target_cursor.executemany(
                    insert_sql,
                    (
                        tuple(_sqlite_value(row[column]) for column in columns)
                        for row in source_rows
                    ),
                )
                row_count += len(source_rows)
            copied_counts[table] = row_count

        violations = sqlite_connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(f"SQLite foreign-key check failed: {violations[:5]}")
        sqlite_connection.commit()
        return copied_counts
    except Exception:
        sqlite_connection.rollback()
        raise
    finally:
        source_cursor.close()
        target_cursor.close()


def migrate_mysql_to_sqlite(mysql_config, sqlite_path):
    """Build and atomically publish a new SQLite file from a MySQL source."""
    import mysql.connector

    from database import initialize_database, open_database

    target_path = Path(sqlite_path)
    if str(target_path) == ":memory:":
        raise ValueError("A persistent DATABASE_PATH is required for data migration.")
    if target_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing SQLite database: {target_path}"
        )
    target_path.parent.mkdir(parents=True, exist_ok=True)

    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target_path.name}.import-",
        suffix=".tmp",
        dir=target_path.parent,
    )
    os.close(file_descriptor)

    source_connection = None
    sqlite_connection = None
    try:
        sqlite_connection = open_database(temporary_name)
        initialize_database(sqlite_connection)
        source_connection = mysql.connector.connect(**mysql_config, autocommit=True)
        copied_counts = copy_mysql_data(source_connection, sqlite_connection)
        initialize_database(sqlite_connection)
        integrity = sqlite_connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        sqlite_connection.close()
        sqlite_connection = None
        os.replace(temporary_name, target_path)
        return copied_counts
    finally:
        if source_connection is not None:
            source_connection.close()
        if sqlite_connection is not None:
            sqlite_connection.close()
        if os.path.exists(temporary_name):
            os.remove(temporary_name)
