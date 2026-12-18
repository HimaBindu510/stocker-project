"""Admin console routes: add, edit, activate/deactivate, and manage stocks."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from backend.models.schemas import utc_now_iso
from backend.security import (
    admin_required,
    require_csrf,
    validate_positive_float,
    validate_stock_symbol,
)
from backend.services.db_service import get_db
from backend.services.trading_service import simulate_market_tick

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/")
@admin_required
def dashboard():
    db = get_db()
    query = request.args.get("q", "").strip()
    stocks = db.list_stocks(active_only=False, query=query)
    users = db.list_users()
    recent_tx = db.list_all_transactions(limit=15)

    active_count = sum(1 for s in stocks if s.get("is_active", True))
    stats = {
        "total_stocks": len(stocks),
        "active_stocks": active_count,
        "inactive_stocks": len(stocks) - active_count,
        "total_users": len(users),
        "recent_trades": len(recent_tx),
    }

    return render_template(
        "admin/dashboard.html",
        stocks=stocks,
        stats=stats,
        recent_transactions=recent_tx,
        query=query,
    )


@admin_bp.route("/stocks/add", methods=["GET", "POST"])
@admin_required
def add_stock():
    if request.method == "POST":
        require_csrf()
        raw_symbol = request.form.get("symbol", "")
        name = request.form.get("name", "").strip()
        sector = request.form.get("sector", "").strip() or "General"
        raw_price = request.form.get("price", "")
        description = request.form.get("description", "").strip()

        ok_s, sym_or_err = validate_stock_symbol(raw_symbol)
        ok_p, price_or_err = validate_positive_float(raw_price, max_value=100_000.0)

        errors: list[str] = []
        if not ok_s:
            errors.append(sym_or_err)
        if not name or len(name) > 100:
            errors.append("Company name is required (max 100 characters).")
        if not ok_p:
            errors.append(str(price_or_err))
        if len(sector) > 60:
            errors.append("Sector must be 60 characters or fewer.")
        if len(description) > 300:
            errors.append("Description must be 300 characters or fewer.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "admin/stock_form.html",
                mode="add",
                form_data=request.form,
            ), 400

        db = get_db()
        if db.get_stock(sym_or_err):
            flash(f"Stock symbol '{sym_or_err}' already exists.", "danger")
            return render_template("admin/stock_form.html", mode="add", form_data=request.form), 400

        price = float(price_or_err)
        now = utc_now_iso()
        record = {
            "symbol": sym_or_err,
            "name": name,
            "sector": sector,
            "price": price,
            "previous_close": price,
            "description": description or f"{name} simulated equity listing.",
            "price_history": [price],
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        db.put_stock(record)
        flash(f"Added stock {record['symbol']} ({record['name']}) at ${price:,.2f}.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/stock_form.html", mode="add", form_data={})


@admin_bp.route("/stocks/<symbol>/edit", methods=["GET", "POST"])
@admin_required
def edit_stock(symbol: str):
    ok_s, sym_or_err = validate_stock_symbol(symbol)
    if not ok_s:
        flash(sym_or_err, "danger")
        return redirect(url_for("admin.dashboard"))

    db = get_db()
    stock = db.get_stock(sym_or_err)
    if not stock:
        flash(f"Stock '{sym_or_err}' not found.", "danger")
        return redirect(url_for("admin.dashboard")), 404

    if request.method == "POST":
        require_csrf()
        name = request.form.get("name", "").strip()
        sector = request.form.get("sector", "").strip() or "General"
        raw_price = request.form.get("price", "")
        description = request.form.get("description", "").strip()
        is_active = request.form.get("is_active") == "on"

        ok_p, price_or_err = validate_positive_float(raw_price, max_value=100_000.0)
        errors: list[str] = []
        if not name or len(name) > 100:
            errors.append("Company name is required (max 100 characters).")
        if not ok_p:
            errors.append(str(price_or_err))

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "admin/stock_form.html",
                mode="edit",
                stock=stock,
                form_data=request.form,
            ), 400

        new_price = float(price_or_err)
        old_price = float(stock["price"])
        history = list(stock.get("price_history") or [old_price])
        updates: dict = {
            "name": name,
            "sector": sector,
            "description": description or stock.get("description", ""),
            "is_active": is_active,
        }
        if new_price != old_price:
            history.append(new_price)
            updates["previous_close"] = round(old_price, 2)
            updates["price"] = new_price
            updates["price_history"] = history[-20:]

        db.update_stock(sym_or_err, updates)
        flash(f"Updated stock {sym_or_err} successfully.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/stock_form.html", mode="edit", stock=stock, form_data=stock)


@admin_bp.route("/stocks/<symbol>/toggle", methods=["POST"])
@admin_required
def toggle_stock(symbol: str):
    require_csrf()
    ok_s, sym_or_err = validate_stock_symbol(symbol)
    if not ok_s:
        flash(sym_or_err, "danger")
        return redirect(url_for("admin.dashboard"))

    db = get_db()
    stock = db.get_stock(sym_or_err)
    if not stock:
        flash(f"Stock '{sym_or_err}' not found.", "danger")
        return redirect(url_for("admin.dashboard")), 404

    new_status = not bool(stock.get("is_active", True))
    db.update_stock(sym_or_err, {"is_active": new_status})
    label = "activated" if new_status else "deactivated"
    flash(f"Stock {sym_or_err} has been {label}.", "info")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/stocks/simulate-tick", methods=["POST"])
@admin_required
def admin_simulate_tick():
    require_csrf()
    db = get_db()
    updated = simulate_market_tick(db)
    flash(f"Simulated price tick applied to {len(updated)} active stocks.", "info")
    return redirect(url_for("admin.dashboard"))
