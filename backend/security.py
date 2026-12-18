"""Security utilities: password hashing, CSRF protection, input validation, and RBAC."""

from __future__ import annotations

import hmac
import re
import secrets
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, current_app, flash, g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,30}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
SYMBOL_RE = re.compile(r"^[A-Z0-9.-]{1,10}$")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug's strong cryptographic hash."""
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    if not password_hash or not password:
        return False
    return check_password_hash(password_hash, password)


def generate_csrf_token() -> str:
    """Return the session CSRF token, generating one if absent."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_token(submitted_token: str | None) -> bool:
    """Validate a submitted CSRF token against the session token in constant time."""
    if current_app.config.get("WTF_CSRF_ENABLED") is False:
        return True
    expected = session.get("_csrf_token")
    if not expected or not submitted_token:
        return False
    return hmac.compare_digest(str(expected), str(submitted_token))


def require_csrf() -> None:
    """Abort with 400 if a state-changing request lacks a valid CSRF token."""
    token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not token and request.is_json:
        payload = request.get_json(silent=True) or {}
        token = payload.get("csrf_token")
    if not validate_csrf_token(token):
        if request.path.startswith("/api/"):
            abort(400, description="Invalid or missing CSRF token.")
        flash("Your security session expired. Please try again.", "danger")
        abort(400, description="Invalid or missing CSRF token.")


def validate_username(username: str) -> tuple[bool, str]:
    cleaned = (username or "").strip()
    if not USERNAME_RE.match(cleaned):
        return False, "Username must be 3-30 characters using letters, numbers, '_' or '-'."
    return True, cleaned


def validate_email(email: str) -> tuple[bool, str]:
    cleaned = (email or "").strip().lower()
    if len(cleaned) > 120 or not EMAIL_RE.match(cleaned):
        return False, "Please provide a valid email address."
    return True, cleaned


def validate_password(password: str) -> tuple[bool, str]:
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password must be 128 characters or fewer."
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return False, "Password must contain at least one letter and one number."
    return True, password


def validate_stock_symbol(symbol: str) -> tuple[bool, str]:
    cleaned = (symbol or "").strip().upper()
    if not SYMBOL_RE.match(cleaned):
        return False, "Stock symbol must be 1-10 uppercase letters, digits, '.' or '-'."
    return True, cleaned


def validate_positive_int(raw_value: object, max_value: int = 1_000_000) -> tuple[bool, int | str]:
    try:
        val = int(str(raw_value).strip())
    except (TypeError, ValueError):
        return False, "Quantity must be a whole number."
    if val <= 0 or val > max_value:
        return False, f"Quantity must be between 1 and {max_value:,}."
    return True, val


def validate_positive_float(raw_value: object, max_value: float = 1_000_000.0) -> tuple[bool, float | str]:
    try:
        val = round(float(str(raw_value).strip()), 2)
    except (TypeError, ValueError):
        return False, "Amount must be a valid number."
    if val <= 0 or val > max_value:
        return False, f"Amount must be greater than 0 and at most {max_value:,.2f}."
    return True, val


def is_safe_redirect_url(target: str | None) -> bool:
    """Prevent open redirect attacks by ensuring target stays on the same host."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def login_required(view):
    """Require an authenticated active user session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user = getattr(g, "current_user", None)
        if not user or not user.get("is_active", True):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """Require an authenticated user with the 'admin' role."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user = getattr(g, "current_user", None)
        if not user or not user.get("is_active", True):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin authentication required."}), 401
            flash("Please log in with an administrator account.", "warning")
            return redirect(url_for("auth.admin_login", next=request.path))
        if user.get("role") != "admin":
            if request.path.startswith("/api/"):
                return jsonify({"error": "Administrator privileges required."}), 403
            abort(403)
        return view(*args, **kwargs)

    return wrapped
