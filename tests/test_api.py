import os
import secrets
import unittest
from unittest.mock import MagicMock, patch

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

from app import create_app
from routes.common import is_valid_email, parse_positive_int, validate_password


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
        self.assertIn("12 characters", response.get_json()["message"])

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
        for path in ("/dashboard", "/services", "/book-token", "/history", "/live-queue"):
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
        self.assertIsNotNone(validate_password("too-short"))
        self.assertEqual(parse_positive_int(2, "id"), (2, None))
        self.assertIsNotNone(parse_positive_int(2.5, "id")[1])
        self.assertIsNotNone(parse_positive_int(True, "id")[1])


if __name__ == "__main__":
    unittest.main()
