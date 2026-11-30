import smtplib
from email.message import EmailMessage
from typing import Any

from flask import current_app


class EmailService:
    def send(self, recipient: str, subject: str, html_body: str) -> str:
        if not recipient or "@" not in recipient:
            raise ValueError("Invalid email recipient.")
        host = current_app.config.get("SMTP_HOST")
        sender = current_app.config.get("SMTP_SENDER_EMAIL")
        if not host or not sender:
            raise RuntimeError("SMTP is not configured.")

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = recipient
        message.set_content("Please view this message in an HTML-capable email client.")
        message.add_alternative(html_body, subtype="html")

        port = int(current_app.config.get("SMTP_PORT", 587))
        with smtplib.SMTP(host, port, timeout=15) as smtp:
            smtp.starttls()
            username = current_app.config.get("SMTP_USERNAME")
            password = current_app.config.get("SMTP_PASSWORD")
            if username:
                smtp.login(username, password or "")
            smtp.send_message(message)
        return f"smtp:{recipient}"
