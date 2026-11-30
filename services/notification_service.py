from abc import ABC, abstractmethod
from typing import Any

from mysql.connector import IntegrityError

from database import dict_cursor, transaction


class NotificationServiceInterface(ABC):
    @abstractmethod
    def enqueue(self, payload: dict[str, Any]) -> int | None:
        raise NotImplementedError

    @abstractmethod
    def claim_next(self) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def record_result(
        self,
        outbox_id: int,
        status: str,
        provider_reference: str | None = None,
        error_details: str | None = None,
    ) -> None:
        raise NotImplementedError


class NotificationService(NotificationServiceInterface):
    """Deduplicated notification outbox backed by the existing MySQL tables."""

    def enqueue(self, payload: dict[str, Any]) -> int | None:
        required = {
            "user_id",
            "notification_type",
            "delivery_channel",
            "recipient",
            "message",
            "deduplication_key",
        }
        if not required.issubset(payload):
            return None
        if payload["delivery_channel"] not in {"email", "sms"}:
            return None
        if payload["notification_type"] not in {"token", "appointment", "reminder"}:
            return None

        try:
            with transaction() as connection:
                with dict_cursor(connection) as cursor:
                    cursor.execute(
                        "INSERT INTO notification_outbox "
                        "(user_id, notification_type, delivery_channel, recipient, "
                        "subject, message, status, deduplication_key, next_attempt_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, 'pending', %s, CURRENT_TIMESTAMP)",
                        (
                            payload["user_id"],
                            payload["notification_type"],
                            payload["delivery_channel"],
                            payload["recipient"].strip(),
                            payload.get("subject"),
                            payload["message"],
                            payload["deduplication_key"],
                        ),
                    )
                    return cursor.lastrowid
        except IntegrityError as error:
            if getattr(error, "errno", None) == 1062:
                return None
            raise

    def claim_next(self) -> dict[str, Any] | None:
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT * FROM notification_outbox "
                    "WHERE status = 'pending' "
                    "AND (next_attempt_at IS NULL OR next_attempt_at <= CURRENT_TIMESTAMP) "
                    "ORDER BY created_at LIMIT 1 FOR UPDATE",
                )
                item = cursor.fetchone()
                if item is None:
                    return None
                cursor.execute(
                    "UPDATE notification_outbox SET status = 'processing' "
                    "WHERE outbox_id = %s",
                    (item["outbox_id"],),
                )
                cursor.execute(
                    "INSERT INTO notification_logs "
                    "(outbox_id, status, attempt_number) "
                    "VALUES (%s, 'processing', %s)",
                    (item["outbox_id"], item["retry_count"] + 1),
                )
                return item

    def record_result(
        self,
        outbox_id: int,
        status: str,
        provider_reference: str | None = None,
        error_details: str | None = None,
    ) -> None:
        if status not in {"sent", "failed"}:
            return
        with transaction() as connection:
            with dict_cursor(connection) as cursor:
                cursor.execute(
                    "SELECT retry_count FROM notification_outbox "
                    "WHERE outbox_id = %s FOR UPDATE",
                    (outbox_id,),
                )
                item = cursor.fetchone()
                if item is None:
                    return

                retry_count = item["retry_count"] + (1 if status == "failed" else 0)
                cursor.execute(
                    "UPDATE notification_outbox SET status = %s, "
                    "retry_count = %s, provider_reference = %s, "
                    "error_details = %s, sent_at = "
                    "CASE WHEN %s = 'sent' THEN CURRENT_TIMESTAMP ELSE sent_at END, "
                    "next_attempt_at = "
                    "CASE WHEN %s = 'failed' THEN CURRENT_TIMESTAMP + INTERVAL 5 MINUTE "
                    "ELSE NULL END "
                    "WHERE outbox_id = %s",
                    (
                        status,
                        retry_count,
                        provider_reference,
                        error_details,
                        status,
                        status,
                        outbox_id,
                    ),
                )
                cursor.execute(
                    "INSERT INTO notification_logs "
                    "(outbox_id, status, provider_reference, error_details, attempt_number) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (
                        outbox_id,
                        status,
                        provider_reference,
                        error_details,
                        retry_count or 1,
                    ),
                )
