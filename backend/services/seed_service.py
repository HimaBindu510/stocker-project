"""Initial stock catalog seeding and safe optional dev admin creation."""

from __future__ import annotations

import uuid
from typing import Any

from flask import current_app

from backend.models.schemas import utc_now_iso
from backend.security import hash_password

DEFAULT_STOCKS: list[dict[str, Any]] = [
    {
        "symbol": "AAPL",
        "name": "Apple Inc.",
        "sector": "Technology",
        "price": 192.50,
        "previous_close": 189.80,
        "description": "Consumer electronics, software, and cloud services.",
        "price_history": [182.4, 184.1, 183.5, 185.9, 187.2, 186.8, 188.4, 189.1, 190.2, 189.8, 191.3, 192.5],
    },
    {
        "symbol": "MSFT",
        "name": "Microsoft Corporation",
        "sector": "Technology",
        "price": 428.10,
        "previous_close": 424.00,
        "description": "Enterprise software, Azure cloud platform, and AI infrastructure.",
        "price_history": [410.0, 412.5, 415.2, 414.0, 418.6, 420.1, 419.4, 422.8, 423.5, 424.0, 426.2, 428.1],
    },
    {
        "symbol": "GOOGL",
        "name": "Alphabet Inc.",
        "sector": "Technology",
        "price": 176.40,
        "previous_close": 174.90,
        "description": "Search, digital advertising, YouTube, and Google Cloud.",
        "price_history": [168.0, 169.5, 171.2, 170.8, 172.0, 173.4, 172.9, 174.1, 175.3, 174.9, 175.8, 176.4],
    },
    {
        "symbol": "AMZN",
        "name": "Amazon.com Inc.",
        "sector": "Consumer Cyclical",
        "price": 188.75,
        "previous_close": 186.20,
        "description": "Global e-commerce and AWS cloud computing services.",
        "price_history": [179.2, 180.5, 182.1, 181.4, 183.8, 184.9, 185.2, 184.7, 186.0, 186.2, 187.4, 188.75],
    },
    {
        "symbol": "NVDA",
        "name": "NVIDIA Corporation",
        "sector": "Semiconductors",
        "price": 134.80,
        "previous_close": 131.20,
        "description": "Accelerated computing GPUs and AI data-center platforms.",
        "price_history": [121.0, 123.4, 125.1, 124.5, 127.8, 128.9, 130.2, 129.6, 131.5, 131.2, 133.1, 134.8],
    },
    {
        "symbol": "TSLA",
        "name": "Tesla Inc.",
        "sector": "Automotive",
        "price": 248.60,
        "previous_close": 252.10,
        "description": "Electric vehicles, battery energy storage, and clean energy.",
        "price_history": [258.0, 256.4, 254.2, 255.9, 253.1, 251.8, 250.4, 253.0, 252.5, 252.1, 249.8, 248.6],
    },
    {
        "symbol": "META",
        "name": "Meta Platforms Inc.",
        "sector": "Communication Services",
        "price": 518.30,
        "previous_close": 514.00,
        "description": "Social connectivity platforms and immersive AI/VR technologies.",
        "price_history": [498.0, 501.2, 504.5, 503.0, 507.4, 509.8, 511.2, 510.5, 513.6, 514.0, 516.2, 518.3],
    },
    {
        "symbol": "NFLX",
        "name": "Netflix Inc.",
        "sector": "Communication Services",
        "price": 684.20,
        "previous_close": 679.50,
        "description": "Global streaming entertainment and original media production.",
        "price_history": [662.0, 665.4, 668.1, 667.0, 671.5, 673.2, 675.0, 676.8, 678.4, 679.5, 681.9, 684.2],
    },
    {
        "symbol": "JPM",
        "name": "JPMorgan Chase & Co.",
        "sector": "Financial Services",
        "price": 208.90,
        "previous_close": 207.40,
        "description": "Diversified banking, investment management, and financial services.",
        "price_history": [201.5, 202.8, 203.4, 204.1, 205.0, 204.7, 206.2, 206.8, 207.1, 207.4, 208.1, 208.9],
    },
    {
        "symbol": "INFY",
        "name": "Infosys Limited",
        "sector": "IT Services",
        "price": 21.85,
        "previous_close": 21.60,
        "description": "Next-generation digital services and enterprise cloud consulting.",
        "price_history": [20.4, 20.6, 20.8, 20.7, 21.0, 21.1, 21.3, 21.2, 21.5, 21.6, 21.7, 21.85],
    },
]


def seed_initial_data(db) -> None:
    """Populate initial mock stocks and optional env-configured dev admin."""
    if not current_app.config.get("SEED_DEMO_DATA", True):
        return

    existing_stocks = db.list_stocks(active_only=False)
    if not existing_stocks:
        now = utc_now_iso()
        for item in DEFAULT_STOCKS:
            record = {
                **item,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
            db.put_stock(record)

    # Create an admin ONLY if DEV_ADMIN_PASSWORD is explicitly configured in environment
    admin_email = current_app.config.get("DEV_ADMIN_EMAIL", "").strip().lower()
    admin_password = current_app.config.get("DEV_ADMIN_PASSWORD", "").strip()
    if admin_email and admin_password and not db.get_user_by_email(admin_email):
        now = utc_now_iso()
        db.create_user(
            {
                "user_id": str(uuid.uuid4()),
                "username": "stocker_admin",
                "email": admin_email,
                "password_hash": hash_password(admin_password),
                "role": "admin",
                "cash_balance": float(current_app.config.get("DEFAULT_STARTING_CASH", 10000.0)),
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        )
