# Deployment Guide

This guide describes a production deployment of the E-commerce application using:

- **Frontend:** Vue 3 and Vite on Vercel
- **Backend:** Flask and Gunicorn on Render
- **Database:** PostgreSQL on Neon
- **Payments:** Razorpay
- **Scheduled cleanup:** A Render cron job that releases expired, unpaid inventory holds

The frontend and backend are deployed separately. The frontend calls the backend through `VITE_API_URL`, and the backend allows browser requests only from the exact origins listed in `CORS_ORIGINS`.

## 1. Architecture

```text
Browser
  -> Vercel frontend (Vue/Vite)
  -> Render backend (Flask/Gunicorn)
  -> Neon PostgreSQL
  -> Razorpay Checkout and Webhooks

Render cron job
  -> Render backend CLI command
  -> Neon PostgreSQL
```

The backend health check configured in `render.yaml` is `GET /`. It returns a simple JSON response.

API routes use the `/api` prefix. For example, if the backend origin is `https://ecommerce-api.onrender.com`, the frontend API base URL is `https://ecommerce-api.onrender.com/api`.

## 2. Prerequisites

Before deployment, have:

- A GitHub repository containing this project
- A Neon account and PostgreSQL database
- A Render account
- A Vercel account
- Razorpay test credentials for staging or live credentials for production
- Node.js 20.19+ or 22.12+
- Python 3.10+
- An access-controlled place to store secrets

For the best initial setup, deploy and test with Razorpay test keys before switching to live keys.

## 3. Before Deploying

Complete these checks before creating production services:

1. Use a new or empty production PostgreSQL database.
2. Confirm that `.env`, `.env.local`, and real credentials are not committed.
3. Confirm that `backend/.env.example` and `frontend/.env.example` contain only placeholder values.
4. Build and test the frontend locally.
5. Run the backend with the production environment values, but use non-live test keys when possible.
6. Prepare a strong JWT secret of at least 32 characters.
7. Prepare the exact Vercel frontend origin(s), without a trailing slash.
8. Prepare the final Razorpay webhook secret.
9. Back up any existing production database before making schema changes.

Generate a JWT secret with a cryptographically secure tool, for example:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Never reuse the local placeholder secret or the example secret in production.

## 4. Create the Neon Database

1. Sign in to Neon and create a new project.
2. Create a database for the application.
3. Open the connection details and copy the PostgreSQL connection URL.
4. URL-encode reserved characters in the database password.
5. Keep the URL private.

Neon URLs commonly use the `postgresql://` scheme. The application also converts legacy `postgres://` URLs to `postgresql://`.

The application automatically adds `sslmode=require` to PostgreSQL URLs that do not already specify an SSL mode.

Do not use the SQLite local database for production. SQLite is suitable only for local development and testing.

## 5. Deploy the Render Backend

The repository includes `render.yaml`, which defines:

- `ecommerce-api`: the Gunicorn web service
- `ecommerce-expired-checkout-cleanup`: a cron job running every 10 minutes

### 5.1 Create the Blueprint

1. Sign in to Render.
2. Choose **New > Blueprint**.
3. Connect the GitHub repository.
4. Select `render.yaml`.
5. Confirm the service names or change them before creation.
6. Enter values for each secret when prompted.

If a service is created manually instead of from the Blueprint:

- Set **Root Directory** to `backend`
- Set **Runtime** to Python
- Set **Build Command** to `pip install -r requirements.txt`
- Set **Start Command** to `gunicorn main:app --workers 2 --bind 0.0.0.0:$PORT`
- Set **Health Check Path** to `/`

### 5.2 Required Environment Variables

Set these variables on the Render web service:

| Variable | Required | Description |
|---|---:|---|
| `APP_ENV` | Yes | Set to `production` |
| `DATABASE_URL` | Yes | Neon PostgreSQL connection URL |
| `JWT_SECRET_KEY` | Yes | Random secret, at least 32 characters |
| `CORS_ORIGINS` | Yes | Exact Vercel origin(s), without trailing slashes |
| `RAZORPAY_KEY_ID` | Yes | Razorpay key ID, test or live |
| `RAZORPAY_KEY_SECRET` | Yes | Razorpay key secret |
| `RAZORPAY_WEBHOOK_SECRET` | Yes | Secret used to validate Razorpay webhooks |

