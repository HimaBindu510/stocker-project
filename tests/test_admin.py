"""Admin module tests: admin login, add stock, update stock, toggle availability."""

from __future__ import annotations

from backend.services.db_service import get_db
from tests.conftest import extract_csrf


def _login_as_admin(client, admin_credentials):
    page = client.get("/admin/login")
    csrf = extract_csrf(page.data)
    return client.post(
        "/admin/login",
        data={
            "csrf_token": csrf,
            "email": admin_credentials["email"],
            "password": admin_credentials["password"],
        },
        follow_redirects=True,
    )


def test_admin_can_add_edit_and_toggle_stock(app, client, admin_credentials):
    login_resp = _login_as_admin(client, admin_credentials)
    assert login_resp.status_code == 200
    assert b"Administrator Console" in login_resp.data

    # Add new stock
    add_page = client.get("/admin/stocks/add")
    csrf = extract_csrf(add_page.data)
    add_resp = client.post(
        "/admin/stocks/add",
        data={
            "csrf_token": csrf,
            "symbol": "TCS",
            "name": "Tata Consultancy Services",
            "sector": "IT Services",
            "price": "48.50",
            "description": "Global IT consulting firm.",
        },
        follow_redirects=True,
    )
    assert add_resp.status_code == 200
    assert b"Added stock TCS" in add_resp.data

    # Edit stock price & name
    edit_page = client.get("/admin/stocks/TCS/edit")
    edit_csrf = extract_csrf(edit_page.data)
    edit_resp = client.post(
        "/admin/stocks/TCS/edit",
        data={
            "csrf_token": edit_csrf,
            "name": "TCS Limited",
            "sector": "IT Services",
            "price": "51.25",
            "description": "Updated description.",
            "is_active": "on",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"Updated stock TCS" in edit_resp.data

    with app.app_context():
        stock = get_db().get_stock("TCS")
        assert stock["name"] == "TCS Limited"
        assert stock["price"] == 51.25
        assert stock["is_active"] is True

    # Toggle stock inactive
    admin_dash = client.get("/admin/")
    toggle_csrf = extract_csrf(admin_dash.data)
    toggle_resp = client.post(
        "/admin/stocks/TCS/toggle",
        data={"csrf_token": toggle_csrf},
        follow_redirects=True,
    )
    assert toggle_resp.status_code == 200
    assert b"deactivated" in toggle_resp.data

    with app.app_context():
        assert get_db().get_stock("TCS")["is_active"] is False
