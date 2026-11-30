import os
from datetime import timedelta


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    DEBUG = os.getenv("FLASK_DEBUG", "").lower() in {"1", "true", "yes"}

    MYSQL_HOST = os.getenv("MYSQL_HOST")
    MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
    MYSQL_USER = os.getenv("MYSQL_USER")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE")
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "UTC")
    PREDICTION_FALLBACK_MINUTES_PER_CUSTOMER = os.getenv(
        "PREDICTION_FALLBACK_MINUTES_PER_CUSTOMER",
        "5",
    )

    SMTP_HOST = os.getenv("SMTP_HOST")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
    SMTP_SENDER_EMAIL = os.getenv("SMTP_SENDER_EMAIL")
    NOTIFICATION_SMS_PROVIDER = os.getenv("SMS_PROVIDER", "").strip().lower()
    MSG91_AUTH_KEY = os.getenv("MSG91_AUTH_KEY")
    MSG91_SENDER_ID = os.getenv("MSG91_SENDER_ID")
    MSG91_TEMPLATE_ID = os.getenv("MSG91_TEMPLATE_ID")
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
    TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "true").lower() in {
        "1",
        "true",
        "yes",
    }
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_REFRESH_EACH_REQUEST = False

    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 64 * 1024
