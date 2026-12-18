# Deploying VEYRA

**Status:** VEYRA has not been deployed anywhere yet. It has only been run and tested on a development machine.
This guide covers what a production server needs and the order of the steps. Every setting it names has been tested
against the production settings module (`backend/apps/core/test_deploy.py`). A live bucket, mail server and domain
have not been tested, because none exist yet.

## What runs

| Part | What it is | How it runs |
| --- | --- | --- |
| Storefront and dashboards | React app built with Vite into static files (`frontend/dist`) | Any static host or CDN, with every unknown path answered with `index.html` |
| API | Django under gunicorn, `config.settings.prod` | An always-on web process behind HTTPS |
| Task worker | `python manage.py run_tasks` (photo processing, emails) | A second always-on process with the same code and settings |
| Scheduled jobs | Four management commands, listed below | Cron or the host's scheduler, every 5 minutes (guest-bag clean-up daily) |
| Database | PostgreSQL 15 or newer (developed and tested on 18) | A managed instance with daily backups |
| Public media | Processed product and site photos | An S3-compatible bucket (recommended) or the server's disk behind nginx |
| Private files | Original uploads and seller documents | The server's disk at `PRIVATE_MEDIA_ROOT`: never public, include it in backups |

The simplest layout serves the storefront and the API from the same site, for example `www.your-domain.com` for the
app and `www.your-domain.com/api/` sent to Django by the web server. Then cookies are same-site and CORS isn't needed.
If the API has its own domain (`api.your-domain.com`), see "Separate API domain" below.

## External services and credentials

None of these belong in the frontend. Everything prefixed `VITE_` is public, and none of those values are secret.

| Service | Needed for | Settings | Status |
| --- | --- | --- | --- |
| PostgreSQL | Everything | `DATABASE_URL` | Required |
| SMTP mail (any provider) | Verification, password reset, order and staff emails | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | Required: without it customers can't verify their email or reset passwords |
| S3-compatible bucket | Product and site photos | `MEDIA_BUCKET`, `MEDIA_ACCESS_KEY_ID`, `MEDIA_SECRET_ACCESS_KEY`, `MEDIA_ENDPOINT_URL` (not for Amazon S3), `MEDIA_REGION`, `MEDIA_PUBLIC_URL`; storefront `VITE_MEDIA_BASE_URL` = the same public URL | Recommended. Tested only against the settings, not a live bucket |
| Google OAuth client | "Continue with Google" | `GOOGLE_OAUTH_CLIENT_ID` (a client ID only, no secret) | Optional; the button is hidden without it |
| Bank account for transfers | Bank-transfer payment instructions | `BANK_TRANSFER_BANK`, `BANK_TRANSFER_ACCOUNT_NAME`, `BANK_TRANSFER_ACCOUNT_NUMBER`, `BANK_TRANSFER_BRANCH`, `BANK_TRANSFER_HOURS` | Optional; customers are told the details will be emailed when empty |
| Paynow (card and mobile money) | Online card and mobile-money payments | `PAYNOW_INTEGRATION_ID`, `PAYNOW_INTEGRATION_KEY` | **Not integrated.** Setting them changes nothing until it is built and tested with real merchant keys |
| Photoroom | Background removal on product photos | `PHOTOROOM_API_KEY`, `PHOTOROOM_API_URL` | **Not integrated.** Photos are processed locally with Pillow (crop, resize, WebP) |
| Newsletter service | Sending campaigns | none yet | **Not integrated.** Sign-ups are collected and confirmed |

Secrets VEYRA generates itself:

- `DJANGO_SECRET_KEY`: a long random string. Changing it signs everyone out and invalidates email links.
  `python -c "import secrets; print(secrets.token_urlsafe(64))"`
- `PAYOUT_DETAILS_KEY`: encrypts sellers' payout account numbers. Production refuses to start without it. **Losing it
  loses every stored payout account number**, so keep a copy in a password manager.
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

## API environment

Set these in the host's secret store, or a `backend/.env` file that only the app's user can read. See
`backend/.env.example` for every option and its default.

```
DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_SECRET_KEY=…
DJANGO_ALLOWED_HOSTS=www.your-domain.com
DATABASE_URL=postgres://veyra:…@db-host:5432/veyra
DATABASE_CONN_MAX_AGE=60
FRONTEND_URL=https://www.your-domain.com
BACKEND_URL=https://www.your-domain.com
CSRF_TRUSTED_ORIGINS=https://www.your-domain.com
PAYOUT_DETAILS_KEY=…
PRIVATE_MEDIA_ROOT=/srv/veyra/private_media
TASKS_RUN_INLINE=False
OPERATIONS_EMAIL=operations@your-domain.com
EMAIL_HOST=…  EMAIL_HOST_USER=…  EMAIL_HOST_PASSWORD=…  DEFAULT_FROM_EMAIL=VEYRA <hello@your-domain.com>
MEDIA_BUCKET=…  MEDIA_ACCESS_KEY_ID=…  MEDIA_SECRET_ACCESS_KEY=…  MEDIA_ENDPOINT_URL=…  MEDIA_PUBLIC_URL=https://media.your-domain.com
```

What production turns on by itself (`backend/config/settings/prod.py`):

- `DEBUG` off, HTTPS redirect, and HSTS for 30 days. Raise it with `DJANGO_SECURE_HSTS_SECONDS` once HTTPS is settled.
- Secure, HttpOnly session cookie; secure CSRF cookie.
- `X-Frame-Options: DENY`, `nosniff` and `same-origin` referrer policy.
- API documentation only for signed-in Django staff.
- A shared database cache, so rate limits count across every worker.
- Hashed, compressed static files served by WhiteNoise.
- S3 media when `MEDIA_BUCKET` is set.

