Parish Hub

Setup
  python -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  python manage.py migrate
  python manage.py bootstrap --parish "St Paul's Parish" --email you@parish.org --first-name Your --last-name Name --outstation Bvirindi --outstation "St Luke"
  python manage.py runserver

Demo data (optional)
  python manage.py seed_demo
  Sign in as fr.moyo@stpauls.test with Parish2026!

Tests
  python manage.py test

Production
  Set DEBUG=0, SECRET_KEY, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS and the EMAIL_* variables.
  Set POSTGRES_DB (and POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST) to use PostgreSQL.
  Run collectstatic. WhiteNoise serves static files.

Layout
  Users is one section with two tabs: Users and Roles (roles live at /users/roles/).
  Dark mode toggle is in the sidebar footer; the choice is remembered per browser.
