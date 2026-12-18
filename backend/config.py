"""Application configuration for Stocker."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Base configuration loaded strictly from environment variables."""

    SECRET_KEY: str = os.getenv("SECRET_KEY") or os.urandom(32).hex()
    FLASK_ENV: str = os.getenv("FLASK_ENV", "development")
    DEBUG: bool = _as_bool(os.getenv("DEBUG"), default=(FLASK_ENV == "development"))
    TESTING: bool = False

    # Storage backend: "local" (dev JSON) or "dynamodb" (DynamoDB Local / AWS DynamoDB)
    STORAGE_BACKEND: str = os.getenv("STORAGE_BACKEND", "local").strip().lower()
    LOCAL_DB_PATH: str = os.getenv(
        "LOCAL_DB_PATH", str(BASE_DIR / "data" / "local_db.json")
    )
    LOCAL_SNS_LOG_PATH: str = os.getenv(
        "LOCAL_SNS_LOG_PATH", str(BASE_DIR / "data" / "sns_notifications.log")
    )

    # AWS configuration (credentials come from IAM Role on EC2 or standard AWS env/profile)
    AWS_REGION: str = os.getenv("AWS_REGION", "us-east-1")
    DYNAMODB_ENDPOINT_URL: str | None = (
        os.getenv("DYNAMODB_ENDPOINT_URL", "").strip() or None
    )

    DYNAMODB_USERS_TABLE: str = os.getenv("DYNAMODB_USERS_TABLE", "stocker_users")
    DYNAMODB_STOCKS_TABLE: str = os.getenv("DYNAMODB_STOCKS_TABLE", "stocker_stocks")
    DYNAMODB_PORTFOLIOS_TABLE: str = os.getenv(
        "DYNAMODB_PORTFOLIOS_TABLE", "stocker_portfolios"
    )
    DYNAMODB_TRANSACTIONS_TABLE: str = os.getenv(
        "DYNAMODB_TRANSACTIONS_TABLE", "stocker_transactions"
    )

    # Amazon SNS
    SNS_ENABLED: bool = _as_bool(os.getenv("SNS_ENABLED"), default=False)
    SNS_TOPIC_ARN: str = os.getenv("SNS_TOPIC_ARN", "").strip()

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = _as_bool(
        os.getenv("SESSION_COOKIE_SECURE"),
        default=(FLASK_ENV == "production"),
    )
    PERMANENT_SESSION_LIFETIME: timedelta = timedelta(
        minutes=int(os.getenv("SESSION_LIFETIME_MINUTES", "60"))
    )

    # Trading / Seeding
    DEFAULT_STARTING_CASH: float = float(
        os.getenv("DEFAULT_STARTING_CASH", "10000.00")
    )
    SEED_DEMO_DATA: bool = _as_bool(os.getenv("SEED_DEMO_DATA"), default=True)
    DEV_ADMIN_EMAIL: str = os.getenv("DEV_ADMIN_EMAIL", "admin@stocker.local").strip()
    DEV_ADMIN_PASSWORD: str = os.getenv("DEV_ADMIN_PASSWORD", "").strip()


class TestingConfig(Config):
    """Isolated configuration for automated pytest runs."""

    TESTING: bool = True
    DEBUG: bool = False
    STORAGE_BACKEND: str = "local"
    SNS_ENABLED: bool = False
    SESSION_COOKIE_SECURE: bool = False
    SEED_DEMO_DATA: bool = False
