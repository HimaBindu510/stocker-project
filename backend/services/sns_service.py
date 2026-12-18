"""Amazon SNS email notification service with Local Development logging fallback."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
from flask import current_app

from backend.models.schemas import utc_now_iso
from backend.services.aws_client import get_sns_client

logger = logging.getLogger(__name__)


class NotificationService:
    """Dispatches account and transaction email notifications via Amazon SNS or local log."""

    @staticmethod
    def _write_local_log(entry: dict[str, Any]) -> None:
        log_path = Path(current_app.config["LOCAL_SNS_LOG_PATH"])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    @classmethod
    def send_notification(
        cls,
        *,
        recipient_email: str,
        subject: str,
        message: str,
        event_type: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Publish an email notification via AWS SNS (when enabled) and/or log locally."""
        entry: dict[str, Any] = {
            "timestamp": utc_now_iso(),
            "event_type": event_type,
            "recipient_email": recipient_email,
            "subject": subject,
            "message": message,
            "metadata": metadata or {},
            "channel": "local-log",
            "status": "LOGGED",
        }

        sns_enabled = current_app.config.get("SNS_ENABLED", False)
        topic_arn = current_app.config.get("SNS_TOPIC_ARN", "")

        if sns_enabled and topic_arn:
            try:
                sns = get_sns_client()
                response = sns.publish(
                    TopicArn=topic_arn,
                    Subject=subject[:100],
                    Message=f"Recipient: {recipient_email}\n\n{message}",
                    MessageAttributes={
                        "event_type": {
                            "DataType": "String",
                            "StringValue": event_type,
                        },
                        "recipient_email": {
                            "DataType": "String",
                            "StringValue": recipient_email,
                        },
                    },
                )
                entry["channel"] = "aws-sns"
                entry["status"] = "PUBLISHED"
                entry["message_id"] = response.get("MessageId")
            except (ClientError, BotoCoreError) as exc:
                logger.warning("SNS publish failed; falling back to local log: %s", exc)
                entry["channel"] = "aws-sns-fallback"
                entry["status"] = "ERROR_FALLBACK"
                entry["error"] = str(exc)

        cls._write_local_log(entry)
        return entry

    @classmethod
    def notify_registration(cls, user: dict[str, Any]) -> dict[str, Any]:
        return cls.send_notification(
            recipient_email=user["email"],
            subject="Welcome to Stocker – Account Created",
            message=(
                f"Hello {user['username']},\n\n"
                f"Your Stocker trading account has been created successfully.\n"
                f"Starting simulated cash balance: ${user['cash_balance']:,.2f}\n\n"
                "Note: Stocker uses simulated trades for educational demonstration only."
            ),
            event_type="ACCOUNT_REGISTERED",
            metadata={"user_id": user["user_id"]},
        )

    @classmethod
    def notify_login(cls, user: dict[str, Any]) -> dict[str, Any]:
        return cls.send_notification(
            recipient_email=user["email"],
            subject="Stocker Security Alert – New Sign-In",
            message=(
                f"Hello {user['username']},\n\n"
                "A sign-in to your Stocker account just occurred.\n"
                "If this was not you, please change your password immediately."
            ),
            event_type="ACCOUNT_LOGIN",
            metadata={"user_id": user["user_id"]},
        )

    @classmethod
    def notify_trade(cls, user: dict[str, Any], transaction: dict[str, Any]) -> dict[str, Any]:
        action = transaction["action"]
        symbol = transaction["symbol"]
        qty = transaction["quantity"]
        price = transaction["price"]
        total = transaction["total_amount"]
        return cls.send_notification(
            recipient_email=user["email"],
            subject=f"Stocker Trade Confirmation – {action} {qty} {symbol}",
            message=(
                f"Hello {user['username']},\n\n"
                f"Your simulated {action} order has been executed:\n"
                f"- Stock: {transaction['stock_name']} ({symbol})\n"
                f"- Quantity: {qty}\n"
                f"- Execution Price: ${price:,.2f}\n"
                f"- Total Amount: ${total:,.2f}\n"
                f"- Remaining Cash Balance: ${user['cash_balance']:,.2f}\n"
                f"- Transaction ID: {transaction['transaction_id']}\n"
                f"- Timestamp (UTC): {transaction['timestamp']}\n"
            ),
            event_type=f"TRADE_{action}",
            metadata={
                "user_id": user["user_id"],
                "transaction_id": transaction["transaction_id"],
                "symbol": symbol,
            },
        )
