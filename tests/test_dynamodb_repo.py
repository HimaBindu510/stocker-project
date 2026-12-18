"""Unit tests for boto3 DynamoDBRepository and Decimal conversions."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

from backend.models.schemas import from_dynamodb_types, to_dynamodb_types
from backend.services.db_service import DynamoDBRepository


def test_decimal_conversion_roundtrip():
    raw = {"price": 192.5, "quantity": 5, "nested": [{"val": 10.25}]}
    ddb = to_dynamodb_types(raw)
    assert isinstance(ddb["price"], Decimal)
    assert isinstance(ddb["nested"][0]["val"], Decimal)
    restored = from_dynamodb_types(ddb)
    assert restored == {"price": 192.5, "quantity": 5, "nested": [{"val": 10.25}]}


def test_dynamodb_repository_calls_boto3_tables(app):
    mock_users = MagicMock()
    mock_stocks = MagicMock()
    mock_portfolios = MagicMock()
    mock_transactions = MagicMock()

    mock_resource = MagicMock()
    table_map = {
        "stocker_users": mock_users,
        "stocker_stocks": mock_stocks,
        "stocker_portfolios": mock_portfolios,
        "stocker_transactions": mock_transactions,
    }
    mock_resource.Table.side_effect = lambda name: table_map[name]

    mock_stocks.get_item.return_value = {
        "Item": {"symbol": "AAPL", "name": "Apple Inc.", "price": Decimal("192.50")}
    }
    mock_users.query.return_value = {
        "Items": [{"user_id": "u1", "email": "u1@example.com", "cash_balance": Decimal("10000")}]
    }

    with app.app_context():
        with patch("backend.services.db_service.get_dynamodb_resource", return_value=mock_resource):
            repo = DynamoDBRepository()
            stock = repo.get_stock("AAPL")
            user = repo.get_user_by_email("u1@example.com")

    assert stock["symbol"] == "AAPL"
    assert stock["price"] == 192.5
    assert user["user_id"] == "u1"
    assert user["cash_balance"] == 10000
    mock_stocks.get_item.assert_called_once_with(Key={"symbol": "AAPL"})
    mock_users.query.assert_called_once()
