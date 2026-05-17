import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-fallback-key")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'telcoops.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = "llama-3.1-70b-versatile"
    GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

    RATE_LIMIT_DEFAULT = os.getenv("RATE_LIMIT_DEFAULT", "200/hour")
    RATE_LIMIT_CDR_UPLOAD = os.getenv("RATE_LIMIT_CDR_UPLOAD", "30/minute")

    CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000",
                    "http://localhost:4444", "http://127.0.0.1:4444"]

    NOTIFICATION_ENABLED = os.getenv("NOTIFICATION_ENABLED", "false")
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = os.getenv("SMTP_PORT", "587")
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    ALERT_EMAIL_RECIPIENTS = os.getenv("ALERT_EMAIL_RECIPIENTS", "")
    SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
    CUSTOM_WEBHOOK_URL = os.getenv("CUSTOM_WEBHOOK_URL", "")

    # Data retention
    CDR_RETENTION_DAYS = int(os.getenv("CDR_RETENTION_DAYS", "90"))
    ALERT_RETENTION_DAYS = int(os.getenv("ALERT_RETENTION_DAYS", "180"))
    METRIC_RETENTION_DAYS = int(os.getenv("METRIC_RETENTION_DAYS", "365"))

    # JWT auth — leave JWT_SECRET_KEY empty to disable auth entirely
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        hours=int(os.getenv("JWT_TOKEN_HOURS", "24"))
    )