The server must pass `X-Forwarded-Proto: https` to Django; production trusts that header to tell HTTPS apart.

## First deployment

From `backend/`, with the environment above loaded:

```
pip install -r requirements.txt
python manage.py check --deploy          # must report no issues
python manage.py migrate                 # creates every table
python manage.py createcachetable        # the shared cache used for rate limits
python manage.py collectstatic --noinput # Django admin and API docs assets
python manage.py createsuperuser         # the first Super Admin, see below
```

Start the processes:

```
gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 3 --timeout 60
python manage.py run_tasks
```

Build and upload the storefront, from `frontend/`:

```
npm ci
VITE_API_BASE_URL=https://www.your-domain.com/api/v1 VITE_MEDIA_BASE_URL=https://media.your-domain.com npm run build
```

Upload `frontend/dist`. Configure the host to answer unknown paths with `index.html`, because routing happens in the
browser. Cache `assets/*` for a year, since their names are hashed, and don't cache `index.html`.

Scheduled jobs (cron example):

```
*/5 * * * *  cd /srv/veyra/backend && python manage.py expire_unpaid_orders
*/5 * * * *  cd /srv/veyra/backend && python manage.py release_expired_reservations
*/5 * * * *  cd /srv/veyra/backend && python manage.py apply_scheduled_prices
30 3 * * *   cd /srv/veyra/backend && python manage.py clear_old_guest_bags
```

Do **not** run `seed_catalogue` in production: it loads the sample brands and products used in development, and it
refuses when `DEBUG` is off. If a database was copied from development, remove the samples with
`python manage.py seed_catalogue --remove --allow-production`.

## Creating the Super Admin

Staff roles are never available through sign-up or the API. The first Super Admin is created on the server:

```
python manage.py createsuperuser
```

It asks for an email and a password. The account is created as staff with the Super Admin role and a verified email.
Then:

1. Sign in on the storefront with that email and open **/admin**.
2. Invite the rest of the team under **Staff and roles**. Give each person only the roles they need (Admin Staff,
   Finance Admin, Product Moderator, Support Agent, Marketing Manager). Don't make anyone else a Super Admin unless
   they truly need everything.
3. Fill in **Settings**: settlement policy, listing rules, deal settings, markup rules and delivery zones.
4. Under **Website content**, replace the sample hero, banners and policy pages.

If the only Super Admin loses access, run `createsuperuser` on the server again for a new account, then suspend the
old one under Staff and roles.

## Updating

```
git pull
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
# restart gunicorn and run_tasks; rebuild and upload the frontend if it changed
```

Migrations only add things or change them in place. Stock, price history, the money ledger, payouts and the audit log
are append-only: the database refuses edits to them, so a migration can't quietly rewrite history.

## Separate API domain

If the API is on `api.your-domain.com` and the storefront on `www.your-domain.com`:

```
CORS_ALLOWED_ORIGINS=https://www.your-domain.com
CSRF_TRUSTED_ORIGINS=https://www.your-domain.com
SESSION_COOKIE_DOMAIN=.your-domain.com
CSRF_COOKIE_DOMAIN=.your-domain.com
```

Keep `SameSite=Lax`, because the two hosts are the same site. Use `None` only for entirely different domains, and
only over HTTPS. Build the frontend with `VITE_API_BASE_URL=https://api.your-domain.com/api/v1`.

## Media on the server's disk (no bucket)

Leave `MEDIA_BUCKET` empty and have the web server serve `backend/media/` at `/media/`, for example in nginx:

```
location /media/ { alias /srv/veyra/backend/media/; expires 1y; add_header Cache-Control "public, immutable"; }
```

Never serve `PRIVATE_MEDIA_ROOT`. Original uploads and seller documents are only reached through views that check
who is asking.

## Backups

| What | How | How often |
| --- | --- | --- |
| PostgreSQL | The provider's automated backups with point-in-time recovery, plus `pg_dump -Fc` kept off-site | Daily, keep 30 days |
| `PRIVATE_MEDIA_ROOT` | Copy to separate, private storage (seller documents, original photos) | Daily |
| Public media bucket | Turn on versioning, or copy the bucket | Weekly |
| `PAYOUT_DETAILS_KEY`, `DJANGO_SECRET_KEY` | A password manager, apart from the database backups | When they change |

Test a restore before launch: restore the dump into a new database, point a staging copy at it, and sign in.

## Health and monitoring

- `GET /api/v1/health/` answers `{"status": "ok", "database": "ok", …}` when the database is reachable. Use it for the
  host's health check.
- Logs go to standard output. `LOG_LEVEL` sets the detail. Server errors are also sent to staff as system alerts, and
  copied to `OPERATIONS_EMAIL` when it is set.
- The admin dashboard's **Audit log** records every staff action, sign-in and export.
- Failed background tasks are recorded with their error. Check the task worker is running if photos stay "processing".

## Before launch checklist

- [ ] `python manage.py check --deploy` reports no issues on the server
- [ ] HTTPS certificate in place and HTTP redirects to HTTPS
- [ ] Real SMTP sends a verification email that arrives
- [ ] A photo uploaded by a seller appears on the product page (bucket or `/media/` serving works)
- [ ] `run_tasks` and the four scheduled jobs are running
- [ ] Super Admin created; sample content replaced; policies reviewed
- [ ] Backups configured and one restore tested
- [ ] `seed_catalogue` has not been run, or its sample data has been removed
