"""Registration and Login tests."""

from __future__ import annotations

from backend.services.db_service import get_db
from tests.conftest import extract_csrf


def test_user_registration_success(app, client, register_user):
    resp = register_user(username="bob_investor", email="bob@example.com", password="StrongPass1")
    assert resp.status_code == 200
    assert b"Trading Dashboard" in resp.data
    assert b"$10,000.00" in resp.data

    with app.app_context():
        user = get_db().get_user_by_email("bob@example.com")
        assert user is not None
        assert user["username"] == "bob_investor"
        assert user["role"] == "user"
        assert user["password_hash"] != "StrongPass1"


def test_registration_rejects_duplicate_email(client, register_user):
    register_user(username="user_one", email="dup@example.com", password="Password123")
    # Logout first
    dash = client.get("/dashboard")
    csrf = extract_csrf(dash.data)
    client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)

    resp = register_user(username="user_two", email="dup@example.com", password="Password123")
    assert resp.status_code == 400
    assert b"already exists" in resp.data


def test_registration_validates_password_and_email(client):
    page = client.get("/register")
    csrf = extract_csrf(page.data)
    resp = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "username": "ab",
            "email": "not-an-email",
            "password": "short",
            "confirm_password": "mismatch",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 400
    assert b"Password must be at least 8 characters long" in resp.data


def test_login_and_logout_flow(client, register_user):
    register_user(username="claire", email="claire@example.com", password="Password123")
    dash = client.get("/dashboard")
    csrf = extract_csrf(dash.data)
    logout_resp = client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)
    assert logout_resp.status_code == 200
    assert b"logged out securely" in logout_resp.data

    # Wrong password rejected
    login_page = client.get("/login")
    login_csrf = extract_csrf(login_page.data)
    bad_resp = client.post(
        "/login",
        data={
            "csrf_token": login_csrf,
            "email": "claire@example.com",
            "password": "WrongPassword1",
        },
        follow_redirects=True,
    )
    assert bad_resp.status_code == 401
    assert b"Invalid email or password" in bad_resp.data

    # Valid credentials accepted
    good_resp = client.post(
        "/login",
        data={
            "csrf_token": login_csrf,
            "email": "claire@example.com",
            "password": "Password123",
        },
        follow_redirects=True,
    )
    assert good_resp.status_code == 200
    assert b"Welcome back, claire!" in good_resp.data
