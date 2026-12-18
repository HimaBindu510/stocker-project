"""JSON API endpoints for interactive charts, live search, trades, and health checks."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from backend.security import (
    login_required,
    require_csrf,
    validate_positive_int,
    validate_stock_symbol,
)
from backend.services.db_service import get_db
from backend.services.trading_service import (
    TradingError,
    build_portfolio_summary,
    execute_buy,
    execute_sell,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "app": "Stocker",
            "storage_backend": current_app.config.get("STORAGE_BACKEND", "local"),
            "sns_enabled": bool(current_app.config.get("SNS_ENABLED", False)),
        }
    )


@api_bp.route("/stocks", methods=["GET"])
@login_required
def list_stocks_api():
    db = get_db()
    query = request.args.get("q", "").strip()
    stocks = db.list_stocks(active_only=True, query=query)
    return jsonify({"stocks": stocks})


@api_bp.route("/stocks/<symbol>", methods=["GET"])
@login_required
def get_stock_api(symbol: str):
    ok, sym_or_err = validate_stock_symbol(symbol)
    if not ok:
        return jsonify({"error": sym_or_err}), 400
    db = get_db()
    stock = db.get_stock(sym_or_err)
    if not stock:
        return jsonify({"error": "Stock not found."}), 404
    return jsonify({"stock": stock})


@api_bp.route("/portfolio", methods=["GET"])
@login_required
def portfolio_api():
    db = get_db()
    summary = build_portfolio_summary(db, g.current_user)
    return jsonify(summary)


@api_bp.route("/trade", methods=["POST"])
@login_required
def trade_api():
    require_csrf()
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip().upper()
    ok_s, sym_or_err = validate_stock_symbol(str(payload.get("symbol", "")))
    ok_q, qty_or_err = validate_positive_int(payload.get("quantity"))

    if action not in {"BUY", "SELL"}:
        return jsonify({"error": "Action must be BUY or SELL."}), 400
    if not ok_s:
        return jsonify({"error": sym_or_err}), 400
    if not ok_q:
        return jsonify({"error": str(qty_or_err)}), 400

    db = get_db()
    try:
        if action == "BUY":
            result = execute_buy(db, g.current_user, sym_or_err, int(qty_or_err))
        else:
            result = execute_sell(db, g.current_user, sym_or_err, int(qty_or_err))
        return jsonify({"status": "success", **result}), 200
    except TradingError as exc:
        return jsonify({"error": str(exc)}), 400
