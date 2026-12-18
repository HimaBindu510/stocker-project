"""Security & access control tests: RBAC, CSRF, password hashing, validation, headers."""

from __future__ import annotations

from backend.security import hash_password, verify_password
from tests.conftest import extract_csrf


def test_password_hashing_and_verification():
    raw = "MySecurePass42!"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(hashed, raw) is True
    assert verify_password(hashed, "WrongPass42!") is False


def test_unauthenticated_user_redirected_and_api_returns_401(client):
    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code == 302
    assert "/login" in dash.headers["Location"]

    api_port = client.get("/api/portfolio")
    assert api_port.status_code == 401


def test_regular_user_cannot_access_admin_routes_or_admin_login(client, register_user):
    register_user(email="normal@example.com", password="Password123")

    # Direct access to /admin/ returns 403 Forbidden
    admin_resp = client.get("/admin/")
    assert admin_resp.status_code == 403

    # Attempting to add stock returns 403
    stocks_page = client.get("/stocks")
    csrf = extract_csrf(stocks_page.data)
    post_resp = client.post(
        "/admin/stocks/add",
        data={"csrf_token": csrf, "symbol": "BAD", "name": "Bad", "price": "10"},
    )
    assert post_resp.status_code == 403

    # Logging out and trying /admin/login with regular user account is rejected
    client.post("/logout", data={"csrf_token": csrf})
    admin_login = client.get("/admin/login")
    admin_csrf = extract_csrf(admin_login.data)
    deny_resp = client.post(
        "/admin/login",
        data={
            "csrf_token": admin_csrf,
            "email": "normal@example.com",
            "password": "Password123",
        },
    )
    assert deny_resp.status_code == 403
    assert b"Administrator privileges are required" in deny_resp.data


def test_csrf_protection_blocks_missing_token(client, register_user):
    register_user()
    resp = client.post(
        "/stocks/buy",
        data={"symbol": "AAPL", "quantity": "1"},
    )
    assert resp.status_code == 400


def test_security_headers_present(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
