"""Portfolio valuation, weighted average purchase price, and transaction history tests."""

from __future__ import annotations

from backend.services.db_service import get_db
from tests.conftest import extract_csrf


def test_portfolio_weighted_average_and_valuation(app, client, register_user):
    register_user(email="port@example.com")
    page = client.get("/stocks")
    csrf = extract_csrf(page.data)

    # Buy 2 shares of AAPL at $192.50
    client.post("/stocks/buy", data={"csrf_token": csrf, "symbol": "AAPL", "quantity": "2"})

    # Simulate price increase to $212.50, then buy 2 more shares
    with app.app_context():
        get_db().update_stock("AAPL", {"price": 212.50})

    client.post("/stocks/buy", data={"csrf_token": csrf, "symbol": "AAPL", "quantity": "2"})

    # Weighted avg should be (2*192.50 + 2*212.50)/4 = 202.50
    # Total market value = 4 * 212.50 = $850.00; unrealized P&L = +$40.00
    api_resp = client.get("/api/portfolio")
    assert api_resp.status_code == 200
    summary = api_resp.get_json()
    assert len(summary["holdings"]) == 1
    holding = summary["holdings"][0]
    assert holding["symbol"] == "AAPL"
    assert holding["quantity"] == 4
    assert holding["avg_purchase_price"] == 202.50
    assert holding["market_value"] == 850.00
    assert holding["unrealized_pl"] == 40.00

    # Portfolio page renders holdings & values
    html_resp = client.get("/portfolio")
    assert html_resp.status_code == 200
    assert b"AAPL" in html_resp.data
    assert b"$202.50" in html_resp.data
    assert b"$850.00" in html_resp.data


def test_selling_all_shares_removes_holding_and_keeps_history(client, register_user):
    register_user()
    page = client.get("/stocks")
    csrf = extract_csrf(page.data)

    client.post("/stocks/buy", data={"csrf_token": csrf, "symbol": "INFY", "quantity": "4"})
    client.post("/stocks/sell", data={"csrf_token": csrf, "symbol": "INFY", "quantity": "4"})

    port_json = client.get("/api/portfolio").get_json()
    assert port_json["holdings"] == []
    assert port_json["cash_balance"] == 10000.00

    tx_resp = client.get("/transactions")
    assert tx_resp.status_code == 200
    assert b"BUY" in tx_resp.data
    assert b"SELL" in tx_resp.data
    assert b"INFY" in tx_resp.data
