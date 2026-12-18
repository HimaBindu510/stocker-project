"""Authentication routes: User registration, login, admin login, and logout."""

from __future__ import annotations

import uuid

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from backend.models.schemas import utc_now_iso
from backend.security import (
    hash_password,
    is_safe_redirect_url,
    require_csrf,
    validate_email,
    validate_password,
    validate_username,
    verify_password,
)
from backend.services.db_service import DatabaseError, get_db
from backend.services.sns_service import NotificationService

auth_bp = Blueprint("auth", __name__)


def _establish_session(user: dict) -> None:
    """Reset session state on authentication to prevent session fixation."""
    csrf_token = session.get("_csrf_token")
    session.clear()
    if csrf_token:
        session["_csrf_token"] = csrf_token
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["role"] = user.get("role", "user")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.current_user:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        require_csrf()
        raw_username = request.form.get("username", "")
        raw_email = request.form.get("email", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        ok_u, username_or_err = validate_username(raw_username)
        ok_e, email_or_err = validate_email(raw_email)
        ok_p, pass_or_err = validate_password(password)

        errors: list[str] = []
        if not ok_u:
            errors.append(username_or_err)
        if not ok_e:
            errors.append(email_or_err)
        if not ok_p:
            errors.append(pass_or_err)
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("auth/register.html", username=raw_username, email=raw_email), 400

        db = get_db()
        if db.get_user_by_email(email_or_err):
            flash("An account with this email already exists.", "danger")
            return render_template("auth/register.html", username=raw_username, email=raw_email), 400

        now = utc_now_iso()
        new_user = {
            "user_id": str(uuid.uuid4()),
            "username": username_or_err,
            "email": email_or_err,
            "password_hash": hash_password(pass_or_err),
            "role": "user",
            "cash_balance": float(current_app.config.get("DEFAULT_STARTING_CASH", 10000.0)),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }

        try:
            created = db.create_user(new_user)
        except DatabaseError as exc:
            flash(str(exc), "danger")
            return render_template("auth/register.html", username=raw_username, email=raw_email), 400

        NotificationService.notify_registration(created)
        _establish_session(created)
        flash(
            f"Welcome to Stocker, {created['username']}! Your account is funded with ${created['cash_balance']:,.2f} simulated cash.",
            "success",
        )
        return redirect(url_for("main.dashboard"))

    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.current_user:
        if g.current_user.get("role") == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        require_csrf()
        raw_email = request.form.get("email", "")
        password = request.form.get("password", "")
        next_url = request.form.get("next") or request.args.get("next")

        ok_e, email_or_err = validate_email(raw_email)
        if not ok_e or not password:
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", email=raw_email), 401

        db = get_db()
        user = db.get_user_by_email(email_or_err)
        if not user or not verify_password(user.get("password_hash", ""), password):
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", email=raw_email), 401

        if not user.get("is_active", True):
            flash("Your account has been deactivated. Contact an administrator.", "danger")
            return render_template("auth/login.html", email=raw_email), 403

        _establish_session(user)
        NotificationService.notify_login(user)
        flash(f"Welcome back, {user['username']}!", "success")

        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        if user.get("role") == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html")


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if g.current_user and g.current_user.get("role") == "admin":
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        require_csrf()
        raw_email = request.form.get("email", "")
        password = request.form.get("password", "")
        next_url = request.form.get("next") or request.args.get("next")

        ok_e, email_or_err = validate_email(raw_email)
        if not ok_e or not password:
            flash("Invalid administrator credentials.", "danger")
            return render_template("auth/admin_login.html", email=raw_email), 401

        db = get_db()
        user = db.get_user_by_email(email_or_err)
        if not user or not verify_password(user.get("password_hash", ""), password):
            flash("Invalid administrator credentials.", "danger")
            return render_template("auth/admin_login.html", email=raw_email), 401

        if user.get("role") != "admin":
            flash("Access denied: Administrator privileges are required.", "danger")
            return render_template("auth/admin_login.html", email=raw_email), 403

        if not user.get("is_active", True):
            flash("Administrator account is inactive.", "danger")
            return render_template("auth/admin_login.html", email=raw_email), 403

        _establish_session(user)
        NotificationService.notify_login(user)
        flash("Signed in to Stocker Admin Console.", "success")

        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("admin.dashboard"))

    return render_template("auth/admin_login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    require_csrf()
    csrf_token = session.get("_csrf_token")
    session.clear()
    if csrf_token:
        session["_csrf_token"] = csrf_token
    flash("You have been logged out securely.", "info")
    return redirect(url_for("auth.login"))
