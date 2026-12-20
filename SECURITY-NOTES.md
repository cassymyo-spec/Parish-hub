# Parish Hub: security and performance notes

## Before you deploy (the patch is secure by default, so these are required)
Set these environment variables on the server, or the app will refuse to start:

| Variable | Value |
|---|---|
| `SECRET_KEY` | 50+ random characters (`python -c "import secrets;print(secrets.token_urlsafe(60))"`) |
| `ALLOWED_HOSTS` | your domain, e.g. `parish.example.com` |
| `CSRF_TRUSTED_ORIGINS` | `https://parish.example.com` |
| `DEBUG` | leave unset in production (set `DEBUG=1` only on your dev machine) |
| `FIELD_ENCRYPTION_KEYS` | optional, a Fernet key for the stored mail password |
| `REDIS_URL` | optional but recommended: shared cache so the login lockout works across all workers |
| `SECURE_SSL_REDIRECT=0` | only if HTTPS is not set up yet |

Then run:
```
pip install -r requirements.txt
python manage.py makemigrations accounts   # adds the two activity-log indexes
python manage.py migrate
python manage.py collectstatic --noinput   # builds hashed, compressed static files
python manage.py test
```
Existing passwords keep working; they are upgraded to Argon2 the next time each person signs in.

## Content-Security-Policy rollout
The policy ships in report-only mode, so nothing can break. Open the app, use every page, and check the browser console for
"Content Security Policy" messages. When it is quiet, set `CSP_ENFORCE=1`.
To tighten it further, move the inline `<script>` blocks into `app.js` and drop `'unsafe-inline'` from `script-src` (core/middleware.py).

## Not patched: needs files that were not in the zip
- `accounts/throttle.py`: confirm it stores attempts in the shared cache and that `client_ip` only trusts `X-Forwarded-For` from your own proxy.
- `templates/sw.js`: confirm the service worker never caches signed-in HTML or HTMX responses (only static files).
- `config/urls.py`: move `/admin/` to a secret path or remove it; the app has its own user management.
- `Congregant.national_id` is stored in plain text and searched with `icontains`. Consider encrypting it and searching by exact match.
- Add database indexes for the search fields (on Postgres use `pg_trgm` for `icontains`) once the register passes a few thousand people.
- Use PostgreSQL in production, and keep encrypted off-server backups.
- Roles are global, not per parish. Fine for one parish; scope them if you ever host several.
