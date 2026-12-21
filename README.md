Parish Hub

Setup
  python -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  python manage.py migrate
  python manage.py bootstrap --parish "St Paul's Parish" --diocese Mutare --deanery "Mutare Deanery" --email you@parish.org --first-name Your --last-name Name --outstation Bvirindi --outstation "St Luke"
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


## Finance

The `finance` app adds a parish-scoped finance workspace with:
- Finance dashboard and date-range summaries.
- Cash and bank accounts with opening balances and opening dates.
- Separate income and expense categories, with create/edit/activate controls.
- Income receipts and expense payments with references, payee/payer, notes, draft and posted states.
- A two-sided cashbook showing opening balance b/d, receipts, payments, closing balance c/d and balanced totals.
- Date, account, category, type and status filters.
- Category reports and CSV exports.
- Voiding instead of hard deletion so a transaction remains in the parish financial history.

After updating an existing installation, run:

```bash
python manage.py migrate
```

Users need the `finance.view`, `finance.create`, and `finance.edit` permissions as appropriate. The default Treasurer role receives finance access through `accounts.permissions.DEFAULT_ROLES`. Create at least one cash/bank account and income/expense categories before entering transactions.

Accounting note: each cashbook is a receipts-and-payments book for a selected account or all accounts. The opening balance is carried from the account's opening balance and posted prior transactions; the closing balance is automatically carried forward. Draft and void entries do not affect balances.

## Future roadmap: Guild finance integration

A planned enhancement is to connect Guilds & Congregants with the Finance module. In a future release, each guild will be able to maintain its own financial records, including contributions, income, expenses and guild-level reports. The parish treasurer will also be able to view consolidated financial information across all guilds from the parish finance workspace.

This is a future capability and is not part of the current guild or Finance implementation.

## Organisational hierarchy

The organisational structure is:

`Diocese → Deanery → Parish → Outstation`

- A diocese contains multiple deaneries.
- A deanery belongs to exactly one diocese and contains multiple parishes.
- A parish belongs to one deanery and contains multiple outstations.
- An outstation belongs to exactly one parish.
- Deanery names are unique within a diocese. Parish names are checked for uniqueness within a deanery. Outstation names are unique within a parish.
- Parish retains its diocese foreign key for compatibility with existing diocesan reporting; the model derives it from the selected deanery on save.
- Existing parishes are migrated into an `Unassigned Deanery` under their existing diocese. Parishes without a diocese are placed under an explicit `Unassigned Diocese` and `Unassigned Deanery`; administrators should reassign these records.

Superusers manage deaneries from the Parishes area → Deaneries tab. Create a deanery under its diocese before creating or assigning parishes. Editing a parish's deanery is done from the platform parish editor. Parish outstations remain managed from the parish workspace.

## Multi-parish
Each user has a membership per parish (role, locations). Users with several parishes switch from the account menu. Only superusers can see other parishes, add parishes and members (Parishes menu), or open any diocese. Diocese overseers (added from Parishes) get read-only finances, congregants, families, sacraments, guilds and totals for their own diocese.

    python manage.py bootstrap --parish "St Mary's" --email admin@stmarys.org --first-name A --last-name B
    python manage.py parish_access --email x@y.org --parish "St Mary's" --role Secretary
    python manage.py parish_access --parish "St Mary's" --diocese Mutare --deanery "Mutare Deanery"
    python manage.py createsuperuser

Email settings are for superusers. Shared roles are read only for parishes.

## Leadership and governance

Parish Hub includes a Leadership and Governance module for committees at Diocese, Deanery, Parish and Outstation level. It supports chairman, vice chairman, secretary, vice secretary, treasurer and multiple committee members. The default tenure is four years and can be changed in Settings → Governance. See `documentation/LEADERSHIP-GOVERNANCE.md` for the data model, lifecycle, permissions and deployment notes.

### Meetings and resolutions

Parish Hub includes a Meetings module for scheduling meetings at Diocese, Deanery, Parish and Outstation level. It supports agenda planning, attendance, minutes, resolutions and assigned follow-up actions. See `documentation/MEETINGS-MINUTES-RESOLUTIONS.md` for details and deployment instructions.

## Document and Records Management

The `records` application maintains official document registers across Diocese, Deanery, Parish and Outstation scopes. It supports categorized records, publication and archival status, immutable file versions, authenticated downloads and hierarchical permissions. See `documentation/DOCUMENT-AND-RECORDS-MANAGEMENT.md`.

## Communication and Notifications

The `communications` application provides targeted announcements, official circulars, meeting invitations and urgent notices across Diocese, Deanery, Parish and Outstation scopes. It includes draft/scheduled/published/archived lifecycles, in-app notification inboxes, read tracking, optional email delivery, links to meetings and official records, and a scheduled-publishing management command. The first release sends to active Parish Hub user accounts; SMS and WhatsApp integrations are future work. See `documentation/COMMUNICATIONS-AND-NOTIFICATIONS.md`.

To publish scheduled announcements automatically, run `python manage.py publish_scheduled_announcements` from cron or an existing task scheduler every few minutes. Configure and test the existing email backend before enabling email delivery.

## Institutional Intelligence

The `institutional_intelligence` app provides a permission-scoped, read-only institutional overview and hierarchical membership comparisons. Phase 1 covers organisational coverage, membership snapshots, demographic completeness and outstation distribution. Phase 2 compares accessible dioceses, deaneries, parishes or outstations according to the selected organisational scope. Phase 3 adds append-only membership events, status baselines, growth and active-member snapshots. See `documentation/INSTITUTIONAL-INTELLIGENCE-PHASE-1.md`, `documentation/INSTITUTIONAL-INTELLIGENCE-PHASE-2.md` and `documentation/INSTITUTIONAL-INTELLIGENCE-PHASE-3.md` for metric definitions, limitations and verification instructions.


Institutional Intelligence Phase 3 documentation: `documentation/INSTITUTIONAL-INTELLIGENCE-PHASE-3.md`.
