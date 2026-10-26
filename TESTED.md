# Veltrix: what has been verified

Verified locally on PostgreSQL 16 with the pinned backend requirements (FastAPI 0.115.0, SQLAlchemy 2.0.35, psycopg 3.2.3, bcrypt 4.2.0) and a production frontend build (Vite 5, React 18).

## Backend (40 API checks, all passing)
- Login: correct credentials succeed; wrong password returns 401 with a generic message.
- Role enforcement: members get 403 on admin and trainer routes.
- Duplicate member email returns 409.
- Trainer geofence: clock-in outside the gym returns 403; inside succeeds; double clock-in returns 409; clock-out works and a second clock-out returns 409.
- PT: trainer sees only assigned clients; logging a session for an unassigned client returns 404.
- Member attendance: check-in geofenced; pings accumulate app time; the streak qualifies after 15 app minutes and 4 workouts.
- Inventory: add, patch stock, list.
- Checkout without Razorpay keys returns 503 (expected until keys are set).

## Razorpay webhook (6 scenarios, all passing)
- Bad signature is rejected with 400.
- A good payment marks the order paid and reduces stock exactly once.
- A duplicate delivery returns already_processed and does not reduce stock again.
- A shortfall returns paid_stock_issue and leaves stock unchanged. Refunds are manual.
- A wrong amount returns amount_mismatch.
- A membership payment extends validity from the current expiry date.

## Frontend
- Production build passes.
- Every API path the pages call exists in the backend.
- In a headless browser: trainer login, geofenced clock-in, and the shop list all work against the live backend.
- Visual check (v3): dark rounded design from the reference images. Desktop shows a sidebar. Mobile shows a floating bottom dock. Checked login, attendance and shop as a member at desktop and phone widths.
- Rebranded from IronOS to Veltrix across the UI, API title, README and browser title. Login and session storage keys are now veltrix_token and veltrix_tenant, so existing sessions need to log in again once.

## Not yet verified
- Real Razorpay test-mode checkout (needs live test keys and a public webhook URL).
- Deployment on Render and Vercel. Set FRONTEND_ORIGINS on Render to include the exact Vercel URL.
- Real GPS accuracy at the gym. Set the radius with the admin page after standing at the gym entrance.
- Load testing (not needed for a demo).

## Known limits
- Stock shortfall orders are marked paid_stock_issue and must be refunded in the Razorpay dashboard.
- Passwords use bcrypt. Change any test passwords before going live.
