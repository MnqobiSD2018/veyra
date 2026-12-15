# VEYRA

A multi-vendor fashion marketplace being built in stages. The plan and progress are in [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md), and what the original storefront did is recorded in [docs/AUDIT.md](docs/AUDIT.md).

| Folder | What it is |
| --- | --- |
| `frontend/` | Storefront: React 19, TypeScript, Vite, Tailwind CSS, React Router, Framer Motion |
| `backend/` | API: Python 3.12+, Django 6, Django REST Framework, PostgreSQL |

## Run it locally (Windows PowerShell)

### 1. Database (once)

Install PostgreSQL 16 or newer. Then, in `backend/`:

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env`: set `DJANGO_SECRET_KEY` to a long random string and choose a password for `DATABASE_URL`. Then create the database, entering the `postgres` superuser's password when asked:

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' -U postgres -h 127.0.0.1 -v db_password=THE_PASSWORD_FROM_ENV -f scripts/create_local_db.sql
```

### 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py runserver 127.0.0.1:8000
```

- Health check: http://127.0.0.1:8000/api/v1/health/
- API docs (Swagger): http://127.0.0.1:8000/api/v1/docs/
- Tests: `.venv\Scripts\python manage.py test --settings=config.settings.test`

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

The dev server forwards `/api` to Django on port 8000, so the two run as one site in the browser. In development the browser console reports whether the API is reachable.

## Configuration

- Backend settings come from `backend/.env`. Every option is listed in `backend/.env.example`. Settings files live in `backend/config/settings/`: `base`, `dev`, `test` and `prod`.
- Frontend options are listed in `frontend/.env.example`. Anything starting with `VITE_` is public, so never put secrets there.
- Real `.env` files are git-ignored. Never commit them.

## What is still simulated

The storefront still uses its original mock data and browser storage. Each piece is switched to the API in the step shown below.

| Feature | Today | Real version in |
| --- | --- | --- |
| Accounts | Any details work, nothing is verified | Step 2 |
| Catalogue | 81 sample products in `frontend/src/data/` | Step 3 |
| Bag and wishlist | Browser storage only | Step 6 |
| Orders and payments | Saved in the browser; nothing is charged | Step 7 |
| Newsletter and contact forms | Nothing is sent | Step 12 |

## Before launch

- Photographs load directly from Unsplash. Replace them with your own product photography.
- Brands, prices, stock and policy pages are sample content. Have the policies reviewed.
- Serve `index.html` for unknown paths, because routing happens in the browser.
