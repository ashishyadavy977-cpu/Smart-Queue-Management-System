from services.email_service import EmailService
from services.notification_service import NotificationService
from services.sms_service import SMSService


class NotificationWorker:
    def process_next(self) -> dict[str, str | int | None]:
        outbox = NotificationService()
        item = outbox.claim_next()
        if item is None:
            return {"status": "empty"}

        try:
            if item["delivery_channel"] == "email":
                provider_reference = EmailService().send(
                    item["recipient"],
                    item["subject"] or "Queuewise notification",
                    item["message"],
                )
            else:
                provider_reference = SMSService().send(
                    item["recipient"],
                    item["message"],
                )
            outbox.record_result(
                item["outbox_id"],
                "sent",
                provider_reference=provider_reference,
            )
            return {
                "status": "sent",
                "outbox_id": item["outbox_id"],
                "provider_reference": provider_reference,
            }
        except Exception as error:
            message = f"{type(error).__name__}: {str(error)[:900]}"
            outbox.record_result(
                item["outbox_id"],
                "failed",
                error_details=message,
            )
            return {
                "status": "failed",
                "outbox_id": item["outbox_id"],
                "error": message,
            }
