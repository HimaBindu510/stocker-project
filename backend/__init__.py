"""Flask application factory for Stocker."""

from __future__ import annotations

import uuid
from pathlib import Path

import click
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

from backend.config import Config
from backend.models.schemas import utc_now_iso
from backend.routes.admin import admin_bp
from backend.routes.api import api_bp
from backend.routes.auth import auth_bp
from backend.routes.main import main_bp
from backend.security import (
    generate_csrf_token,
    hash_password,
    validate_email,
    validate_password,
    validate_username,
)
from backend.services.db_service import get_db
from backend.services.seed_service import seed_initial_data


def create_app(config_object: object = Config) -> Flask:
    """Create and configure the Stocker Flask application."""
    base_dir = Path(__file__).resolve().parent.parent
    template_dir = base_dir / "frontend" / "templates"
    static_dir = base_dir / "frontend" / "static"

    app = Flask(
        __name__,
        template_folder=str(template_dir),
        static_folder=str(static_dir),
    )
    app.config.from_object(config_object)

    # Support HTTPS reverse proxy headers (Nginx on AWS EC2)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)

    @app.before_request
    def load_current_user() -> None:
        g.current_user = None
        user_id = session.get("user_id")
        if user_id:
            db = get_db()
            user = db.get_user_by_id(user_id)
            if user and user.get("is_active", True):
                g.current_user = user
            else:
                session.clear()

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.context_processor
    def inject_template_globals():
        return {
            "csrf_token": generate_csrf_token,
            "current_user": getattr(g, "current_user", None),
            "storage_backend": app.config.get("STORAGE_BACKEND", "local"),
            "sns_enabled": app.config.get("SNS_ENABLED", False),
        }

    # Error Handlers
    def _error_response(code: int, title: str, message: str):
        if request.path.startswith("/api/"):
            return jsonify({"error": message, "status_code": code}), code
        return render_template("errors/error.html", code=code, title=title, message=message), code

    @app.errorhandler(400)
    def bad_request(err):
        return _error_response(400, "Bad Request", getattr(err, "description", "Invalid request."))

    @app.errorhandler(403)
    def forbidden(err):
        return _error_response(
            403,
            "Access Denied",
            "You do not have permission to access this resource.",
        )

    @app.errorhandler(404)
    def not_found(err):
        return _error_response(404, "Page Not Found", "The requested page could not be found.")

    @app.errorhandler(500)
    def internal_error(err):
        return _error_response(
            500,
            "Internal Server Error",
            "An unexpected error occurred. Please try again later.",
        )

    # CLI command to securely create an administrator without hardcoding passwords
    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin_cmd(username: str, email: str, password: str) -> None:
        """Create an administrator account in the configured database."""
        ok_u, u_val = validate_username(username)
        ok_e, e_val = validate_email(email)
        ok_p, p_val = validate_password(password)
        if not (ok_u and ok_e and ok_p):
            for ok, msg in [(ok_u, u_val), (ok_e, e_val), (ok_p, p_val)]:
                if not ok:
                    click.echo(f"Error: {msg}", err=True)
            raise SystemExit(1)

        db = get_db()
        if db.get_user_by_email(e_val):
            click.echo(f"Error: Email {e_val} already exists.", err=True)
            raise SystemExit(1)

        now = utc_now_iso()
        db.create_user(
            {
                "user_id": str(uuid.uuid4()),
                "username": u_val,
                "email": e_val,
                "password_hash": hash_password(p_val),
                "role": "admin",
                "cash_balance": float(app.config.get("DEFAULT_STARTING_CASH", 10000.0)),
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        )
        click.echo(f"Admin user '{u_val}' ({e_val}) created successfully.")

    @app.cli.command("seed-stocks")
    def seed_stocks_cmd() -> None:
        """Seed initial mock stocks into the configured database."""
        db = get_db()
        seed_initial_data(db)
        click.echo("Initial mock stock catalog seeded.")

    with app.app_context():
        if not app.config.get("TESTING", False):
            try:
                seed_initial_data(get_db())
            except Exception as exc:  # pragma: no cover - avoids crash if DynamoDB tables aren't created yet
                app.logger.warning("Skipping auto-seed during startup: %s", exc)

    return app
