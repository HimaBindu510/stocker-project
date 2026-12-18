"""Stock search, buy, and sell tests."""

from __future__ import annotations

from backend.services.db_service import get_db
from tests.conftest import extract_csrf


def test_stock_display_and_search(client, register_user):
    register_user()
    resp = client.get("/stocks?q=AAPL")
    assert resp.status_code == 200
    assert b"AAPL" in resp.data
    assert b"Apple Inc." in resp.data
    assert b"MSFT" not in resp.data


def test_buy_and_sell_stocks_end_to_end(app, client, register_user):
    register_user(email="trader@example.com")
    stocks_page = client.get("/stocks")
    csrf = extract_csrf(stocks_page.data)

    # Buy 5 shares of AAPL ($192.50 * 5 = $962.50)
    buy_resp = client.post(
        "/stocks/buy",
        data={"csrf_token": csrf, "symbol": "AAPL", "quantity": "5"},
        follow_redirects=True,
    )
    assert buy_resp.status_code == 200
    assert b"Bought 5 share(s) of AAPL" in buy_resp.data

    with app.app_context():
        db = get_db()
        user = db.get_user_by_email("trader@example.com")
        assert user["cash_balance"] == 9037.50
        holding = db.get_holding(user["user_id"], "AAPL")
        assert holding is not None
        assert holding["quantity"] == 5

    # Sell 2 shares of AAPL
    sell_resp = client.post(
        "/stocks/sell",
        data={"csrf_token": csrf, "symbol": "AAPL", "quantity": "2"},
        follow_redirects=True,
    )
    assert sell_resp.status_code == 200
    assert b"Sold 2 share(s) of AAPL" in sell_resp.data

    with app.app_context():
        db = get_db()
        user = db.get_user_by_email("trader@example.com")
        assert user["cash_balance"] == 9422.50
        holding = db.get_holding(user["user_id"], "AAPL")
        assert holding["quantity"] == 3


def test_buy_fails_with_insufficient_funds(client, register_user):
    register_user()
    page = client.get("/stocks")
    csrf = extract_csrf(page.data)

    # Attempt to buy 100 shares of NFLX ($684.20 * 100 = $68,420 > $10,000)
    resp = client.post(
        "/stocks/buy",
        data={"csrf_token": csrf, "symbol": "NFLX", "quantity": "100"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Insufficient cash balance" in resp.data


def test_sell_fails_when_not_enough_shares_owned(client, register_user):
    register_user()
    page = client.get("/stocks")
    csrf = extract_csrf(page.data)

    resp = client.post(
        "/stocks/sell",
        data={"csrf_token": csrf, "symbol": "MSFT", "quantity": "1"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Insufficient shares of MSFT" in resp.data


def test_json_trade_api(client, register_user):
    register_user()
    page = client.get("/stocks")
    csrf = extract_csrf(page.data)

    resp = client.post(
        "/api/trade",
        json={"action": "BUY", "symbol": "INFY", "quantity": 10},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "success"
    assert data["transaction"]["symbol"] == "INFY"
    assert data["holding"]["quantity"] == 10
