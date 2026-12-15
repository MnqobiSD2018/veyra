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

If Windows reports "The filename or extension is too long" when Python loads a library, the project folder is too deeply nested. Create the virtual environment in a shorter folder instead, for example `python -m venv $HOME\.virtualenvs\veyra`, and use that folder's `Scripts\python` in place of `.venv\Scripts\python`.

Create the first Super Admin (staff roles are never available through public sign-up):

```powershell
.venv\Scripts\python manage.py createsuperuser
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

## Accounts and sign-in

- Sign-in uses Django's server-side sessions in an HttpOnly cookie, with CSRF protection on every change, including login. Nothing about the session is kept in browser storage.
- Public sign-up creates **customer** accounts only. Staff roles (Super Admin, Admin Staff, Product Moderator, Finance Administrator, Order Manager, Customer Support Agent, Marketing Manager) are granted by a Super Admin: for now in the Django admin at `/django-admin/`, and from Step 14 in the staff dashboard. What each role may do is defined in `backend/apps/accounts/roles.py`.
- Passwords are hashed with Argon2. Login, sign-up and email endpoints are rate-limited per visitor.
- Email verification and password-reset links are signed, expire after 3 hours and work once. In development the emails are printed in the backend's console.
- **Google sign-in** is built but hidden until configured. Create an OAuth client ID of type *Web application* in Google Cloud Console, add your site under *Authorised JavaScript origins* (for example `http://localhost:5183`), and set `GOOGLE_OAUTH_CLIENT_ID` in `backend/.env`. No client secret is needed.

## What is still simulated

The storefront still uses its original mock data and browser storage. Each piece is switched to the API in the step shown below.

| Feature | Today | Real version in |
| --- | --- | --- |
| Catalogue | 81 sample products in `frontend/src/data/` | Step 3 |
| Bag and wishlist | Browser storage only | Step 6 |
| Orders and payments | Saved in the browser; nothing is charged | Step 7 |
| Newsletter and contact forms | Nothing is sent | Step 12 |

## Before launch

- Photographs load directly from Unsplash. Replace them with your own product photography.
- Brands, prices, stock and policy pages are sample content. Have the policies reviewed.
- Serve `index.html` for unknown paths, because routing happens in the browser.
