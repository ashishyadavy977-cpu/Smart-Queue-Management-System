from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import re
import sqlite3

from flask import current_app, g


_MYSQL_INTERVAL = re.compile(
    r"CURRENT_TIMESTAMP\s*([+-])\s*INTERVAL\s+(%s|\d+)\s+(DAY|HOUR|MINUTE)",
    re.IGNORECASE,
)
_MYSQL_TIMESTAMPDIFF = re.compile(
    r"\bTIMESTAMPDIFF\s*\(\s*(SECOND|MINUTE|HOUR|DAY)\s*,\s*([^,()]+?)\s*,\s*([^()]+?)\s*\)",
    re.IGNORECASE,
)


def _sqlite_sql(statement):
    def replace_interval(match):
        operator, amount, unit = match.groups()
        sign = "+" if operator == "+" else "-"
        if amount == "%s":
            modifier = f"printf('{sign}%d {unit.lower()}s', ?)"
        else:
            modifier = f"'{sign}{amount} {unit.lower()}s'"
        return f"datetime('now', 'localtime', {modifier})"

    statement = _MYSQL_INTERVAL.sub(replace_interval, statement)

    def replace_timestampdiff(match):
        unit, start, end = match.groups()
        divisor = {"SECOND": 1, "MINUTE": 60, "HOUR": 3600, "DAY": 86400}[
            unit.upper()
        ]
        difference = (
            f"(CAST(strftime('%s', {end.strip()}) AS INTEGER) - "
            f"CAST(strftime('%s', {start.strip()}) AS INTEGER))"
        )
        return difference if divisor == 1 else f"CAST({difference} / {divisor} AS INTEGER)"

    statement = _MYSQL_TIMESTAMPDIFF.sub(replace_timestampdiff, statement)
    statement = re.sub(r"\bCURDATE\(\)", "date('now', 'localtime')", statement, flags=re.IGNORECASE)
    statement = re.sub(
        r"\bCURRENT_TIME\(\)",
        "time('now', 'localtime')",
        statement,
        flags=re.IGNORECASE,
    )
    statement = re.sub(r"\s+FOR\s+UPDATE\b", "", statement, flags=re.IGNORECASE)
    converted = []
    quote = None
    index = 0
    while index < len(statement):
        character = statement[index]
        if quote:
            converted.append(character)
            if character == quote:
                if index + 1 < len(statement) and statement[index + 1] == quote:
                    converted.append(quote)
                    index += 2
                    continue
                quote = None
        elif character in {"'", '"'}:
            quote = character
            converted.append(character)
        elif statement.startswith("%s", index):
            converted.append("?")
            index += 2
            continue
        else:
            converted.append(character)
        index += 1
    return "".join(converted)


def _split_sql_statements(sql):
    statements = []
    current = []
    inside_trigger = False

    for line in sql.splitlines():
        if not inside_trigger and re.match(r"\s*CREATE\s+TRIGGER\b", line, re.IGNORECASE):
            inside_trigger = True
        if inside_trigger:
            current.append(line)
            if re.match(r"\s*END\s*;\s*(?:--.*)?$", line, re.IGNORECASE):
                statement = "\n".join(current).strip()
                if statement:
                    statements.append(statement[:-1].rstrip())
                current = []
                inside_trigger = False
            continue

        parts = line.split(";")
        for index, part in enumerate(parts):
            current.append(part)
            if index < len(parts) - 1:
                statement = "\n".join(current).strip()
                if statement:
                    statements.append(statement)
                current = []

    statement = "\n".join(current).strip()
    if statement:
        statements.append(statement)
    return statements


class SQLiteCursor(sqlite3.Cursor):
    def execute(self, sql, parameters=()):
        return super().execute(_sqlite_sql(sql), parameters)

    def executemany(self, sql, parameters):
        return super().executemany(_sqlite_sql(sql), parameters)

class SQLiteRow(dict):
    def __init__(self, cursor, values):
        names = [column[0] for column in cursor.description]
        self._values = tuple(values)
        super().__init__(zip(names, self._values))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class SQLiteConnection(sqlite3.Connection):
    def cursor(self, dictionary=False, factory=None):
        return super().cursor(factory=factory or SQLiteCursor)

    def execute(self, sql, parameters=()):
        return self.cursor().execute(sql, parameters)

    def executemany(self, sql, parameters):
        return self.cursor().executemany(sql, parameters)

    def start_transaction(self):
        self.execute("BEGIN IMMEDIATE")

    def is_connected(self):
        return not getattr(self, "_closed", False)

    def close(self):
        self._closed = True
        super().close()


def get_db_connection():
    """Return one reusable SQLite connection for the current Flask context."""
    if "db_connection" not in g:
        database_path = Path(current_app.config["DATABASE_PATH"])
        database_path.parent.mkdir(parents=True, exist_ok=True)
        g.db_connection = open_database(database_path)
    return g.db_connection


def open_database(database_path):
    connection = sqlite3.connect(
        database_path,
        timeout=30,
        isolation_level=None,
        factory=SQLiteConnection,
    )
    connection.row_factory = SQLiteRow
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.create_function(
        "FIELD",
        -1,
        lambda value, *choices: choices.index(value) + 1 if value in choices else 0,
    )
    return connection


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


def initialize_database(connection=None):
    """Create the base application tables and apply pending migrations."""
    connection = connection or get_db_connection()
    schema_file = Path(__file__).resolve().parent / "database" / "smart_queue.sql"
    cursor = connection.cursor()
    try:
        for statement in schema_file.read_text(encoding="utf-8").split(";"):
            statement = statement.strip()
            if statement:
                cursor.execute(statement)
    finally:
        cursor.close()
    return run_pending_migrations(connection)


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
            "version TEXT NOT NULL PRIMARY KEY, "
            "name TEXT NOT NULL, "
            "checksum TEXT NOT NULL, "
            "applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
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
            "version TEXT NOT NULL PRIMARY KEY, "
            "name TEXT NOT NULL, "
            "checksum TEXT NOT NULL, "
            "applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        cursor.execute("SELECT version FROM schema_migrations")
        applied_versions = {row[0] for row in cursor.fetchall()}

        for migration_file in migration_files:
            version = migration_file.name[:3]
            if version in applied_versions:
                continue

            sql = migration_file.read_text(encoding="utf-8")
            checksum = sha256(sql.encode("utf-8")).hexdigest()
            connection.start_transaction()
            try:
                for statement in _split_sql_statements(sql):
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
