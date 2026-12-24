from datetime import date, datetime, time
import os
import tempfile
import unittest

from database import initialize_database, open_database
from migrate_mysql import copy_mysql_data


class FakeMySQLCursor:
    def __init__(self, tables):
        self.tables = tables
        self.rows = []
        self.description = None
        self.selected_table = None

    def execute(self, query):
        if query == "SHOW TABLES":
            self.rows = [{"Tables_in_legacy": name} for name in self.tables]
            return

        self.selected_table = query.removeprefix("SELECT * FROM `").removesuffix("`")
        self.rows = self.tables[self.selected_table]
        columns = list(self.rows[0])
        self.description = [(column,) for column in columns]

    def fetchall(self):
        return self.rows

    def fetchmany(self, size):
        result, self.rows = self.rows[:size], self.rows[size:]
        return result

    def close(self):
        pass


class FakeMySQLConnection:
    def __init__(self, tables):
        self.fake_cursor = FakeMySQLCursor(tables)

    def cursor(self, dictionary=False):
        return self.fake_cursor


class MySQLToSQLiteCopyTests(unittest.TestCase):
    def test_sqlite_adapter_handles_queue_queries_and_updated_at(self):
        with tempfile.TemporaryDirectory() as folder:
            target = open_database(os.path.join(folder, "schema.sqlite3"))
            try:
                initialize_database(target)
                result = target.execute(
                    "SELECT CURDATE() AS today, "
                    "FIELD(%s, 'emergency', 'senior', 'normal') AS priority, "
                    "CURRENT_TIMESTAMP - INTERVAL %s DAY AS cutoff "
                    "FROM services WHERE service_id = %s FOR UPDATE",
                    ("senior", 30, 1),
                ).fetchone()
                self.assertEqual(result["priority"], 2)
                self.assertTrue(result["today"])
                self.assertTrue(result["cutoff"])
                duration = target.execute(
                    "SELECT TIMESTAMPDIFF(MINUTE, "
                    "'2026-12-24 10:00:00', '2026-12-24 10:07:45') AS minutes"
                ).fetchone()["minutes"]
                self.assertEqual(duration, 7)

                target.execute(
                    "UPDATE services SET updated_at = '2000-01-01 00:00:00' "
                    "WHERE service_id = 1"
                )
                target.execute(
                    "UPDATE services SET name = name WHERE service_id = 1"
                )
                updated_at = target.execute(
                    "SELECT updated_at FROM services WHERE service_id = 1"
                ).fetchone()["updated_at"]
                self.assertNotEqual(updated_at, "2000-01-01 00:00:00")
            finally:
                target.close()

    def test_copy_preserves_related_records_and_converts_date_time_values(self):
        source_tables = {
            "users": [{
                "user_id": 91,
                "full_name": "Migrated Customer",
                "email": "migrated@example.test",
                "phone": None,
                "password_hash": "hash",
                "is_active": 1,
                "created_at": datetime(2026, 12, 1, 10, 30),
                "updated_at": datetime(2026, 12, 1, 10, 30),
                "last_login_at": None,
            }],
            "services": [{
                "service_id": 77,
                "service_code": "MIG",
                "name": "Migrated Service",
                "description": None,
                "is_active": 1,
                "created_at": datetime(2026, 12, 1, 10, 30),
                "updated_at": datetime(2026, 12, 1, 10, 30),
            }],
            "appointment_time_slots": [{
                "slot_id": 12,
                "service_id": 77,
                "appointment_date": date(2027, 1, 5),
                "start_time": time(9, 15),
                "end_time": time(9, 45),
                "capacity": 4,
                "is_active": 1,
                "created_at": datetime(2026, 12, 1, 10, 30),
            }],
            "appointments": [{
                "appointment_id": 33,
                "user_id": 91,
                "service_id": 77,
                "slot_id": 12,
                "booking_reference": "MIGRATED-33",
                "status": "booked",
                "created_at": datetime(2026, 12, 1, 10, 30),
                "updated_at": datetime(2026, 12, 1, 10, 30),
                "active_booking_key": "91:12",
            }],
        }
        source = FakeMySQLConnection(source_tables)

        with tempfile.TemporaryDirectory() as folder:
            target = open_database(os.path.join(folder, "migrated.sqlite3"))
            try:
                initialize_database(target)
                copied = copy_mysql_data(source, target)
                appointment = target.execute(
                    "SELECT appointment_date, start_time FROM appointment_time_slots "
                    "WHERE slot_id = 12"
                ).fetchone()
                self.assertEqual(copied["users"], 1)
                self.assertEqual(copied["appointments"], 1)
                self.assertEqual(appointment["appointment_date"], "2027-01-05")
                self.assertEqual(appointment["start_time"], "09:15:00")
                self.assertEqual(
                    target.execute(
                        "SELECT active_booking_key FROM appointments "
                        "WHERE appointment_id = 33"
                    ).fetchone()["active_booking_key"],
                    "91:12",
                )
            finally:
                target.close()


if __name__ == "__main__":
    unittest.main()
