# E-commerce

A full-stack online storefront built with Vue/Vite and a Flask API. It is designed to let you publish a product catalog, accept customer orders and Razorpay payments, and manage store operations from an admin area. The current checkout setup targets India (INR), uses free standard shipping, and does not calculate tax.

## What you can do with this website

### For shoppers

- Browse products by category, search the catalog, and explore new arrivals, related products, and product comparisons.
- Create an account, manage a profile and delivery addresses, and save products to a wishlist.
- Add products to a cart and place orders using Razorpay checkout.
- View order status and order history, access invoices, and review products after a delivered purchase.
- Send a message to the store through the contact form.

### For the store owner

- Use the protected admin area to create and update products, categories, prices, stock quantities, and product image URLs.
- Review customer accounts, orders, and contact messages; update order status and manage customer access.
- View dashboard summaries and sales/order analytics.
- Let the backend calculate checkout prices from current catalog data, reserve stock while payment is pending, verify payment results, and release stock when unpaid reservations expire.

### Current scope and setup

The project provides the storefront and core order-management flow, but it does not automatically provide tax/GST calculation, email delivery or account-recovery workflows, fulfillment/shipping integrations, or customized legal policies. Configure those business operations before accepting live orders. See [Before accepting live orders](#before-accepting-live-orders) for the launch checklist.

## Run locally

### Prerequisites

- Python 3.10+
- Node.js 20.19+ or 22.12+, with npm
- A PostgreSQL database such as Neon for persistent data (SQLite is used by the local example)
- Razorpay test API credentials for checkout testing

### Backend

From the project directory in PowerShell:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your database URL and Razorpay test credentials. Generate a local JWT secret and use only Razorpay **test-mode** keys during development. Then, from `backend`:

```powershell
flask --app main db upgrade
flask --app main create-admin-from-env
python main.py
```

Set `ADMIN_EMAIL`, `ADMIN_NAME`, and `ADMIN_PASSWORD` in `backend/.env` before running the admin command. Use a unique password between 12 and 128 characters. The command creates or promotes that account and stores a password hash in the database; it does not create an administrator automatically when the app starts. Alternatively, run `flask --app main create-admin` to enter the credentials interactively. Public registration cannot grant admin privileges.

### Frontend

Open a second terminal from the project directory:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

The local Vite URL is printed in the terminal. `VITE_API_URL` in `frontend/.env.local` must point to the backend origin (without an `/api` suffix).

## Deploy

### Neon database

1. Create a Neon project and database.
2. Copy the PostgreSQL connection URL into Render's `DATABASE_URL` environment variable. Use Neon's SSL-enabled URL and URL-encode special characters in the password.
3. Before opening the store, run `flask --app main db upgrade` once from the Render service shell. The included initial migration is for a **new/empty database**; it does not migrate legacy Supabase data or alter an existing schema.

### Render backend

The root `render.yaml` defines the Gunicorn web service and a scheduled job that releases stock holds for unpaid, expired checkouts. Deploy the blueprint and set the prompted secrets in Render's environment settings:

- `DATABASE_URL`: Neon connection URL
- `JWT_SECRET_KEY`: a unique random value of at least 32 characters
- `CORS_ORIGINS`: the exact Vercel site origin, for example `https://your-store.vercel.app`
- `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`: Razorpay API credentials (use test keys until go-live)
- `RAZORPAY_WEBHOOK_SECRET`: the webhook secret configured in Razorpay

After deploying, run `flask --app main db upgrade` in the Render shell. For environment-based admin setup, add `ADMIN_EMAIL`, `ADMIN_NAME`, and `ADMIN_PASSWORD` to the Render service's environment settings, then run `flask --app main create-admin-from-env`. Alternatively, run `flask --app main create-admin` to enter them interactively. Remove `ADMIN_PASSWORD` from the hosting environment after provisioning. Set up a Razorpay webhook at `https://YOUR-RENDER-SERVICE.onrender.com/api/payments/razorpay/webhook` for the `payment.captured` event, and enable automatic payment capture in the Razorpay dashboard.

### Vercel frontend

Import the repository into Vercel with:

- Root Directory: `frontend`
- Build command: `npm run build`
- Output directory: `dist`
- Environment variable: `VITE_API_URL=https://YOUR-RENDER-SERVICE.onrender.com`

The included `frontend/vercel.json` sends Vue Router paths back to the SPA entry point.

## Before accepting live orders

- Replace all Razorpay test keys with live credentials only after end-to-end testing.
- Tax is **not calculated** by this project. Configure applicable GST/tax rules and customer-facing tax display before taking live payments.
- Configure and publish accurate privacy, terms, shipping, refund/return, and customer-support policies. The site's legal pages are starter content and are not legal advice.
- Add and verify real product information, stock, prices, and durable product image URLs. Product images are currently managed as URLs in the admin UI.
- Test successful, failed, abandoned, and delayed Razorpay payments, stock reservation expiry, order status updates, and webhook retries.
- Configure email delivery, email verification, password reset, and operational monitoring before relying on the store for customer support.
- Rotate any database credentials that were previously committed to source history; removing a credential from the current file does not remove it from Git history.
- Do not commit `.env` files or real admin credentials. Use `backend/.env.example` and `frontend/.env.example` only as templates; enter production secrets in Render's private environment settings. Remove the bootstrap admin password after creating the account.
