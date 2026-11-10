# Code Style

Follow what is already in the repo. Do not introduce a new pattern when an existing one fits.

## Backend (Python 3.12, FastAPI)

- Routers in `backend/app/routers/`, business rules in `backend/app/services/`. A router parses the request, checks who is calling, calls a service, returns JSON.
- Database access is SQLAlchemy `text()` with bound parameters. Never build SQL from request data. Table and column names may be interpolated only from a fixed list in the code.
- Every query on tenant data includes `tenant_id = :t`, taken from the signed-in user.
- Money is stored in paise (integers) for payments and invoices; package prices and fees in rupees are integers too. Never use floats for money. GST is computed once and frozen on the payment and invoice.
- Schema changes are new numbered files in `backend/app/migrations/` (never edit an applied one). They run once at start-up under an advisory lock. Add RLS to any new table (0014 also sweeps).
- Errors: raise `HTTPException(status, "plain sentence a gym owner understands")`. Do not leak internals.
- New routes need an auth dependency. The route-auth test fails otherwise.
- Pydantic models validate length, range and pattern on every field.
- Write a test with each behaviour change. Tests use a real Postgres, not mocks.
- Keep functions short; comments explain why, not what.

## Frontend (React 18, Vite 5)

- Pages in `frontend/src/pages/<role>/`, shared pieces in `components/`, helpers in `lib/`.
- Data: `useApi(path)` for reads, `api.post/put/patch/del` for writes. Show the loading skeleton, the error with a retry, and an empty state for every list.
- Text is plain and short, in the second person, no jargon. Members aged 40+ get the simple screens.
- Styling uses the CSS variables in `styles/app.css`. No colour values in components, no new UI library.
- Routes are lazy-loaded. Keep list screens paginated or virtualised when they can grow.
- Never put a secret or an API key in frontend code. Only `VITE_API_URL` is configured at build time.
- Accessible by default: labels on inputs, keyboard-reachable buttons, `aria-live` for status messages, contrast checked in light and dark.

## Naming and layout

- Python: `snake_case`; React components `PascalCase.jsx`; helpers `camelCase`.
- Business words match the UI: gym, member, trainer, owner, package, activity, PT.

## Before you commit

1. `cd backend && pytest` (needs `TEST_DATABASE_URL`).
2. `cd frontend && npm run build`.
3. No secrets, no `.env`, no debug prints.