Example `CORS_ORIGINS` values:

```text
https://your-store.vercel.app
```

Multiple origins may be comma-separated:

```text
https://your-store.example,https://www.your-store.example
```

Do not use `*` in production. Do not include `/api` or a trailing `/` in a frontend origin.

The backend requires all three Razorpay variables during startup. Razorpay test keys must be replaced with live keys before live checkout is enabled.

### 5.3 Database Migration

After the backend service is created and starts successfully, open its Render shell and run:

```powershell
flask --app main db upgrade
```

The migration creates the application's initial database schema.

Important migration behavior:

- The included initial migration is designed for a **new or empty database**.
- It does not migrate legacy Supabase data.
- It does not alter or merge an existing incompatible schema.
- It should not be expected to repair an existing database without a database-specific migration.
- Take a database backup before every future migration.

For future deployments, run `db upgrade` before testing or starting the updated application if a migration is pending.

### 5.4 Create the Initial Administrator

The application does not create an administrator during startup. Create the first administrator from a trusted Render shell.

Interactive method:

```powershell
flask --app main create-admin
```

Enter the email, display name, and a password containing 12 to 128 characters. Input is validated for the following:

- Valid email containing `@`
- Non-empty administrator name
- Password length from 12 to 128 characters
- Maximum configured field lengths

The command creates or promotes a user and stores a hashed password. Public registration cannot grant administrator privileges.

Environment-variable method:

1. Add these variables to the Render web service:

   | Variable | Value |
   |---|---|
   | `ADMIN_EMAIL` | Administrator email |
   | `ADMIN_NAME` | Administrator display name |
   | `ADMIN_PASSWORD` | Strong password of 12–128 characters |

2. Run:

   ```powershell
   flask --app main create-admin-from-env
   ```

3. Remove `ADMIN_PASSWORD` immediately after the command succeeds.

The `ADMIN_*` variables are bootstrap inputs only. They do not grant admin access whenever the application restarts.

### 5.5 Configure the Expired-Checkout Cron Job

The included cron service runs:

```powershell
flask --app main release-expired-orders
```

Its schedule is every 10 minutes.

The cron service needs at least:

- `APP_ENV=production`
- `DATABASE_URL` matching the web service
- Any other production startup variables required by `Config`

The cron job shares the same database and releases stock reservations associated with expired unpaid checkout orders.

If cron jobs are not available on the selected Render plan, configure an external scheduler to call a suitable secure job endpoint or run the same command on a recurring schedule. Do not expose an unauthenticated public inventory-release endpoint.

### 5.6 Verify the Backend

Check the service URL:

```powershell
curl.exe https://YOUR-RENDER-SERVICE.onrender.com/
curl.exe https://YOUR-RENDER-SERVICE.onrender.com/api/products
```

The first request should return:

```json
{"msg":"hello-flask"}
```

The `/api/products` response will depend on the database contents.

Use Render logs to troubleshoot:

- Missing or invalid environment variables
- Database connection failures
- Migration failures
- CORS errors
- Gunicorn startup errors

## 6. Deploy the Vercel Frontend

### 6.1 Import the Repository

1. Sign in to Vercel.
2. Import the same GitHub repository.
3. Choose the project root.
4. Set **Root Directory** to `frontend`.
5. Set **Framework Preset** to Vite.
6. Set **Build Command** to `npm run build`.
7. Set **Output Directory** to `dist`.

The repository's `frontend/vercel.json` rewrites application routes to `/` so Vue Router client routes work in a browser refresh or direct visit.

### 6.2 Configure the Frontend Environment

Add this Vercel environment variable:

| Variable | Value |
|---|---|
| `VITE_API_URL` | `https://YOUR-RENDER-SERVICE.onrender.com` |

Do not append `/api`; the frontend app adds `/api` itself.

Do not use a trailing slash, although the frontend removes trailing slashes before building the API URL.

Add the variable for the deployment environments that require it, usually:

- Production
- Preview
- Development, if preview deployments use a backend

Redeploy after adding or changing environment variables. Vite reads `VITE_API_URL` at build time.

### 6.3 Build and Verify

Vercel should run the equivalent of:

```powershell
cd frontend
npm ci
npm run build
```

The deployment output directory is `frontend/dist`.

After deployment:

