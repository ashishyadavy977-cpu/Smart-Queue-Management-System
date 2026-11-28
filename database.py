from contextlib import contextmanager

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
