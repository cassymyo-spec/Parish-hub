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

Records (added after user management)
  Congregants section, three tabs: Congregants, Families, Sections (/congregants/, /families/, /sections/).
  Sacraments section, three tabs: Baptisms, Confirmations, Marriages (/baptisms/ etc.).
  Certificates print from /certificates/<baptism|confirmation|marriage>/<id>/ (A4 landscape) and every print is logged.
  Certificate numbers are automatic per parish and year, for example BAP-2026-0001.
  Rules: one baptism per person, confirmation needs a baptism and cannot precede it, one head per family,
  people with sacrament records cannot be deleted. Outstation-limited users only see their own outstations.
  New record types can reuse core/crud.py (Resource) to get list, search, filters, modals and permissions.

Account menu
  The top-right avatar opens My profile, Change password, Dark/Light mode and Sign out.
  The Online indicator is gone; a small Offline pill appears in the top bar only when the connection drops.
Family form
  Adding or editing a family also adds and edits its members (each is a congregant). Sections can be picked or typed in place.
