import json
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app


class SMSProviderError(RuntimeError):
    pass


class Msg91Adapter:
    def send(self, recipient: str, message: str) -> str:
        auth_key = current_app.config.get("MSG91_AUTH_KEY")
        sender_id = current_app.config.get("MSG91_SENDER_ID")
        template_id = current_app.config.get("MSG91_TEMPLATE_ID")
        if not auth_key or not sender_id:
            raise SMSProviderError("MSG91 is not configured.")
        payload = {
            "authkey": auth_key,
            "mobiles": recipient,
            "sender": sender_id,
            "message": message,
        }
        if template_id:
            payload["template_id"] = template_id
        request = Request(
            "https://control.msg91.com/api/sendhttp.php",
            data=urlencode(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urlopen(request, timeout=15) as response:
            body = response.read().decode("utf-8", "replace")
        return f"msg91:{body[:100]}"


class TwilioAdapter:
    def send(self, recipient: str, message: str) -> str:
        account_sid = current_app.config.get("TWILIO_ACCOUNT_SID")
        auth_token = current_app.config.get("TWILIO_AUTH_TOKEN")
        from_number = current_app.config.get("TWILIO_PHONE_NUMBER")
        if not account_sid or not auth_token or not from_number:
            raise SMSProviderError("Twilio is not configured.")
        payload = urlencode({"To": recipient, "From": from_number, "Body": message}).encode()
        request = Request(
            f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
            data=payload,
            method="POST",
        )
        import base64
        credentials = base64.b64encode(f"{account_sid}:{auth_token}".encode()).decode()
        request.add_header("Authorization", f"Basic {credentials}")
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
        with urlopen(request, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
        sid = data.get("sid")
        if not sid:
            raise SMSProviderError("Twilio returned no message SID.")
        return f"twilio:{sid}"


class SMSService:
    def send(self, recipient: str, message: str) -> str:
        if not recipient:
            raise ValueError("Invalid SMS recipient.")
        provider = current_app.config.get("NOTIFICATION_SMS_PROVIDER")
        if provider == "msg91":
            return Msg91Adapter().send(recipient, message)
        if provider == "twilio":
            return TwilioAdapter().send(recipient, message)
        raise SMSProviderError("No SMS provider is configured.")
