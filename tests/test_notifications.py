"""Email notification tests (Local Dev Log + mocked Amazon SNS & DynamoDB boto3)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.services.sns_service import NotificationService
from tests.conftest import extract_csrf


def test_local_notifications_logged_for_register_login_and_trade(app, client, register_user):
    register_user(username="notify_user", email="notify@example.com", password="Password123")
    page = client.get("/stocks")
    csrf = extract_csrf(page.data)
    client.post("/stocks/buy", data={"csrf_token": csrf, "symbol": "AAPL", "quantity": "1"})

    log_path = Path(app.config["LOCAL_SNS_LOG_PATH"])
    assert log_path.exists()
    entries = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line]
    events = [e["event_type"] for e in entries]
    assert "ACCOUNT_REGISTERED" in events
    assert "TRADE_BUY" in events


def test_sns_publish_called_when_enabled(app):
    mock_sns = MagicMock()
    mock_sns.publish.return_value = {"MessageId": "sns-msg-12345"}

    app.config["SNS_ENABLED"] = True
    app.config["SNS_TOPIC_ARN"] = "arn:aws:sns:us-east-1:123456789012:stocker-notifications"

    with app.app_context():
        with patch("backend.services.sns_service.get_sns_client", return_value=mock_sns):
            result = NotificationService.notify_trade(
                {
                    "user_id": "u-1",
                    "username": "sns_tester",
                    "email": "sns@example.com",
                    "cash_balance": 9807.50,
                },
                {
                    "transaction_id": "tx-1",
                    "symbol": "AAPL",
                    "stock_name": "Apple Inc.",
                    "action": "BUY",
                    "quantity": 1,
                    "price": 192.50,
                    "total_amount": 192.50,
                    "timestamp": "2026-12-16T07:00:00+00:00",
                },
            )

    mock_sns.publish.assert_called_once()
    assert result["status"] == "PUBLISHED"
    assert result["channel"] == "aws-sns"
    assert result["message_id"] == "sns-msg-12345"