1. Open the Vercel URL.
2. Confirm catalog products load.
3. Register or sign in with a test account.
4. Refresh a Vue Router route directly.
5. Open browser developer tools and confirm API requests reach the Render origin.
6. Confirm no CORS errors appear.

If production deployment rejects an empty `VITE_API_URL`, set it in Vercel and rebuild.

## 7. Configure Razorpay

### 7.1 API Keys

Use Razorpay test keys for staging.

Set:

- `RAZORPAY_KEY_ID`
- `RAZORPAY_KEY_SECRET`
- `RAZORPAY_WEBHOOK_SECRET`

The backend uses the key ID to initialize checkout and the key secret for payment verification. It also verifies webhook signatures with the webhook secret.

### 7.2 Webhook

In the Razorpay dashboard:

1. Open webhook settings.
2. Add this webhook URL:

   ```text
   https://YOUR-RENDER-SERVICE.onrender.com/api/payments/razorpay/webhook
   ```

3. Subscribe to the `payment.captured` event.
4. Generate or copy the webhook secret.
5. Set the exact secret as `RAZORPAY_WEBHOOK_SECRET` on Render.
6. Save the webhook and redeploy or restart the backend if environment variables changed.
7. Enable automatic payment capture for the corresponding Razorpay account mode.

Razorpay must be able to reach the public Render URL. Test captures and failed payments before go-live.

### 7.3 Switch to Live Payments

Before accepting real payments:

1. Complete test checkout, payment verification, capture, and webhook testing.
2. Create live Razorpay credentials.
3. Update `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` on Render.
4. Create or update the live-mode webhook URL and secret.
5. Restart or redeploy the backend.
6. Remove test credentials from the production environment.
7. Perform a small real transaction and refund or reconciliation process if supported.

Do not switch keys one at a time. Test keys and live keys must not be mixed.

## 8. Production Launch Checklist

### Database and Backend

- Neon database is reachable from Render.
- `DATABASE_URL` uses PostgreSQL, not SQLite.
- Database credentials are URL-encoded and private.
- `flask --app main db upgrade` completed successfully.
- Production migration is backed up and documented.
- `JWT_SECRET_KEY` is unique and at least 32 characters.
- `APP_ENV=production`.
- `CORS_ORIGINS` contains only approved frontend origins.
- The initial administrator is created and the bootstrap password is removed.
- The web service health check succeeds.
- Cron cleanup runs successfully every 10 minutes.

### Frontend

- Vercel root and build settings are correct.
- `VITE_API_URL` uses the exact Render origin.
- Direct visits and refreshes work on Vue Router routes.
- No browser CORS or mixed-content errors occur.
- Production catalog, cart, checkout, account, and admin pages work.

### Payments and Commerce

- Razorpay test keys pass end-to-end testing.
- Live keys are configured only after testing.
- Webhook signature verification succeeds.
- `payment.captured` is received and updates the order.
- Delayed, duplicate, failed, and abandoned payments are tested.
- Stock reservations expire and release correctly.
- Order statuses and invoices are tested.
- Applicable GST/tax rules are implemented outside this project's current scope.
- Real products, stock, prices, and durable image URLs are loaded.
- Shipping and fulfillment operations are available and documented.

### Privacy and Operations

- Privacy, terms, shipping, refund/return, and support policies are published.
- Customer support contact details are accurate.
- Email verification and password recovery are implemented before account recovery is promised.
- Monitoring and log review are configured.
- Database backup and restore procedures are documented.
- Admin account recovery procedures are documented.
- Secrets are removed from source control and rotated if any have appeared in Git history.

## 9. Post-Deployment Verification

Run this smoke test after each release:

1. Open `/` and confirm the API health response.
2. Open the Vercel storefront.
3. Confirm product and category data load.
4. Register or sign in to a test account.
5. Add an address and a product to the cart.
6. Open checkout and confirm the backend-calculated total.
7. Create a test Razorpay order.
8. Complete or deliberately fail a test payment.
9. Confirm the order appears in account history.
10. Confirm stock is reserved and released as expected.
11. Confirm Razorpay webhook events update the order.
12. Open the admin area with the administrator account.
13. Update an order status and confirm it is visible to the customer.
14. Run the cron cleanup command and inspect the result.

```powershell
flask --app main release-expired-orders
```

