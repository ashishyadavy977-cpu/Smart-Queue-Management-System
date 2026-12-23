import os
import secrets
import unittest
from contextlib import nullcontext
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from mysql.connector import Error, IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

os.environ.update(
    {
        "SECRET_KEY": secrets.token_hex(32),
        "MYSQL_HOST": "127.0.0.1",
        "MYSQL_PORT": "3306",
        "MYSQL_USER": "test",
        "MYSQL_PASSWORD": "",
        "MYSQL_DATABASE": "smart_queue_db",
    }
)

from app import _set_local_development_defaults, create_app
from routes.common import is_valid_email, parse_positive_int, validate_password
from routes.token_verification import (
    make_token_verification_reference,
    resolve_token_verification_reference,
)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": secrets.token_hex(32),
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.client = self.app.test_client()

    def test_health_and_csrf_endpoint(self):
        self.assertEqual(self.client.get("/health").get_json(), {"status": "ok"})
        response = self.client.get("/api/auth/csrf")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["csrf_token"])

    def test_root_redirects_to_the_browser_interface(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")

        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["role"] = "user"
        response = self.client.get("/")
        self.assertEqual(response.headers["Location"], "/dashboard")

        with self.client.session_transaction() as session:
            session["role"] = "admin"
        response = self.client.get("/")
        self.assertEqual(response.headers["Location"], "/admin")

    def test_direct_development_defaults_fill_missing_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("builtins.print"), patch(
                "app.getpass.getpass",
                return_value="local-test-password",
            ):
                _set_local_development_defaults()
            self.assertGreaterEqual(len(os.environ["SECRET_KEY"]), 32)
            self.assertEqual(os.environ["MYSQL_HOST"], "127.0.0.1")
            self.assertEqual(os.environ["MYSQL_PORT"], "3306")
            self.assertEqual(os.environ["MYSQL_USER"], "root")
            self.assertEqual(os.environ["MYSQL_PASSWORD"], "local-test-password")
            self.assertEqual(os.environ["MYSQL_DATABASE"], "smart_queue_db")
            self.assertEqual(os.environ["SESSION_COOKIE_SECURE"], "0")

    def test_database_initializer_uses_configured_name_and_existing_schema(self):
        from database import initialize_database

        server_connection = MagicMock()
        server_cursor = MagicMock()
        server_cursor.fetchone.return_value = None
        server_connection.cursor.return_value = server_cursor
        database_connection = MagicMock()
        schema_cursor = MagicMock()
        database_connection.cursor.return_value = schema_cursor
        config = {
            "MYSQL_HOST": "127.0.0.1",
            "MYSQL_PORT": 3306,
            "MYSQL_USER": "test",
            "MYSQL_PASSWORD": "local-test-password",
            "MYSQL_DATABASE": "configured_queue_db",
        }

        with (
            patch(
                "database.mysql.connector.connect",
                side_effect=[server_connection, database_connection],
            ) as connect,
            patch("database.run_pending_migrations", return_value=8) as migrate,
        ):
            migration_count = initialize_database(config)

        self.assertNotIn("database", connect.call_args_list[0].kwargs)
        self.assertEqual(
            connect.call_args_list[1].kwargs["database"],
            "configured_queue_db",
        )
        self.assertIn(
            "CREATE DATABASE IF NOT EXISTS `configured_queue_db`",
            server_cursor.execute.call_args_list[1].args[0],
        )
        schema_statements = [
            call.args[0] for call in schema_cursor.execute.call_args_list
        ]
        self.assertTrue(
            any("CREATE TABLE IF NOT EXISTS users" in statement for statement in schema_statements)
        )
        self.assertFalse(
            any(statement.lstrip().upper().startswith("DROP ") for statement in schema_statements)
        )
        self.assertFalse(
            any(statement.lstrip().upper().startswith("USE ") for statement in schema_statements)
        )
        migrate.assert_called_once_with(database_connection)
        self.assertEqual(migration_count, 8)
        server_connection.close.assert_called_once_with()
        database_connection.close.assert_called_once_with()

    def test_database_initializer_uses_configured_name_and_existing_schema(self):
        from database import initialize_database

        server_connection = MagicMock()
        server_cursor = MagicMock()
        server_cursor.fetchone.return_value = None
        server_connection.cursor.return_value = server_cursor
        database_connection = MagicMock()
        schema_cursor = MagicMock()
        database_connection.cursor.return_value = schema_cursor
        config = {
            "MYSQL_HOST": "127.0.0.1",
            "MYSQL_PORT": 3306,
            "MYSQL_USER": "test",
            "MYSQL_PASSWORD": "local-test-password",
            "MYSQL_DATABASE": "configured_queue_db",
        }

        with (
            patch(
                "database.mysql.connector.connect",
                side_effect=[server_connection, database_connection],
            ) as connect,
            patch("database.run_pending_migrations", return_value=8) as migrate,
        ):
            migration_count = initialize_database(config)

        self.assertNotIn("database", connect.call_args_list[0].kwargs)
        self.assertEqual(
            connect.call_args_list[1].kwargs["database"],
            "configured_queue_db",
        )
        self.assertIn(
            "CREATE DATABASE IF NOT EXISTS `configured_queue_db`",
            server_cursor.execute.call_args_list[1].args[0],
        )
        schema_statements = [
            call.args[0] for call in schema_cursor.execute.call_args_list
        ]
        self.assertTrue(
            any("CREATE TABLE IF NOT EXISTS users" in statement for statement in schema_statements)
        )
        self.assertFalse(
            any(statement.lstrip().upper().startswith("DROP ") for statement in schema_statements)
        )
        self.assertFalse(
            any(statement.lstrip().upper().startswith("USE ") for statement in schema_statements)
        )
        migrate.assert_called_once_with(database_connection)
        self.assertEqual(migration_count, 8)
        server_connection.close.assert_called_once_with()
        database_connection.close.assert_called_once_with()

    def test_database_initializer_reports_unknown_database_clearly(self):
        database_error = Error(errno=1049, msg="Unknown database")
        with (
            self.assertLogs("app", level="ERROR"),
            patch("database.initialize_database", side_effect=database_error),
        ):
            result = self.app.test_cli_runner().invoke(
                args=["initialize-database"],
            )

        self.assertEqual(result.exit_code, 1)
        self.assertIn("configured MySQL database is still unavailable", result.output)
        self.assertNotIn("Unknown database", result.output)

    def test_state_change_without_csrf_is_rejected(self):
        response = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "test@example.test",
                "password": "a-long-test-password",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "csrf_failed")

    def test_registration_validation_runs_before_database_access(self):
        token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        response = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "test@example.test",
                "password": "short",
            },
            headers={"X-CSRFToken": token},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("6 characters", response.get_json()["message"])

    def test_database_credential_failure_has_actionable_message(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        database_error = Error(errno=1045, msg="Access denied")
        with self.assertLogs("app", level="ERROR"):
            with patch("routes.auth.transaction", side_effect=database_error):
                response = self.client.post(
                    "/api/auth/register",
                    json={
                        "full_name": "Test User",
                        "email": "test@example.test",
                        "password": "abc123",
                    },
                    headers={"X-CSRFToken": csrf_token},
                )

        self.assertEqual(response.status_code, 500)
        self.assertIn("MYSQL_USER and MYSQL_PASSWORD", response.get_json()["message"])

    def test_unknown_database_error_points_to_initializer(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        database_error = Error(errno=1049, msg="Unknown database")
        with self.assertLogs("app", level="ERROR"):
            with patch("routes.auth.transaction", side_effect=database_error):
                response = self.client.post(
                    "/api/auth/register",
                    json={
                        "full_name": "Test User",
                        "email": "test@example.test",
                        "password": "abc123",
                    },
                    headers={"X-CSRFToken": csrf_token},
                )

        self.assertEqual(response.status_code, 500)
        self.assertIn(
            "flask --app app initialize-database",
            response.get_json()["message"],
        )

    def test_dashboard_requires_authentication(self):
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 401)

    def test_admin_api_requires_authentication_and_admin_role(self):
        response = self.client.get("/api/admin/summary")
        self.assertEqual(response.status_code, 401)

        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["role"] = "user"
        with patch(
            "routes.common.load_user",
            return_value={
                "user_id": 1,
                "is_active": 1,
                "admin_role": None,
            },
        ):
            response = self.client.get("/api/admin/summary")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["error"], "forbidden")

    def test_invalid_export_service_filter_is_rejected_before_database_access(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.reports._analytics_range") as analytics_range,
        ):
            response = self.client.get("/api/reports/export/excel?service_id=invalid")

        self.assertEqual(response.status_code, 400)
        analytics_range.assert_not_called()

    def test_appointment_slot_update_rejects_malformed_time(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        with patch(
            "routes.common.load_user",
            return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
        ):
            response = self.client.patch(
                "/api/appointments/admin/slots/7",
                json={"start_time": "25:90"},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("HH:MM", response.get_json()["message"])

    def test_appointment_slot_update_rejects_overlapping_time(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {
                "service_id": 4,
                "appointment_date": date(2026, 12, 23),
                "start_time": timedelta(hours=9),
                "end_time": timedelta(hours=10),
            },
            {"slot_id": 8},
        ]
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.appointments.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.appointments.dict_cursor", return_value=cursor),
        ):
            response = self.client.patch(
                "/api/appointments/admin/slots/7",
                json={"start_time": "09:30"},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("overlaps", response.get_json()["message"])
        self.assertFalse(any("UPDATE appointment_time_slots" in call.args[0] for call in cursor.execute.call_args_list))

    def test_appointment_slot_capacity_cannot_drop_below_active_bookings(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {
                "service_id": 4,
                "appointment_date": date(2026, 12, 23),
                "start_time": timedelta(hours=9),
                "end_time": timedelta(hours=10),
            },
            {"count": 2},
        ]
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.appointments.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.appointments.dict_cursor", return_value=cursor),
        ):
            response = self.client.patch(
                "/api/appointments/admin/slots/7",
                json={"capacity": 1},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("active bookings", response.get_json()["message"])
        self.assertFalse(any("UPDATE appointment_time_slots" in call.args[0] for call in cursor.execute.call_args_list))

    def test_admin_summary_includes_skipped_tokens(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 2
            session["role"] = "admin"
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"total_users": 4},
            {
                "total_tokens_today": 7,
                "waiting_tokens": 1,
                "serving_tokens": 1,
                "completed_tokens": 3,
                "cancelled_tokens": 1,
                "skipped_tokens": 1,
            },
        ]
        cursor.fetchall.return_value = [
            {"service_id": 4, "service_code": "GEN", "name": "General Enquiry", "waiting": 1, "serving": 0, "completed": 2},
        ]
        with (
            patch(
                "routes.common.load_user",
                return_value={
                    "user_id": 2,
                    "is_active": 1,
                    "admin_role": "admin",
                },
            ),
            patch("routes.admin.dict_cursor", return_value=cursor),
        ):
            response = self.client.get("/api/admin/summary")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["skipped_tokens"], 1)
        self.assertEqual(response.get_json()["services"][0]["waiting"], 1)

    def test_admin_dashboard_requires_admin_role(self):
        self.assertEqual(self.client.get("/admin").status_code, 302)

        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["role"] = "user"
        with patch(
            "routes.pages.load_user",
            return_value={
                "user_id": 1,
                "full_name": "Test User",
                "is_active": 1,
                "admin_role": None,
            },
        ):
            response = self.client.get("/admin")
        self.assertEqual(response.status_code, 403)

    def test_live_token_status_includes_database_queue_summary(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["role"] = "user"
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {
                "token_id": 9,
                "service_id": 3,
                "service_name": "Student Services",
                "token_date": "2026-11-28",
                "token_number": 12,
                "priority_type": "normal",
                "status": "waiting",
                "created_at": "2026-11-28 09:00:00",
            },
            {"count": 4},
            {"token_number": 7, "priority_type": "emergency"},
            {"count": 2},
            {"average_seconds": 600},
            {"count": 2},
        ]
        cursor.fetchall.return_value = []
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 1, "is_active": 1, "admin_role": None},
            ),
            patch("routes.tokens.dict_cursor", return_value=cursor),
            patch(
                "routes.tokens.QueueService.get_queue_status",
                return_value={"queue_position": 3, "customers_ahead": 2},
            ),
            patch(
                "routes.tokens.WaitingTimeService.predict_for_token",
                return_value={
                    "estimated_wait_minutes": 10,
                    "confidence_level": "medium",
                    "customers_ahead": 2,
                    "active_counters": 2,
                    "prediction_method": "statistical_history",
                },
            ),
        ):
            response = self.client.get("/api/tokens/9/status")

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["waiting_total"], 4)
        self.assertEqual(data["next_waiting"], {"token_number": 7, "priority_type": "emergency"})

    def test_admin_login_page_and_admin_dashboard_render(self):
        self.assertEqual(self.client.get("/admin/login").status_code, 200)
        with self.client.session_transaction() as session:
            session["user_id"] = 2
            session["role"] = "admin"
        with patch(
            "routes.pages.load_user",
            return_value={
                "user_id": 2,
                "full_name": "Queue Admin",
                "is_active": 1,
                "admin_role": "admin",
            },
        ):
            response = self.client.get("/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Queue Admin", response.data)

    def test_user_panel_pages_render_for_the_expected_session_state(self):
        for path in ("/register", "/login"):
            self.assertEqual(self.client.get(path).status_code, 200)

        self.assertEqual(self.client.get("/dashboard").status_code, 302)
        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["role"] = "user"
        for path in (
            "/dashboard",
            "/services",
            "/book-token",
            "/appointments",
            "/history",
            "/live-queue",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_user_panel_assets_are_served(self):
        for path in ("/static/css/user-panel.css", "/static/js/user-panel.js"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            response.close()

    def test_validation_helpers_reject_malformed_values(self):
        self.assertFalse(is_valid_email("not-an-email"))
        self.assertIsNotNone(validate_password("short"))
        self.assertIsNone(validate_password("abc123"))
        self.assertEqual(parse_positive_int(2, "id"), (2, None))
        self.assertIsNotNone(parse_positive_int(2.5, "id")[1])
        self.assertIsNotNone(parse_positive_int(True, "id")[1])

    def test_token_verification_reference_is_signed_and_token_specific(self):
        with self.app.app_context():
            reference = make_token_verification_reference(42)
            self.assertEqual(resolve_token_verification_reference(reference), 42)
            self.assertNotEqual(reference, make_token_verification_reference(43))
            self.assertIsNone(resolve_token_verification_reference(reference + "x"))

    def test_owner_can_download_token_qr_png(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 1
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {
                "token_id": 42,
                "token_number": 16,
                "token_date": "2026-12-23",
                "created_at": "2026-11-28 09:00:00",
                "status": "waiting",
                "appointment_id": None,
                "user_id": 1,
                "service_name": "General Enquiry",
            },
            None,
            {"full_name": "Test User"},
        ]
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 1, "is_active": 1, "admin_role": None},
            ),
            patch(
                "services.digital_pass_service.transaction",
                side_effect=lambda: nullcontext(connection),
            ),
            patch(
                "services.digital_pass_service.dict_cursor",
                return_value=cursor,
            ),
        ):
            response = self.client.get("/api/tokens/42/qr")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(response.data[:8], b"\x89PNG\r\n\x1a\n")

    def test_admin_can_verify_signed_token_qr(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        with self.app.app_context():
            nonce = "test-qr-nonce"
            reference = make_token_verification_reference(42, nonce)

        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"pass_id": 1, "nonce": nonce},
            {
                "token_number": 16,
                "token_date": "2026-12-23",
                "is_expired": False,
                "status": "waiting",
                "priority_type": "normal",
                "service_name": "General Enquiry",
                "counter_name": None,
            },
            None,
        ]
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.dict_cursor", return_value=cursor),
        ):
            response = self.client.post(
                "/api/queue/verify",
                json={"verification_reference": reference},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["token"]["token_number"], 16)
        self.assertNotIn("user_email", data["token"])

    def test_admin_qr_verification_uses_database_business_date_for_expiry(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        nonce = "expired-test-qr-nonce"
        with self.app.app_context():
            reference = make_token_verification_reference(42, nonce)
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"pass_id": 1, "nonce": nonce},
            {
                "token_number": 16,
                "token_date": "2026-12-22",
                "is_expired": True,
                "status": "waiting",
                "priority_type": "normal",
                "service_name": "General Enquiry",
                "counter_name": None,
            },
            None,
        ]
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.dict_cursor", return_value=cursor),
        ):
            response = self.client.post(
                "/api/queue/verify",
                json={"verification_reference": reference},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["valid"])
        self.assertEqual(response.get_json()["result"], "expired")

    def test_public_queue_display_returns_only_operational_fields(self):
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchall.side_effect = [
            [{"service_id": 4, "service_code": "GEN", "name": "General Enquiry"}],
            [{"token_number": 3, "service_id": 4, "service_name": "General Enquiry", "counter_id": 2, "counter_name": "Desk 2"}],
            [{"token_number": 5, "service_id": 4, "service_name": "General Enquiry", "priority_type": "emergency"}],
        ]
        cursor.fetchone.return_value = {"waiting_total": 1}
        with patch("routes.queue.dict_cursor", return_value=cursor):
            response = self.client.get("/api/queue/display?service_id=4")

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["currently_serving"][0]["counter_name"], "Desk 2")
        self.assertEqual(data["next_tokens"][0]["priority_type"], "emergency")
        self.assertEqual(data["waiting_total"], 1)
        self.assertNotIn("user_email", data["currently_serving"][0])
        self.assertNotIn("user_id", data["next_tokens"][0])

    def test_admin_can_recall_only_a_serving_token(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.return_value = {"status": "serving", "counter_id": 6}
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.queue.dict_cursor", return_value=cursor),
        ):
            response = self.client.post(
                "/api/queue/tokens/33/recall",
                json={},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["recalled"])
        self.assertIn("Token recalled", cursor.execute.call_args_list[-1].args[0])

    def test_new_admin_pages_require_and_render_for_admins(self):
        for path in ("/operator", "/verify-token", "/admin/analytics"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)

        with self.client.session_transaction() as session:
            session["user_id"] = 2
        with patch(
            "routes.pages.load_user",
            return_value={
                "user_id": 2,
                "full_name": "Queue Admin",
                "is_active": 1,
                "admin_role": "admin",
            },
        ):
            for path in ("/operator", "/verify-token", "/admin/analytics"):
                with self.subTest(path=path, authenticated=True):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)

        for path in ("/live-display", "/service-info", "/help", "/about"):
            with self.subTest(path=path, public=True):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_waiting_token_can_be_skipped_and_requeued(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"status": "waiting", "counter_id": None},
            {"token_number": 27, "user_id": 8, "name": "General Enquiry"},
            {"status": "skipped", "counter_id": None},
            {"token_number": 27, "user_id": 8, "name": "General Enquiry"},
        ]
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.queue.dict_cursor", return_value=cursor),
            patch("routes.queue.NotificationDispatcher.enqueue_token_event"),
        ):
            skipped = self.client.patch(
                "/api/queue/tokens/27/status",
                json={"status": "skipped"},
                headers={"X-CSRFToken": csrf_token},
            )
            requeued = self.client.patch(
                "/api/queue/tokens/27/status",
                json={"status": "waiting"},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(skipped.status_code, 200)
        self.assertEqual(requeued.status_code, 200)
        self.assertEqual(skipped.get_json()["status"], "skipped")
        self.assertEqual(requeued.get_json()["status"], "waiting")

    def test_registration_hashes_password_and_creates_session(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.lastrowid = 31
        connection = MagicMock()
        with (
            patch("routes.auth.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.auth.dict_cursor", return_value=cursor),
        ):
            response = self.client.post(
                "/api/auth/register",
                json={
                    "full_name": "Test User",
                    "email": "TEST@example.test",
                    "password": "abc123",
                },
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["user"]["email"], "test@example.test")
        password_hash = cursor.execute.call_args.args[1][3]
        self.assertTrue(check_password_hash(password_hash, "abc123"))
        with self.client.session_transaction() as session:
            self.assertEqual(session["user_id"], 31)
            self.assertEqual(session["role"], "user")

    def test_user_login_and_admin_role_restriction(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        password_hash = generate_password_hash("long-test-password")
        regular_user = {
            "user_id": 9,
            "full_name": "Test User",
            "email": "user@example.test",
            "password_hash": password_hash,
            "is_active": True,
            "admin_role": None,
        }
        admin_user = {**regular_user, "user_id": 10, "admin_role": "admin"}
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [regular_user, regular_user, admin_user]
        with patch("routes.auth.dict_cursor", return_value=cursor):
            login = self.client.post(
                "/api/auth/login",
                json={"email": "user@example.test", "password": "long-test-password"},
                headers={"X-CSRFToken": csrf_token},
            )
            user_admin_login = self.client.post(
                "/api/admin/login",
                json={"email": "user@example.test", "password": "long-test-password"},
                headers={"X-CSRFToken": login.get_json()["csrf_token"]},
            )
            admin_login = self.client.post(
                "/api/admin/login",
                json={"email": "admin@example.test", "password": "long-test-password"},
                headers={"X-CSRFToken": login.get_json()["csrf_token"]},
            )

        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.get_json()["user"]["role"], "user")
        self.assertEqual(user_admin_login.status_code, 401)
        self.assertEqual(admin_login.status_code, 200)
        self.assertEqual(admin_login.get_json()["user"]["role"], "admin")

    def test_token_generation_allocates_next_service_number(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 8
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"service_id": 4},
            {"token_date": "2026-11-28"},
            {"next_number": 18},
            {"name": "General Enquiry"},
        ]
        cursor.fetchall.return_value = []
        cursor.lastrowid = 55
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 8, "is_active": 1, "admin_role": None},
            ),
            patch("routes.tokens.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.tokens.dict_cursor", return_value=cursor),
            patch("routes.tokens.NotificationDispatcher.enqueue_token_event"),
        ):
            response = self.client.post(
                "/api/tokens",
                json={"service_id": 4},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["token"]["token_number"], 18)
        statements = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertIn("FOR UPDATE", statements[0])
        self.assertIn("MAX(token_number)", statements[3])

    def test_duplicate_token_number_conflict_is_reported(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 8
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"service_id": 4},
            {"token_date": "2026-11-28"},
            {"next_number": 18},
        ]
        cursor.fetchall.return_value = []

        def execute(query, _values=None):
            if query.startswith("INSERT INTO tokens"):
                raise IntegrityError(msg="Duplicate token number", errno=1062)

        cursor.execute.side_effect = execute
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 8, "is_active": 1, "admin_role": None},
            ),
            patch("routes.tokens.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.tokens.dict_cursor", return_value=cursor),
        ):
            response = self.client.post(
                "/api/tokens",
                json={"service_id": 4},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["error"], "conflict")

    def test_next_token_uses_priority_order_and_supports_distinct_counters(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"counter_id": 5},
            None,
            {"token_id": 41, "token_number": 14, "priority_type": "emergency"},
            {"token_number": 14, "user_id": 8, "name": "General Enquiry"},
            {"counter_id": 6},
            None,
            {"token_id": 42, "token_number": 12, "priority_type": "senior"},
            {"token_number": 12, "user_id": 9, "name": "General Enquiry"},
        ]
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.queue.dict_cursor", return_value=cursor),
            patch("routes.queue.NotificationDispatcher.enqueue_token_event"),
        ):
            first = self.client.post(
                "/api/queue/next",
                json={"service_id": 4, "counter_id": 5},
                headers={"X-CSRFToken": csrf_token},
            )
            second = self.client.post(
                "/api/queue/next",
                json={"service_id": 4, "counter_id": 6},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.get_json()["token"]["priority_type"], "emergency")
        self.assertEqual(first.get_json()["token"]["counter_id"], 5)
        self.assertEqual(second.get_json()["token"]["counter_id"], 6)
        selection_queries = [call.args[0] for call in cursor.execute.call_args_list if "ORDER BY CASE" in call.args[0]]
        self.assertTrue(selection_queries)
        self.assertTrue(all("FOR UPDATE" in query for query in selection_queries))

    def test_next_token_succeeds_if_notification_database_lookup_fails(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            {"counter_id": 5},
            None,
            {
                "token_id": 41,
                "token_number": 14,
                "priority_type": "emergency",
                "user_id": 8,
            },
        ]

        unavailable_cursor = MagicMock()
        unavailable_cursor.__enter__.side_effect = Error(
            "Notification database unavailable."
        )

        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.transaction", side_effect=lambda: nullcontext(connection)),
            patch(
                "routes.queue.dict_cursor",
                side_effect=[nullcontext(cursor), unavailable_cursor],
            ),
        ):
            with self.assertLogs("app", level="ERROR") as captured_logs:
                response = self.client.post(
                    "/api/queue/next",
                    json={"service_id": 4, "counter_id": 5},
                    headers={"X-CSRFToken": csrf_token},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["token"]["status"], "serving")
        self.assertIn("Could not enqueue the token call notification.", captured_logs.output[0])

    def test_next_token_rejects_counter_with_existing_serving_token(self):
        csrf_token = self.client.get("/api/auth/csrf").get_json()["csrf_token"]
        with self.client.session_transaction() as session:
            session["user_id"] = 2
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [{"counter_id": 5}, {"token_id": 39}]
        connection = MagicMock()
        with (
            patch(
                "routes.common.load_user",
                return_value={"user_id": 2, "is_active": 1, "admin_role": "admin"},
            ),
            patch("routes.queue.transaction", side_effect=lambda: nullcontext(connection)),
            patch("routes.queue.dict_cursor", return_value=cursor),
        ):
            response = self.client.post(
                "/api/queue/next",
                json={"service_id": 4, "counter_id": 5},
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["error"], "conflict")


if __name__ == "__main__":
    unittest.main()
