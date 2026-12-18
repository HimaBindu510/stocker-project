"""Data repository layer supporting Local Development Mode and Amazon DynamoDB."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from flask import current_app

from backend.models.schemas import from_dynamodb_types, to_dynamodb_types, utc_now_iso
from backend.services.aws_client import get_dynamodb_resource


class DatabaseError(Exception):
    """Raised when a persistence operation fails."""


class LocalJSONRepository:
    """Thread-safe local JSON repository mirroring the 4 DynamoDB tables."""

    def __init__(self, db_path: str) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._ensure_file()

    def _ensure_file(self) -> None:
        with self._lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            if not self.db_path.exists():
                initial = {
                    "users": {},
                    "stocks": {},
                    "portfolios": {},
                    "transactions": {},
                }
                self.db_path.write_text(json.dumps(initial, indent=2), encoding="utf-8")

    def _read(self) -> dict[str, Any]:
        self._ensure_file()
        raw = self.db_path.read_text(encoding="utf-8")
        return json.loads(raw)

    def _write(self, data: dict[str, Any]) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    # ---- Users ----
    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            data = self._read()
            user = data["users"].get(user_id)
            return dict(user) if user else None

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        target = email.strip().lower()
        with self._lock:
            data = self._read()
            for user in data["users"].values():
                if user.get("email", "").lower() == target:
                    return dict(user)
            return None

    def create_user(self, user: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            email = user["email"].strip().lower()
            for existing in data["users"].values():
                if existing.get("email", "").lower() == email:
                    raise DatabaseError("Email is already registered.")
            record = dict(user)
            record["email"] = email
            data["users"][record["user_id"]] = record
            self._write(data)
            return dict(record)

    def update_user_cash(self, user_id: str, new_cash_balance: float) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            user = data["users"].get(user_id)
            if not user:
                raise DatabaseError("User not found.")
            user["cash_balance"] = round(float(new_cash_balance), 2)
            user["updated_at"] = utc_now_iso()
            self._write(data)
            return dict(user)

    def list_users(self) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read()
            return [dict(u) for u in data["users"].values()]

    # ---- Stocks ----
    def list_stocks(self, active_only: bool = False, query: str = "") -> list[dict[str, Any]]:
        q = (query or "").strip().lower()
        with self._lock:
            data = self._read()
            items = []
            for stock in data["stocks"].values():
                if active_only and not stock.get("is_active", True):
                    continue
                if q:
                    haystack = f"{stock.get('symbol', '')} {stock.get('name', '')} {stock.get('sector', '')}".lower()
                    if q not in haystack:
                        continue
                items.append(dict(stock))
            items.sort(key=lambda s: s["symbol"])
            return items

    def get_stock(self, symbol: str) -> dict[str, Any] | None:
        sym = symbol.strip().upper()
        with self._lock:
            data = self._read()
            stock = data["stocks"].get(sym)
            return dict(stock) if stock else None

    def put_stock(self, stock: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            record = dict(stock)
            record["symbol"] = record["symbol"].strip().upper()
            data["stocks"][record["symbol"]] = record
            self._write(data)
            return dict(record)

    def update_stock(self, symbol: str, updates: dict[str, Any]) -> dict[str, Any]:
        sym = symbol.strip().upper()
        with self._lock:
            data = self._read()
            stock = data["stocks"].get(sym)
            if not stock:
                raise DatabaseError(f"Stock {sym} not found.")
            stock.update(updates)
            stock["updated_at"] = utc_now_iso()
            self._write(data)
            return dict(stock)

    # ---- Portfolios ----
    def get_user_portfolio(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read()
            user_holdings = data["portfolios"].get(user_id, {})
            items = [dict(h) for h in user_holdings.values() if int(h.get("quantity", 0)) > 0]
            items.sort(key=lambda h: h["symbol"])
            return items

    def get_holding(self, user_id: str, symbol: str) -> dict[str, Any] | None:
        sym = symbol.strip().upper()
        with self._lock:
            data = self._read()
            holding = data["portfolios"].get(user_id, {}).get(sym)
            return dict(holding) if holding else None

    def upsert_holding(self, holding: dict[str, Any]) -> dict[str, Any]:
        user_id = holding["user_id"]
        sym = holding["symbol"].strip().upper()
        with self._lock:
            data = self._read()
            data["portfolios"].setdefault(user_id, {})
            record = dict(holding)
            record["symbol"] = sym
            data["portfolios"][user_id][sym] = record
            self._write(data)
            return dict(record)

    def delete_holding(self, user_id: str, symbol: str) -> None:
        sym = symbol.strip().upper()
        with self._lock:
            data = self._read()
            if user_id in data["portfolios"] and sym in data["portfolios"][user_id]:
                del data["portfolios"][user_id][sym]
                self._write(data)

    # ---- Transactions ----
    def create_transaction(self, tx: dict[str, Any]) -> dict[str, Any]:
        user_id = tx["user_id"]
        with self._lock:
            data = self._read()
            data["transactions"].setdefault(user_id, [])
            record = dict(tx)
            data["transactions"][user_id].append(record)
            self._write(data)
            return dict(record)

    def list_user_transactions(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read()
            items = [dict(tx) for tx in data["transactions"].get(user_id, [])]
            items.sort(key=lambda tx: tx.get("timestamp", ""), reverse=True)
            return items[:limit]

    def list_all_transactions(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read()
            all_tx: list[dict[str, Any]] = []
            for txs in data["transactions"].values():
                all_tx.extend(dict(tx) for tx in txs)
            all_tx.sort(key=lambda tx: tx.get("timestamp", ""), reverse=True)
            return all_tx[:limit]


class DynamoDBRepository:
    """Amazon DynamoDB / DynamoDB Local repository backed by boto3."""

    def __init__(self) -> None:
        self.dynamodb = get_dynamodb_resource()
        self.users_table = self.dynamodb.Table(current_app.config["DYNAMODB_USERS_TABLE"])
        self.stocks_table = self.dynamodb.Table(current_app.config["DYNAMODB_STOCKS_TABLE"])
        self.portfolios_table = self.dynamodb.Table(
            current_app.config["DYNAMODB_PORTFOLIOS_TABLE"]
        )
        self.transactions_table = self.dynamodb.Table(
            current_app.config["DYNAMODB_TRANSACTIONS_TABLE"]
        )

    # ---- Users ----
    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        try:
            resp = self.users_table.get_item(Key={"user_id": user_id})
            item = resp.get("Item")
            return from_dynamodb_types(item) if item else None
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB get_user_by_id failed: {exc}") from exc

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        target = email.strip().lower()
        try:
            resp = self.users_table.query(
                IndexName="email-index",
                KeyConditionExpression=Key("email").eq(target),
                Limit=1,
            )
            items = resp.get("Items", [])
            return from_dynamodb_types(items[0]) if items else None
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB get_user_by_email failed: {exc}") from exc

    def create_user(self, user: dict[str, Any]) -> dict[str, Any]:
        if self.get_user_by_email(user["email"]):
            raise DatabaseError("Email is already registered.")
        record = dict(user)
        record["email"] = record["email"].strip().lower()
        try:
            self.users_table.put_item(
                Item=to_dynamodb_types(record),
                ConditionExpression="attribute_not_exists(user_id)",
            )
            return record
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB create_user failed: {exc}") from exc

    def update_user_cash(self, user_id: str, new_cash_balance: float) -> dict[str, Any]:
        now = utc_now_iso()
        try:
            resp = self.users_table.update_item(
                Key={"user_id": user_id},
                UpdateExpression="SET cash_balance = :cb, updated_at = :ua",
                ExpressionAttributeValues=to_dynamodb_types(
                    {":cb": round(float(new_cash_balance), 2), ":ua": now}
                ),
                ReturnValues="ALL_NEW",
            )
            return from_dynamodb_types(resp["Attributes"])
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB update_user_cash failed: {exc}") from exc

    def list_users(self) -> list[dict[str, Any]]:
        try:
            resp = self.users_table.scan()
            return [from_dynamodb_types(i) for i in resp.get("Items", [])]
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB list_users failed: {exc}") from exc

    # ---- Stocks ----
    def list_stocks(self, active_only: bool = False, query: str = "") -> list[dict[str, Any]]:
        q = (query or "").strip().lower()
        try:
            resp = self.stocks_table.scan()
            items = [from_dynamodb_types(i) for i in resp.get("Items", [])]
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB list_stocks failed: {exc}") from exc

        filtered = []
        for stock in items:
            if active_only and not stock.get("is_active", True):
                continue
            if q:
                haystack = f"{stock.get('symbol', '')} {stock.get('name', '')} {stock.get('sector', '')}".lower()
                if q not in haystack:
                    continue
            filtered.append(stock)
        filtered.sort(key=lambda s: s["symbol"])
        return filtered

    def get_stock(self, symbol: str) -> dict[str, Any] | None:
        sym = symbol.strip().upper()
        try:
            resp = self.stocks_table.get_item(Key={"symbol": sym})
            item = resp.get("Item")
            return from_dynamodb_types(item) if item else None
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB get_stock failed: {exc}") from exc

    def put_stock(self, stock: dict[str, Any]) -> dict[str, Any]:
        record = dict(stock)
        record["symbol"] = record["symbol"].strip().upper()
        try:
            self.stocks_table.put_item(Item=to_dynamodb_types(record))
            return record
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB put_stock failed: {exc}") from exc

    def update_stock(self, symbol: str, updates: dict[str, Any]) -> dict[str, Any]:
        sym = symbol.strip().upper()
        existing = self.get_stock(sym)
        if not existing:
            raise DatabaseError(f"Stock {sym} not found.")
        existing.update(updates)
        existing["updated_at"] = utc_now_iso()
        return self.put_stock(existing)

    # ---- Portfolios ----
    def get_user_portfolio(self, user_id: str) -> list[dict[str, Any]]:
        try:
            resp = self.portfolios_table.query(
                KeyConditionExpression=Key("user_id").eq(user_id)
            )
            items = [
                from_dynamodb_types(i)
                for i in resp.get("Items", [])
                if int(i.get("quantity", 0)) > 0
            ]
            items.sort(key=lambda h: h["symbol"])
            return items
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB get_user_portfolio failed: {exc}") from exc

    def get_holding(self, user_id: str, symbol: str) -> dict[str, Any] | None:
        sym = symbol.strip().upper()
        try:
            resp = self.portfolios_table.get_item(Key={"user_id": user_id, "symbol": sym})
            item = resp.get("Item")
            return from_dynamodb_types(item) if item else None
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB get_holding failed: {exc}") from exc

    def upsert_holding(self, holding: dict[str, Any]) -> dict[str, Any]:
        record = dict(holding)
        record["symbol"] = record["symbol"].strip().upper()
        try:
            self.portfolios_table.put_item(Item=to_dynamodb_types(record))
            return record
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB upsert_holding failed: {exc}") from exc

    def delete_holding(self, user_id: str, symbol: str) -> None:
        sym = symbol.strip().upper()
        try:
            self.portfolios_table.delete_item(Key={"user_id": user_id, "symbol": sym})
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB delete_holding failed: {exc}") from exc

    # ---- Transactions ----
    def create_transaction(self, tx: dict[str, Any]) -> dict[str, Any]:
        try:
            self.transactions_table.put_item(Item=to_dynamodb_types(tx))
            return dict(tx)
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB create_transaction failed: {exc}") from exc

    def list_user_transactions(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        try:
            resp = self.transactions_table.query(
                KeyConditionExpression=Key("user_id").eq(user_id),
                ScanIndexForward=False,
                Limit=limit,
            )
            return [from_dynamodb_types(i) for i in resp.get("Items", [])]
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB list_user_transactions failed: {exc}") from exc

    def list_all_transactions(self, limit: int = 100) -> list[dict[str, Any]]:
        try:
            resp = self.transactions_table.scan(Limit=limit)
            items = [from_dynamodb_types(i) for i in resp.get("Items", [])]
            items.sort(key=lambda tx: tx.get("timestamp", ""), reverse=True)
            return items[:limit]
        except ClientError as exc:
            raise DatabaseError(f"DynamoDB list_all_transactions failed: {exc}") from exc


def get_db():
    """Return the configured repository instance for the current Flask app."""
    backend = current_app.config.get("STORAGE_BACKEND", "local")
    if backend == "dynamodb":
        return DynamoDBRepository()
    return LocalJSONRepository(current_app.config["LOCAL_DB_PATH"])
