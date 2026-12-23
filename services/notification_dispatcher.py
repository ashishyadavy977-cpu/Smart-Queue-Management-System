import re
import mysql.connector
from flask import current_app

from database import dict_cursor
from services.notification_service import NotificationService
from services.notification_templates import notification_email_template


PHONE_PATTERN = re.compile(r"^[0-9+(). -]{7,25}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class NotificationDispatcher:
    def __init__(self):
        self.outbox = NotificationService()

    def enqueue_queue_approaching(
        self,
        user_id: int,
        token_id: int,
        token_number: int,
        service_name: str,
        customers_ahead: int,
    ) -> None:
        if not user_id or customers_ahead > 3:
            return
        self.enqueue_token_event(
            user_id=user_id,
            token_id=token_id,
            token_number=token_number,
            service_name=service_name,
            status="approaching",
            estimated_wait_minutes=None,
            event_name="approaching",
        )

    def enqueue_appointment_event(
        self,
        user_id: int,
        appointment_id: int,
        event_name: str,
        service_name: str,
        appointment_date: str,
        appointment_time: str,
    ) -> None:
        if not user_id:
            return
        try:
            with dict_cursor() as cursor:
                cursor.execute(
                    "SELECT u.full_name, u.email, u.phone, "
                    "COALESCE(np.email_enabled, TRUE) AS email_enabled, "
                    "COALESCE(np.sms_enabled, FALSE) AS sms_enabled, "
                    "COALESCE(np.appointment_reminder_enabled, TRUE) "
                    "AS appointment_reminder_enabled "
                    "FROM users AS u "
                    "LEFT JOIN notification_preferences AS np ON np.user_id = u.user_id "
                    "WHERE u.user_id = %s AND u.is_active = TRUE",
                    (user_id,),
                )
                user = cursor.fetchone()
        except mysql.connector.Error:
            current_app.logger.exception("Could not load appointment notification preferences.")
            return
        if not user or not user["appointment_reminder_enabled"]:
            return

        subject = f"Appointment {event_name} - {service_name}"
        html = notification_email_template(
            customer_name=user["full_name"],
            subject=subject,
            status=event_name,
            service_name=service_name,
            appointment_date=str(appointment_date),
            appointment_time=str(appointment_time),
        )
        sms = (
            f"Queuewise: Appointment {event_name} for {service_name} "
            f"on {appointment_date} at {appointment_time}."
        )
        if user["email_enabled"] and EMAIL_PATTERN.fullmatch(user["email"] or ""):
            self.outbox.enqueue({
                "user_id": user_id,
                "notification_type": "appointment",
                "delivery_channel": "email",
                "recipient": user["email"].strip().lower(),
                "subject": subject,
                "message": html,
                "deduplication_key": f"appointment:{appointment_id}:{event_name}:email",
            })
        if user["sms_enabled"] and user["phone"] and PHONE_PATTERN.fullmatch(user["phone"].strip()):
            self.outbox.enqueue({
                "user_id": user_id,
                "notification_type": "appointment",
                "delivery_channel": "sms",
                "recipient": user["phone"].strip(),
                "subject": None,
                "message": sms,
                "deduplication_key": f"appointment:{appointment_id}:{event_name}:sms",
            })

    def enqueue_token_event(
        self,
        user_id: int | None,
        token_id: int,
        token_number: int,
        service_name: str,
        status: str,
        estimated_wait_minutes: int | None = None,
        event_name: str = "token_status",
    ) -> None:
        if not user_id:
            return
        try:
            with dict_cursor() as cursor:
                cursor.execute(
                    "SELECT u.full_name, u.email, u.phone, "
                    "COALESCE(np.email_enabled, TRUE) AS email_enabled, "
                    "COALESCE(np.sms_enabled, FALSE) AS sms_enabled, "
                    "COALESCE(np.token_status_enabled, TRUE) AS token_status_enabled, "
                    "COALESCE(np.appointment_reminder_enabled, TRUE) "
                    "AS appointment_reminder_enabled, "
                    "COALESCE(np.queue_updates_enabled, TRUE) AS queue_updates_enabled "
                    "FROM users AS u "
                    "LEFT JOIN notification_preferences AS np ON np.user_id = u.user_id "
                    "WHERE u.user_id = %s AND u.is_active = TRUE",
                    (user_id,),
                )
                user = cursor.fetchone()
        except mysql.connector.Error:
            current_app.logger.exception("Could not load token notification preferences.")
            return
        if not user:
            return

        if not user["token_status_enabled"]:
            return

        subject = f"Queuewise token #{token_number} - {status}"
        html = notification_email_template(
            customer_name=user["full_name"],
            subject=subject,
            status=status,
            token_number=token_number,
            service_name=service_name,
            estimated_wait_minutes=estimated_wait_minutes,
        )
        sms = (
            f"Queuewise: Token #{token_number} at {service_name} is now "
            f"{status}.{' Estimated wait: ' + str(estimated_wait_minutes) + ' min.' if estimated_wait_minutes is not None else ''}"
        )

        if user["email_enabled"] and EMAIL_PATTERN.fullmatch(user["email"] or ""):
            self.outbox.enqueue({
                "user_id": user_id,
                "notification_type": "token",
                "delivery_channel": "email",
                "recipient": user["email"].strip().lower(),
                "subject": subject,
                "message": html,
                "deduplication_key": f"token:{token_id}:{event_name}:email",
            })

        if (
            user["sms_enabled"]
            and user["phone"]
            and PHONE_PATTERN.fullmatch(user["phone"].strip())
        ):
            self.outbox.enqueue({
                "user_id": user_id,
                "notification_type": "token",
                "delivery_channel": "sms",
                "recipient": user["phone"].strip(),
                "subject": None,
                "message": sms,
                "deduplication_key": f"token:{token_id}:{event_name}:sms",
            })
