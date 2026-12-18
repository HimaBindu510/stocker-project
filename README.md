# Stocker – A Cloud-Based Stock Trading Application Using Flask and AWS

Stocker is a full-stack simulated stock trading web application built with **Python Flask**, **Bootstrap 5**, **Chart.js**, and **AWS** (**EC2**, **DynamoDB**, **SNS**, **IAM**, and **boto3**). It is designed for college demonstration using simulated market prices and paper trades only (no real-money trading).

---

## Features

1. **User Module**: Registration, Login/Logout, cryptographic password hashing (`Werkzeug`), and an interactive User Dashboard.
2. **Stock Module**: Browse available stocks, search by symbol/company/sector, inspect price trend charts, simulate market ticks, buy shares, and sell owned shares.
3. **Portfolio Module**: Live portfolio valuation, weighted average purchase price, unrealized P&L, allocation doughnut chart, and filterable transaction history.
4. **Admin Module**: Dedicated Admin portal (`/admin/login`), add new stock listings, edit stock metadata/prices, activate/deactivate stocks, and view platform activity.
5. **AWS Integration**: `boto3` integration for Amazon DynamoDB (4 tables) and Amazon SNS email notifications, least-privilege IAM policy (`aws/iam-policy.json`), and EC2 + Gunicorn + Nginx HTTPS deployment files (`deploy/`).
6. **Development Mode**: Out-of-the-box local JSON store (`STORAGE_BACKEND=local`) and DynamoDB Local support (`DYNAMODB_ENDPOINT_URL=http://localhost:8000`) so you can run and test everything locally with zero AWS cost.

---

## Project Structure

```text
stocker/
├── backend/
│   ├── __init__.py          # Flask app factory, CLI commands, error handlers
│   ├── config.py            # Environment configuration
│   ├── security.py          # Password hashing, CSRF, validators, RBAC decorators
│   ├── models/schemas.py    # Timestamp & DynamoDB Decimal helpers
│   ├── routes/              # auth.py, main.py, api.py, admin.py
│   └── services/            # aws_client.py, db_service.py, sns_service.py, trading_service.py, seed_service.py
├── frontend/
│   ├── templates/           # Jinja2 + Bootstrap 5 responsive pages
│   └── static/              # css/style.css, js/app.js
├── aws/
│   ├── iam-policy.json      # Least-privilege EC2 IAM Role permissions
│   ├── iam-trust-policy.json
│   └── create_aws_resources.py
├── deploy/
│   ├── gunicorn.conf.py
│   ├── nginx-stocker.conf   # HTTPS reverse proxy config
│   └── stocker.service      # systemd unit
├── tests/                   # Comprehensive pytest suite
├── .env.example
├── requirements.txt
└── run.py
```

---

## Local Setup & Quick Start (Zero AWS Cost)

### 1. Create Virtual Environment & Install Dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
Generate a strong `SECRET_KEY`:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```
Keep `STORAGE_BACKEND=local` and `SNS_ENABLED=False` for local development. Mock data is stored in `data/local_db.json`, and simulated email notifications are logged to `data/sns_notifications.log`.

### 3. Create an Admin Account (Optional)

Never hardcode admin passwords in source files. Create an admin via Flask CLI:
```powershell
.\.venv\Scripts\python.exe -m flask --app run:app create-admin
```
*(Or set `DEV_ADMIN_PASSWORD` in your local `.env` before starting.)*

### 4. Run the Application

```powershell
python run.py
```
Open `http://127.0.0.1:5000` in your browser.

---

## Running with DynamoDB Local (Optional Pre-AWS Testing)

1. Start Amazon DynamoDB Local on port `8000` (via Docker or JAR):
   ```bash
   docker run -p 8000:8000 amazon/dynamodb-local
   ```
2. Update `.env`:
   ```env
   STORAGE_BACKEND=dynamodb
   DYNAMODB_ENDPOINT_URL=http://localhost:8000
   AWS_REGION=us-east-1
   ```
3. Create the 4 tables locally:
   ```bash
   python aws/create_aws_resources.py --endpoint-url http://localhost:8000
   ```
4. Start the app: `python run.py`.

---

## Running the Automated Test Suite

```powershell
pytest -v
```

The test suite verifies:
- **Registration & Login** (`tests/test_auth.py`)
- **Stock Search, Buy & Sell** (`tests/test_trading.py`)
- **Portfolio Valuation & Transaction History** (`tests/test_portfolio.py`)
- **SNS & Local Email Notifications + boto3 Integration** (`tests/test_notifications.py`)
- **Admin Stock Management** (`tests/test_admin.py`)
- **Security, Password Hashing, CSRF & RBAC** (`tests/test_security.py`)

---

## AWS Production Deployment Guide (When Ready)

> **Important:** Do not create AWS resources until you are ready and explicitly approve any AWS charges (EC2, DynamoDB, SNS are free-tier eligible for small demos, subject to your AWS account limits).

1. **IAM Role (Least Privilege):**
   - Create an IAM Role (`StockerEC2Role`) using `aws/iam-trust-policy.json`.
   - Attach an inline/custom policy using `aws/iam-policy.json` (scoped only to the 4 DynamoDB tables and the `stocker-notifications` SNS topic).
2. **DynamoDB & SNS:**
   - Run `python aws/create_aws_resources.py --region us-east-1 --create-sns` from an authorized environment.
   - Subscribe recipient email address(es) to the created SNS Topic and confirm the AWS subscription email.
3. **EC2 & HTTPS Hosting:**
   - Launch an Ubuntu EC2 instance with `StockerEC2Role` attached (no AWS access keys stored on disk).
   - Allow inbound ports `80` (HTTP redirect) and `443` (HTTPS) in the EC2 Security Group.
   - Clone the project to `/opt/stocker`, set up `.venv`, configure `.env` with `FLASK_ENV=production`, `STORAGE_BACKEND=dynamodb`, `SNS_ENABLED=True`, `SNS_TOPIC_ARN=<your-arn>`, and `SESSION_COOKIE_SECURE=True`.
   - Install `deploy/stocker.service` to `/etc/systemd/system/stocker.service` and `deploy/nginx-stocker.conf` to `/etc/nginx/sites-available/stocker`, then obtain a free TLS certificate with Certbot (`sudo certbot --nginx`).
