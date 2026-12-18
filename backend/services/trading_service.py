"""Core simulated stock trading and portfolio valuation service."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Any

from backend.models.schemas import utc_now_iso
from backend.services.sns_service import NotificationService


class TradingError(Exception):
    """Raised when a trade violates business or validation rules."""


def _generate_transaction_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def execute_buy(db, user: dict[str, Any], symbol: str, quantity: int) -> dict[str, Any]:
    """Execute a simulated BUY order for an active stock."""
    if quantity <= 0:
        raise TradingError("Quantity must be a positive whole number.")

    stock = db.get_stock(symbol)
    if not stock or not stock.get("is_active", True):
        raise TradingError(f"Stock '{symbol}' is not available for trading.")

    price = round(float(stock["price"]), 2)
    total_cost = round(price * quantity, 2)
    current_cash = round(float(user.get("cash_balance", 0.0)), 2)

    if current_cash < total_cost:
        raise TradingError(
            f"Insufficient cash balance. Required ${total_cost:,.2f}, available ${current_cash:,.2f}."
        )

    new_cash = round(current_cash - total_cost, 2)
    updated_user = db.update_user_cash(user["user_id"], new_cash)

    existing_holding = db.get_holding(user["user_id"], stock["symbol"])
    if existing_holding and int(existing_holding.get("quantity", 0)) > 0:
        old_qty = int(existing_holding["quantity"])
        old_avg = float(existing_holding["avg_purchase_price"])
        new_qty = old_qty + quantity
        new_avg = round(((old_qty * old_avg) + total_cost) / new_qty, 2)
    else:
        new_qty = quantity
        new_avg = price

    holding = {
        "user_id": user["user_id"],
        "symbol": stock["symbol"],
        "quantity": new_qty,
        "avg_purchase_price": new_avg,
        "updated_at": utc_now_iso(),
    }
    db.upsert_holding(holding)

    tx = {
        "user_id": user["user_id"],
        "transaction_id": _generate_transaction_id(),
        "symbol": stock["symbol"],
        "stock_name": stock["name"],
        "action": "BUY",
        "quantity": quantity,
        "price": price,
        "total_amount": total_cost,
        "timestamp": utc_now_iso(),
    }
    db.create_transaction(tx)
    notification = NotificationService.notify_trade(updated_user, tx)

    return {
        "transaction": tx,
        "holding": holding,
        "cash_balance": updated_user["cash_balance"],
        "notification": notification,
    }


def execute_sell(db, user: dict[str, Any], symbol: str, quantity: int) -> dict[str, Any]:
    """Execute a simulated SELL order for owned shares."""
    if quantity <= 0:
        raise TradingError("Quantity must be a positive whole number.")

    stock = db.get_stock(symbol)
    if not stock:
        raise TradingError(f"Stock '{symbol}' was not found.")

    holding = db.get_holding(user["user_id"], stock["symbol"])
    owned_qty = int(holding.get("quantity", 0)) if holding else 0
    if owned_qty < quantity:
        raise TradingError(
            f"Insufficient shares of {stock['symbol']}. Owned: {owned_qty}, requested: {quantity}."
        )

    price = round(float(stock["price"]), 2)
    total_proceeds = round(price * quantity, 2)
    current_cash = round(float(user.get("cash_balance", 0.0)), 2)
    new_cash = round(current_cash + total_proceeds, 2)

    updated_user = db.update_user_cash(user["user_id"], new_cash)

    remaining_qty = owned_qty - quantity
    if remaining_qty == 0:
        db.delete_holding(user["user_id"], stock["symbol"])
        updated_holding = None
    else:
        updated_holding = {
            "user_id": user["user_id"],
            "symbol": stock["symbol"],
            "quantity": remaining_qty,
            "avg_purchase_price": round(float(holding["avg_purchase_price"]), 2),
            "updated_at": utc_now_iso(),
        }
        db.upsert_holding(updated_holding)

    tx = {
        "user_id": user["user_id"],
        "transaction_id": _generate_transaction_id(),
        "symbol": stock["symbol"],
        "stock_name": stock["name"],
        "action": "SELL",
        "quantity": quantity,
        "price": price,
        "total_amount": total_proceeds,
        "timestamp": utc_now_iso(),
    }
    db.create_transaction(tx)
    notification = NotificationService.notify_trade(updated_user, tx)

    return {
        "transaction": tx,
        "holding": updated_holding,
        "cash_balance": updated_user["cash_balance"],
        "notification": notification,
    }


def build_portfolio_summary(db, user: dict[str, Any]) -> dict[str, Any]:
    """Calculate live portfolio valuation, P&L, and allocation breakdown."""
    raw_holdings = db.get_user_portfolio(user["user_id"])
    stocks_map = {s["symbol"]: s for s in db.list_stocks(active_only=False)}

    enriched: list[dict[str, Any]] = []
    holdings_value = 0.0
    total_cost_basis = 0.0

    for h in raw_holdings:
        qty = int(h.get("quantity", 0))
        if qty <= 0:
            continue
        sym = h["symbol"]
        stock = stocks_map.get(sym, {})
        current_price = round(float(stock.get("price", h["avg_purchase_price"])), 2)
        avg_price = round(float(h["avg_purchase_price"]), 2)
        cost_basis = round(avg_price * qty, 2)
        market_value = round(current_price * qty, 2)
        unrealized_pl = round(market_value - cost_basis, 2)
        unrealized_pl_pct = (
            round((unrealized_pl / cost_basis) * 100, 2) if cost_basis > 0 else 0.0
        )

        holdings_value += market_value
        total_cost_basis += cost_basis

        enriched.append(
            {
                "symbol": sym,
                "name": stock.get("name", sym),
                "sector": stock.get("sector", "General"),
                "quantity": qty,
                "avg_purchase_price": avg_price,
                "current_price": current_price,
                "cost_basis": cost_basis,
                "market_value": market_value,
                "unrealized_pl": unrealized_pl,
                "unrealized_pl_pct": unrealized_pl_pct,
                "is_active": stock.get("is_active", True),
            }
        )

    holdings_value = round(holdings_value, 2)
    total_cost_basis = round(total_cost_basis, 2)
    cash_balance = round(float(user.get("cash_balance", 0.0)), 2)
    net_worth = round(cash_balance + holdings_value, 2)
    total_pl = round(holdings_value - total_cost_basis, 2)
    total_pl_pct = (
        round((total_pl / total_cost_basis) * 100, 2) if total_cost_basis > 0 else 0.0
    )

    for item in enriched:
        item["allocation_pct"] = (
            round((item["market_value"] / holdings_value) * 100, 2)
            if holdings_value > 0
            else 0.0
        )

    return {
        "holdings": enriched,
        "cash_balance": cash_balance,
        "holdings_value": holdings_value,
        "total_cost_basis": total_cost_basis,
        "total_unrealized_pl": total_pl,
        "total_unrealized_pl_pct": total_pl_pct,
        "net_worth": net_worth,
    }


def simulate_market_tick(db) -> list[dict[str, Any]]:
    """Apply a realistic mock price movement (±2.5%) across active stocks."""
    stocks = db.list_stocks(active_only=True)
    updated: list[dict[str, Any]] = []
    for stock in stocks:
        old_price = float(stock["price"])
        delta_pct = random.uniform(-0.025, 0.025)
        new_price = max(1.0, round(old_price * (1.0 + delta_pct), 2))
        history = list(stock.get("price_history") or [old_price])
        history.append(new_price)
        history = history[-20:]
        result = db.update_stock(
            stock["symbol"],
            {
                "previous_close": round(old_price, 2),
                "price": new_price,
                "price_history": history,
            },
        )
        updated.append(result)
    return updated
