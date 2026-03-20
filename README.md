    # AntiGravity POS — v2.0

> A full-featured, production-ready Point-of-Sale system built with Flask + SQLAlchemy.
> Dark luxury UI · Role-based access · Loyalty system · Inventory management · Reports · PDF receipts.

---

## What's Inside

| Module | Description |
|--------|-------------|
| **POS Terminal** | Full touchscreen-style sales terminal with barcode search, cart, discounts, receipts |
| **Admin Dashboard** | Revenue charts, low-stock alerts, recent orders at a glance |
| **Products & Categories** | Full CRUD with image upload, SKU/barcode, reorder levels |
| **Inventory** | Stock adjustments, movement history, quick-adjust modal |
| **Orders** | Paginated order history, void, refund (both restore stock + loyalty) |
| **Customers** | Loyalty tiers (Bronze → Silver → Gold → Platinum), points tracking |
| **Staff** | Role-based access (Admin / Manager / Cashier), secure temp passwords |
| **Discounts** | Fixed & percentage codes, expiry, max-use limits, min-order enforcement |
| **Reports** | 7/30/90-day revenue charts, top products, inventory breakdown |
| **Notifications** | Email (SMTP) + SMS (Twilio) receipts, low-stock alerts, OTP reset |
| **Settings** | Business info, tax rate, currency, SMTP, Twilio — all configurable in UI |
| **Customer Portal** | Self-service order history, loyalty progress, password change |

---

## Quick Start

### 1. Prerequisites

- Python 3.10+ (tested on 3.12 and 3.14)
- pip

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
# Copy the example env file
copy .env.example .env        # Windows
cp .env.example .env          # Mac/Linux

# Open .env and set at minimum:
# SECRET_KEY=some-long-random-string
```

### 4. Set up the database

```bash
# Delete the placeholder migrations folder first (one-time only)
# Windows:
Remove-Item -Recurse -Force migrations

# Mac/Linux:
rm -rf migrations

# Then initialise:
flask db init
flask db migrate -m "Initial schema"
flask db upgrade
```

### 5. Create your admin account

```bash
python -c "
from app import create_app
from app.extensions import db
from app.models import User
app = create_app()
with app.app_context():
    u = User(username='admin', email='admin@store.com', role='admin', is_active=True)
    u.set_password('Admin@123')
    db.session.add(u)
    db.session.commit()
    print('Admin created!')
"
```

### 6. (Optional) Load dummy data

```bash
python Sample_Data_Seed.py
```
if required

This inserts 10 products, 10 customers, 10 orders, 5 categories, 5 discounts, and 3 staff members so you can explore the app immediately.

### 7. Run the app

```bash
python run.py
```

Open **http://localhost:5000** in your browser.

---

## Login Credentials

### After step 5 (manual admin only):
| Role  | Email | Password |
|-------|-------|----------|
| Admin | admin@store.com | Admin@123 |

### After step 6 (seed.py):
| Role    | Email | Password |
|---------|-------|----------|
| Admin   | admin@store.com | Admin@123 |
| Manager | manager@store.com | Staff@123 |
| Cashier | cashier1@store.com | Staff@123 |
| Cashier | cashier2@store.com | Staff@123 |

---

## User Roles & Access

| Feature | Admin | Manager | Cashier | Customer |
|---------|:-----:|:-------:|:-------:|:--------:|
| POS Terminal | ✅ | ✅ | ✅ | ❌ |
| Orders (view) | ✅ | ✅ | ✅ | Own only |
| Void / Refund | ✅ | ✅ | ❌ | ❌ |
| Products | ✅ | ❌ | ❌ | ❌ |
| Inventory adjust | ✅ | ✅ | ❌ | ❌ |
| Reports | ✅ | ✅ | ❌ | ❌ |
| Customers | ✅ | ✅ | ❌ | ❌ |
| Staff management | ✅ | ❌ | ❌ | ❌ |
| Discounts | ✅ | ❌ | ❌ | ❌ |
| Settings | ✅ | ❌ | ❌ | ❌ |
| Customer portal | ❌ | ❌ | ❌ | ✅ |

---

## Project Structure

```
POS_updated/
│
├── run.py                          ← Entry point: python run.py
├── seed.py                         ← Optional: insert dummy data
├── requirements.txt                ← All Python dependencies
├── .env.example                    ← Copy to .env and fill in values
├── .gitignore
├── README.md
│
└── app/
    ├── __init__.py                 ← Application factory (create_app)
    ├── config.py                   ← Dev / Prod config classes
    ├── extensions.py               ← Flask extensions (db, mail, etc.)
    ├── models.py                   ← All SQLAlchemy models
    │
    ├── blueprints/
    │   ├── admin/                  ← Dashboard, products, staff, settings
    │   ├── api/                    ← JSON API (orders, stock, reports)
    │   ├── auth/                   ← Login, logout, password reset
    │   ├── pos/                    ← POS terminal + receipt print/PDF
    │   └── customer/               ← Customer self-service portal
    │
    ├── services/
    │   ├── notification.py         ← Email (SMTP) + SMS (Twilio)
    │   ├── receipt.py              ← PDF receipt generation (ReportLab)
    │   └── reports.py              ← Sales & inventory analytics
    │
    ├── templates/
    │   ├── base.html               ← Master layout with sidebar
    │   ├── admin/                  ← 11 admin page templates
    │   ├── auth/                   ← Login, reset request, reset verify
    │   ├── pos/                    ← Terminal + receipt print
    │   ├── customer/               ← Dashboard, orders, profile
    │   └── emails/                 ← Receipt, OTP, low-stock emails
    │
    └── static/
        └── uploads/                ← Product images (auto-created)
