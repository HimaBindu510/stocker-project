"""Pytest fixtures for isolated Stocker application and database testing."""

from __future__ import annotations

import re
import uuid

import pytest

from backend import create_app
from backend.config import TestingConfig
from backend.models.schemas import utc_now_iso
from backend.security import hash_password
from backend.services.db_service import get_db
from backend.services.seed_service import DEFAULT_STOCKS


def extract_csrf(html: bytes) -> str:
    """Extract the CSRF token hidden input value from rendered HTML."""
    text = html.decode("utf-8", errors="ignore")
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', text)
    assert match, "CSRF token not found in HTML response"
    return match.group(1)


@pytest.fixture()
def app(tmp_path):
    """Create an isolated Flask test app with its own local JSON DB and SNS log."""
    class IsolatedTestConfig(TestingConfig):
        SECRET_KEY = "test-secret-key-for-pytest-only"
        LOCAL_DB_PATH = str(tmp_path / "test_db.json")
        LOCAL_SNS_LOG_PATH = str(tmp_path / "test_sns.log")
        DEFAULT_STARTING_CASH = 10000.00
        SEED_DEMO_DATA = True

    application = create_app(IsolatedTestConfig)

    # Seed default stocks explicitly for deterministic testing
    with application.app_context():
        db = get_db()
        now = utc_now_iso()
        for item in DEFAULT_STOCKS:
            if not db.get_stock(item["symbol"]):
                db.put_stock(
                    {
                        **item,
                        "is_active": True,
                        "created_at": now,
                        "updated_at": now,
                    }
                )
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def register_user(client):
    """Helper fixture to register a standard user via HTTP."""
    def _register(
        username: str = "alice_trader",
        email: str = "alice@example.com",
        password: str = "SecretPass123",
    ):
        page = client.get("/register")
        csrf = extract_csrf(page.data)
        return client.post(
            "/register",
            data={
                "csrf_token": csrf,
                "username": username,
                "email": email,
                "password": password,
                "confirm_password": password,
            },
            follow_redirects=True,
        )

    return _register


@pytest.fixture()
def admin_credentials(app):
    """Seed an admin user directly in the test DB and return credentials."""
    email = "admin@stocker.test"
    password = "AdminPass999"
    with app.app_context():
        db = get_db()
        now = utc_now_iso()
        db.create_user(
            {
                "user_id": str(uuid.uuid4()),
                "username": "test_admin",
                "email": email,
                "password_hash": hash_password(password),
                "role": "admin",
                "cash_balance": 10000.0,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        )
    return {"email": email, "password": password}
