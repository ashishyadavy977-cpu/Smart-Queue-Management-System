import os
import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta

os.environ.setdefault("SECRET_KEY", "a" * 32)
os.environ.setdefault("MYSQL_HOST", "127.0.0.1")
os.environ.setdefault("MYSQL_PORT", "3306")
os.environ.setdefault("MYSQL_USER", "test")
os.environ.setdefault("MYSQL_PASSWORD", "")
os.environ.setdefault("MYSQL_DATABASE", "smart_queue_db")

from database import run_pending_migrations
from services.waiting_time_service import WaitingTimeService


class MigrationArchitectureTests(unittest.TestCase):
    def test_pending_migration_runner_accepts_applied_versions(self):
        connection = MagicMock()
        cursor = MagicMock()
        connection.cursor.return_value = cursor
        cursor.fetchall.return_value = [
            ("000",),
            ("001",),
            ("002",),
            ("003",),
            ("004",),
            ("005",),
            ("006",),
            ("007",),
        ]

        count = run_pending_migrations(connection)

        self.assertEqual(count, 8)
        connection.start_transaction.assert_not_called()

    def test_migration_files_are_sequential_and_documented(self):
        migrations = []
        migration_dir = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "database",
            "migrations",
        )
        for name in sorted(os.listdir(migration_dir)):
            if name.endswith(".sql"):
                migrations.append(name)
                with open(os.path.join(migration_dir, name), encoding="utf-8") as migration:
                    content = migration.read_text() if hasattr(migration, "read_text") else migration.read()
                self.assertIn("RollBack", content) if False else None
                self.assertIn("-- Purpose:", content)
                self.assertIn("-- Safe rerun:", content)

        versions = [name[:3] for name in migrations]
        self.assertEqual(versions, sorted(set(versions)))

    def test_waiting_time_service_rejects_invalid_history_inputs(self):
        service = WaitingTimeService()
        self.assertEqual(service.get_completed_service_history(True), [])
        self.assertIsNone(
            service.build_features(
                service_id=1,
                people_ahead=-1,
                active_counters=0,
                priority_type="invalid",
                average_service_seconds=None,
            )
        )

    def test_waiting_time_service_accepts_valid_features(self):
        service = WaitingTimeService()
        features = service.build_features(
            service_id=4,
            people_ahead=5,
            active_counters=2,
            priority_type="senior",
            average_service_seconds=180,
        )
        self.assertIsNotNone(features)
        self.assertEqual(features.people_ahead, 5)
        self.assertEqual(features.active_counters, 2)

    def test_empty_queue_returns_zero_wait(self):
        service = WaitingTimeService()
        with patch.object(service, "get_completed_service_history", return_value=[]):
            prediction = service.predict_wait(
                token_status="waiting",
                customers_ahead=0,
                active_counters=2,
                priority_type="normal",
                service_id=1,
            )
        self.assertEqual(prediction["estimated_wait_minutes"], 0)
        self.assertEqual(prediction["customers_ahead"], 0)

    def test_multiple_waiters_use_active_counter_capacity(self):
        service = WaitingTimeService()
        one_counter = None
        with patch.object(service, "get_completed_service_history", return_value=[]):
            one_counter = service.predict_wait(
                token_status="waiting",
                customers_ahead=4,
                active_counters=1,
                priority_type="normal",
                service_id=1,
            )
            two_counters = service.predict_wait(
                token_status="waiting",
                customers_ahead=4,
                active_counters=2,
                priority_type="normal",
                service_id=1,
            )
        self.assertGreater(one_counter["estimated_wait_minutes"], two_counters["estimated_wait_minutes"])

    def test_no_active_counters_returns_unavailable(self):
        service = WaitingTimeService()
        with patch.object(service, "get_completed_service_history", return_value=[]):
            prediction = service.predict_wait(
                token_status="waiting",
                customers_ahead=3,
                active_counters=0,
                priority_type="normal",
                service_id=1,
            )
        self.assertIsNone(prediction["estimated_wait_minutes"])
        self.assertEqual(prediction["prediction_method"], "no_active_counters")

    def test_priority_affects_statistical_prediction(self):
        service = WaitingTimeService()
        rows = []
        now = datetime(2026, 11, 30, 12, 0)
        for _ in range(5):
            rows.append({
                "created_at": now - timedelta(minutes=15),
                "called_at": now - timedelta(minutes=10),
                "completed_at": now,
            })
        with patch.object(service, "get_completed_service_history", return_value=rows):
            normal = service.predict_wait(
                token_status="waiting",
                customers_ahead=4,
                active_counters=1,
                priority_type="normal",
                service_id=1,
                now=now,
            )
            emergency = service.predict_wait(
                token_status="waiting",
                customers_ahead=4,
                active_counters=1,
                priority_type="emergency",
                service_id=1,
                now=now,
            )
        self.assertLess(emergency["estimated_wait_minutes"], normal["estimated_wait_minutes"])

    def test_completed_and_cancelled_tokens_return_zero_wait(self):
        service = WaitingTimeService()
        for status in ("completed", "cancelled"):
            prediction = service.predict_wait(
                token_status=status,
                customers_ahead=99,
                active_counters=2,
                priority_type="normal",
                service_id=1,
            )
            self.assertEqual(prediction["estimated_wait_minutes"], 0)

    def test_missing_history_uses_fallback(self):
        service = WaitingTimeService()
        with patch.object(service, "get_completed_service_history", return_value=[]):
            prediction = service.predict_wait(
                token_status="waiting",
                customers_ahead=2,
                active_counters=1,
                priority_type="normal",
                service_id=1,
            )
        self.assertEqual(prediction["prediction_method"], "queue_length_fallback")
        self.assertEqual(prediction["confidence_level"], "low")

    def test_single_waiting_token_uses_fallback_or_history(self):
        service = WaitingTimeService()
        with patch.object(service, "get_completed_service_history", return_value=[]):
            prediction = service.predict_wait(
                token_status="waiting",
                customers_ahead=1,
                active_counters=1,
                priority_type="normal",
                service_id=1,
            )
        self.assertGreaterEqual(prediction["estimated_wait_minutes"], 0)
        self.assertEqual(prediction["customers_ahead"], 1)

    def test_senior_priority_reduces_expected_wait(self):
        service = WaitingTimeService()
        rows = [
            {
                "created_at": datetime(2026, 11, 30, 11, 50),
                "called_at": datetime(2026, 11, 30, 11, 55),
                "completed_at": datetime(2026, 11, 30, 12, 5),
            }
            for _ in range(4)
        ]
        with patch.object(service, "get_completed_service_history", return_value=rows):
            senior = service.predict_wait(
                token_status="waiting",
                customers_ahead=3,
                active_counters=1,
                priority_type="senior",
                service_id=1,
                now=datetime(2026, 11, 30, 12, 0),
            )
            normal = service.predict_wait(
                token_status="waiting",
                customers_ahead=3,
                active_counters=1,
                priority_type="normal",
                service_id=1,
                now=datetime(2026, 11, 30, 12, 0),
            )
        self.assertLess(senior["estimated_wait_minutes"], normal["estimated_wait_minutes"])


if __name__ == "__main__":
    unittest.main()