```

---

## Environment Variables

Copy `.env.example` to `.env` and fill in:

| Variable | Description | Required |
|----------|-------------|----------|
| `SECRET_KEY` | Flask session signing key — make it long and random | ✅ |
| `FLASK_ENV` | `development` or `production` | No (default: development) |
| `DATABASE_URL` | SQLAlchemy DB URI | No (default: SQLite) |
| `MAIL_SERVER` | SMTP server e.g. `smtp.gmail.com` | Optional |
| `MAIL_PORT` | SMTP port (default: 587) | Optional |
| `MAIL_USERNAME` | Your email address | Optional |
| `MAIL_PASSWORD` | App password (not your login password) | Optional |
| `MAIL_DEFAULT_SENDER` | Display name for outgoing emails | Optional |
| `TWILIO_ACCOUNT_SID` | From twilio.com/console | Optional |
| `TWILIO_AUTH_TOKEN` | From twilio.com/console | Optional |
| `TWILIO_FROM_NUMBER` | Your Twilio phone number e.g. +1xxxxxxxxxx | Optional |

> **Note:** Email and SMS are optional. The app works fully without them — receipts can still be printed as PDF or via the browser print dialog.

---

## Gmail SMTP Setup (for email receipts)

1. Enable 2-factor authentication on your Google account
2. Go to **Google Account → Security → App Passwords**
3. Generate an app password for "Mail"
4. Use that 16-character password as `MAIL_PASSWORD` in `.env`

```
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USERNAME=yourname@gmail.com
MAIL_PASSWORD=xxxx xxxx xxxx xxxx
MAIL_DEFAULT_SENDER=AntiGravity Store
```

---

## Bugs Fixed in v2 (from original codebase)

| # | Issue | Severity |
|---|-------|----------|
| 1 | App missing `__init__.py` and `run.py` — could not start | 🔴 Critical |
| 2 | All HTML templates missing | 🔴 Critical |
| 3 | Stock could go negative — no guard before deduction | 🔴 High |
| 4 | Order totals trusted from frontend — anyone could send `total=0.01` | 🔴 High |
| 5 | Discount `current_uses` never incremented — max-use limit useless | 🔴 High |
| 6 | Refund only changed status — stock not restored, loyalty not reversed | 🔴 High |
| 7 | Void did not reverse loyalty points | 🔴 High |
| 8 | OTP brute-forceable — no attempt limit | 🔴 High |
| 9 | Any cashier could adjust loyalty, disable staff, toggle discounts | 🔴 High |
| 10 | CSRF unprotected on all API POST routes | 🔴 High |
| 11 | `sync_notification_config()` mutated global app config — race condition | 🔴 High |
| 12 | Hardcoded secret key fallback in config | 🟠 Medium |
| 13 | Default staff password hardcoded as `staff123` | 🟠 Medium |
| 14 | No rate limiting on login or OTP endpoints | 🟠 Medium |
| 15 | `export_orders` loaded entire DB into memory | 🟠 Medium |
| 16 | Emails sent synchronously in request thread | 🟠 Medium |
| 17 | Receipt PDF hardcoded `$` — ignored Settings currency | 🟠 Medium |
| 18 | Low-stock alert fired on every sale — no deduplication | 🟠 Medium |
| 19 | Customer loyalty tier never downgraded after refund | 🟠 Medium |
| 20 | Sales report had off-by-one date range | 🟠 Medium |
| 21 | `services/reports.py` written but never called | 🟡 Low |
| 22 | Imports scattered mid-file in `pos/routes.py` | 🟡 Low |
| 23 | Single-letter variable names throughout `api/routes.py` | 🟡 Low |
| 24 | No pagination on orders or notification logs | 🟡 Low |
| 25 | `admin.css` was 0 bytes — no custom styles | 🟡 Low |

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.10+, Flask 3.x |
| Database ORM | Flask-SQLAlchemy, Flask-Migrate (Alembic) |
| Authentication | Flask-Login, Werkzeug password hashing |
| Forms / Security | Flask-WTF (CSRF), Flask-Limiter (rate limiting) |
| Email | Flask-Mail (SMTP) |
| SMS | Twilio REST API |
| PDF Receipts | ReportLab |
| Real-time | Flask-SocketIO (ready for live updates) |
| Frontend | Vanilla HTML/CSS/JS, Chart.js, Font Awesome |
| Fonts | Syne (headings) + DM Sans (body) |
| Database | SQLite (dev) / PostgreSQL or MySQL (prod) |

---

## Production Deployment Checklist

```
[ ] Set FLASK_ENV=production in .env
[ ] Set a strong random SECRET_KEY (32+ characters)
[ ] Use PostgreSQL or MySQL instead of SQLite
[ ] Set SESSION_COOKIE_SECURE=True (HTTPS required)
[ ] Put app behind nginx or caddy reverse proxy
[ ] Use gunicorn or uwsgi as WSGI server:
      gunicorn -w 4 -b 0.0.0.0:5000 "app:create_app()"
[ ] Set up cron or Celery for background email sending
[ ] Configure CORS properly in Flask-SocketIO
[ ] Back up the database regularly
[ ] Rotate SECRET_KEY periodically (invalidates sessions)
```

---

*AntiGravity POS v2.0 — Built with Flask · Reviewed & fixed from v1 · Dark luxury UI*
