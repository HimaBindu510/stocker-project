"""Main user-facing trading dashboard, stocks, portfolio, and transaction routes."""

from __future__ import annotations

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from backend.security import (
    is_safe_redirect_url,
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
    simulate_market_tick,
)

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    if g.current_user:
        if g.current_user.get("role") == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("main.dashboard"))
    db = get_db()
    featured_stocks = db.list_stocks(active_only=True)[:4]
    return render_template("index.html", featured_stocks=featured_stocks)


@main_bp.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    summary = build_portfolio_summary(db, g.current_user)
    stocks = db.list_stocks(active_only=True)
    transactions = db.list_user_transactions(g.current_user["user_id"], limit=6)
    owned_map = {h["symbol"]: h["quantity"] for h in summary["holdings"]}

    return render_template(
        "dashboard.html",
        summary=summary,
        stocks=stocks,
        owned_map=owned_map,
        recent_transactions=transactions,
    )


@main_bp.route("/stocks")
@login_required
def stocks():
    db = get_db()
    query = request.args.get("q", "").strip()
    sector = request.args.get("sector", "").strip()

    all_active = db.list_stocks(active_only=True)
    sectors = sorted({s.get("sector", "General") for s in all_active})

    filtered = db.list_stocks(active_only=True, query=query)
    if sector:
        filtered = [s for s in filtered if s.get("sector", "") == sector]

    portfolio = db.get_user_portfolio(g.current_user["user_id"])
    owned_map = {h["symbol"]: int(h["quantity"]) for h in portfolio}

    return render_template(
        "stocks.html",
        stocks=filtered,
        sectors=sectors,
        query=query,
        selected_sector=sector,
        owned_map=owned_map,
    )


@main_bp.route("/stocks/buy", methods=["POST"])
@login_required
def buy_stock():
    require_csrf()
    raw_symbol = request.form.get("symbol", "")
    raw_qty = request.form.get("quantity", "")
    next_url = request.form.get("next")

    ok_s, sym_or_err = validate_stock_symbol(raw_symbol)
    ok_q, qty_or_err = validate_positive_int(raw_qty)

    if not ok_s:
        flash(sym_or_err, "danger")
        return redirect(next_url if is_safe_redirect_url(next_url) else url_for("main.stocks"))
    if not ok_q:
        flash(str(qty_or_err), "danger")
        return redirect(next_url if is_safe_redirect_url(next_url) else url_for("main.stocks"))

    db = get_db()
    try:
        result = execute_buy(db, g.current_user, sym_or_err, int(qty_or_err))
        tx = result["transaction"]
        flash(
            f"Bought {tx['quantity']} share(s) of {tx['symbol']} at ${tx['price']:,.2f} "
            f"(Total: ${tx['total_amount']:,.2f}). Notification {result['notification']['status'].lower()}.",
            "success",
        )
    except TradingError as exc:
        flash(str(exc), "danger")

    if is_safe_redirect_url(next_url):
        return redirect(next_url)
    return redirect(url_for("main.stocks"))


@main_bp.route("/stocks/sell", methods=["POST"])
@login_required
def sell_stock():
    require_csrf()
    raw_symbol = request.form.get("symbol", "")
    raw_qty = request.form.get("quantity", "")
    next_url = request.form.get("next")

    ok_s, sym_or_err = validate_stock_symbol(raw_symbol)
    ok_q, qty_or_err = validate_positive_int(raw_qty)

    if not ok_s:
        flash(sym_or_err, "danger")
        return redirect(next_url if is_safe_redirect_url(next_url) else url_for("main.portfolio"))
    if not ok_q:
        flash(str(qty_or_err), "danger")
        return redirect(next_url if is_safe_redirect_url(next_url) else url_for("main.portfolio"))

    db = get_db()
    try:
        result = execute_sell(db, g.current_user, sym_or_err, int(qty_or_err))
        tx = result["transaction"]
        flash(
            f"Sold {tx['quantity']} share(s) of {tx['symbol']} at ${tx['price']:,.2f} "
            f"(Proceeds: ${tx['total_amount']:,.2f}). Notification {result['notification']['status'].lower()}.",
            "success",
        )
    except TradingError as exc:
        flash(str(exc), "danger")

    if is_safe_redirect_url(next_url):
        return redirect(next_url)
    return redirect(url_for("main.portfolio"))


@main_bp.route("/stocks/simulate-tick", methods=["POST"])
@login_required
def user_simulate_tick():
    require_csrf()
    next_url = request.form.get("next")
    db = get_db()
    updated = simulate_market_tick(db)
    flash(f"Simulated market update applied across {len(updated)} active stocks.", "info")
    if is_safe_redirect_url(next_url):
        return redirect(next_url)
    return redirect(url_for("main.stocks"))


@main_bp.route("/portfolio")
@login_required
def portfolio():
    db = get_db()
    summary = build_portfolio_summary(db, g.current_user)
    return render_template("portfolio.html", summary=summary)


@main_bp.route("/transactions")
@login_required
def transactions():
    db = get_db()
    action_filter = request.args.get("action", "").strip().upper()
    symbol_filter = request.args.get("symbol", "").strip().upper()

    all_tx = db.list_user_transactions(g.current_user["user_id"], limit=200)
    filtered = all_tx
    if action_filter in {"BUY", "SELL"}:
        filtered = [tx for tx in filtered if tx.get("action") == action_filter]
    if symbol_filter:
        filtered = [tx for tx in filtered if symbol_filter in tx.get("symbol", "")]

    return render_template(
        "transactions.html",
        transactions=filtered,
        action_filter=action_filter,
        symbol_filter=symbol_filter,
    )
