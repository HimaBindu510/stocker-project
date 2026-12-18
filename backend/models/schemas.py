"""Domain serialization helpers and DynamoDB Decimal conversions."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def to_dynamodb_types(obj: Any) -> Any:
    """Recursively convert floats to Decimal for boto3 DynamoDB compatibility."""
    if isinstance(obj, float):
        return Decimal(str(round(obj, 4)))
    if isinstance(obj, list):
        return [to_dynamodb_types(item) for item in obj]
    if isinstance(obj, dict):
        return {k: to_dynamodb_types(v) for k, v in obj.items()}
    return obj


def from_dynamodb_types(obj: Any) -> Any:
    """Recursively convert DynamoDB Decimal values into native Python float/int."""
    if isinstance(obj, Decimal):
        if obj == obj.to_integral_value():
            return int(obj)
        return float(obj)
    if isinstance(obj, list):
        return [from_dynamodb_types(item) for item in obj]
    if isinstance(obj, dict):
        return {k: from_dynamodb_types(v) for k, v in obj.items()}
    return obj