## 10. Updating a Deployment

### Backend Update

1. Deploy or merge the backend change to the Render-connected branch.
2. Render rebuilds the web service.
3. Open the Render shell.
4. Back up the database.
5. Run migrations if migration files changed:

   ```powershell
   flask --app main db upgrade
   ```

6. Confirm the web service restarts and passes `/`.
7. Run a targeted API smoke test.

### Frontend Update

1. Merge or push the frontend change to the Vercel-connected branch.
2. Confirm the build environment still contains `VITE_API_URL`.
3. Redeploy if Vercel did not trigger automatically.
4. Test direct routes and API requests.

Changes to environment variables generally require a service restart or frontend rebuild.

### Database Update

Do not run destructive SQL against production manually unless it is part of a reviewed migration and backup plan.

For each migration:

1. Take a Neon backup or snapshot.
2. Run migration on staging if staging is available.
3. Run `flask --app main db upgrade` on production.
4. Verify the migration revision.
5. Test read and write paths.
6. Keep the previous application release available for rollback.

## 11. Rollback

### Application Rollback

In Render or Vercel:

1. Roll back to the previous successful deployment.
2. Confirm environment variables remain compatible with that revision.
3. Verify the backend and frontend work together.
4. Do not restore or remove data until the database compatibility is known.

### Database Rollback

The initial migration intentionally rejects downgrade behavior. It instructs operators to restore a database backup instead of running a downgrade.

Before rollback:

1. Stop or isolate new writes if possible.
2. Restore the database backup or snapshot.
3. Roll back both the backend and frontend to versions compatible with the restored schema.
4. Verify accounts, products, orders, and Razorpay reconciliation.

## 12. Security Notes

- Never commit `.env` or `.env.local` files.
- Never place the Razorpay key secret or JWT secret in frontend environment variables.
- `VITE_*` variables are public in the built frontend and must never contain secrets.
- Store database, JWT, admin, and Razorpay secrets only in hosting environment settings.
- Use HTTPS for the frontend, backend, and webhook.
- Restrict CORS to exact production origins.
- Rotate secrets if they are exposed in logs, chat, source history, screenshots, or deployment configuration.
- Removing a secret from the current file does not remove it from Git history.
- Use a strong, unique admin password and limit administrator access.
- Remove `ADMIN_PASSWORD` after provisioning the admin account.
- Use Razorpay test keys until live end-to-end testing is complete.
- Review server logs and database access logs regularly.

## 13. Troubleshooting

### Backend fails to start

Check:

- `DATABASE_URL` is set and the Neon database is reachable.
- `JWT_SECRET_KEY` is at least 32 characters.
- `CORS_ORIGINS` does not contain `*` or trailing slashes.
- All three Razorpay variables are set.
- `APP_ENV=production`.
- Python dependencies install successfully.

### Frontend shows a network or CORS error

Check:

- `VITE_API_URL` is the backend origin, without `/api`.
- The frontend origin exactly matches `CORS_ORIGINS`.
- Both origins use HTTPS.
- The frontend was rebuilt after changing `VITE_API_URL`.
- The backend service is healthy.

### Database connection fails

Check:

- The Neon database is running.
- The connection URL belongs to the intended project and database.
- Password characters are URL-encoded.
- The IP or network access policy permits Render if Neon or a provider requires restrictions.
- SSL is enabled; the app normally adds `sslmode=require`.

### Migrations do not run

Run:

```powershell
flask --app main db upgrade
```

from the backend service shell.

For a new database, this creates the initial schema. For an existing schema, inspect the database and migration history before proceeding. Do not run `create_all` or manually add tables as a substitute for a reviewed migration.

### Razorpay payment is created but order is not updated

Check:

- Razorpay key ID and key secret match the same account and mode.
- `RAZORPAY_WEBHOOK_SECRET` matches the configured webhook secret.
- The public webhook URL is correct.
- The Render backend is able to receive HTTPS POST requests.
- Razorpay webhook event is `payment.captured`.
- Automatic capture is enabled.
- Render logs show webhook signature or application errors.

### Stock remains reserved

Check:

- The cron job is enabled and its schedule is valid.
- `DATABASE_URL` matches the web database.
- The cron command is `flask --app main release-expired-orders`.
- The cron service has the required production environment variables.
- Render cron logs show successful executions.
