# Parish Hub: hierarchy and security phase

## Organisational hierarchy

- A `Diocese` contains multiple `Deanery` records.
- Each `Deanery` belongs to exactly one diocese.
- Each `Parish` belongs to one deanery; its existing `diocese` field is retained for compatibility and derived from the deanery.
- Each `Outstation` belongs to one parish.
- Deanery names are unique within a diocese. Existing parish IDs and records are preserved by the hierarchy migration.

## Centralised permissions and scope

- `access_control.policies` is the authoritative application policy layer for active users, parish/deanery/diocese scope and effective permission codes.
- `accounts.permissions.require()` delegates to that policy. Navigation, template permission checks, dashboard metrics and the diocesan overview use the same policy.
- Direct active `ParishMembership` records are required for parish operational writes. `OrganizationMembership` is read-only and grants only explicitly selected oversight codes.
- Deanery access is limited to parishes in that deanery. Diocese access is limited to parishes in that diocese. Sibling deaneries and other dioceses are excluded.
- Cross-parish foreign-key links are rejected by the shared `SyncModel` validation. User outstation assignments, membership outstation assignments and guild advisor assignments are also checked at M2M insertion time.
- Diocesan overview metrics are individually permission-gated. A user with only `parish.view` can see the authorised parish names but not finance, congregant or sacrament totals.

## PostgreSQL Row-Level Security

- Operational parish tables retain tenant read policies and now have restrictive write guards. Hierarchical oversight can read authorised descendant parishes but cannot write operational records through the database context.
- Parish, deanery and diocese metadata have hierarchy-aware read policies. Organisation memberships are private to their member and writable only by platform administrators.
- The selected parish and `can_write` context are set after active membership resolution. The RLS middleware must run immediately after Django `AuthenticationMiddleware` and before `ActiveParishMiddleware`.
- Authentication and role lookup tables remain under the central application policy because login and password-reset flows must resolve an account before an authenticated tenant context exists. User-list/detail queries remain scoped through `visible_users()`; role queries remain scoped through `Role.available(parish)`.
- `access_control.context.tenant_context(...)` is provided for trusted management commands and background jobs. Supply an explicit `parish_id` or `platform_admin=True`.

## Deployment

Back up the production database first. Deploy the code and run:

```bash
python manage.py migrate
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Run the PostgreSQL suite against a dedicated test database using the same non-owner, non-superuser application role used in production. The runtime database role must not have `BYPASSRLS`. Do not use a PostgreSQL superuser or table-owner role for normal application traffic. SQLite tests do not exercise PostgreSQL RLS policies.

After migration, verify policies with:

```sql
SELECT tablename, policyname, permissive, roles, cmd, qual, with_check
FROM pg_policies
WHERE schemaname = current_schema()
ORDER BY tablename, policyname;
```

The migration and test code has been syntax-checked in this build environment. Full Django checks and runtime tests still need to be run in the project's environment because Django is not installed in the build container.

## Existing follow-up security work

- `Congregant.national_id` remains plain text and searchable. Consider encryption and exact-match search.
- Confirm `accounts/throttle.py` trusts forwarded client IP headers only from the configured reverse proxy.
- Confirm the service worker never caches authenticated HTML or HTMX responses.
- Review `/admin/` exposure and consider removing it or restricting it to a separate operator-only route.
- Keep encrypted off-server backups and review retention/access controls for certificates and uploaded files.

## Meetings, Minutes and Resolutions

The `meetings` app adds meeting scheduling and follow-up workflows at Diocese, Deanery, Parish and Outstation scope. It includes agenda items, attendance, versioned minutes, resolutions and action items. The app uses `meetings.view/create/edit/delete` permission codes, central policy checks and hierarchical PostgreSQL RLS. See `documentation/MEETINGS-MINUTES-RESOLUTIONS.md` for the model and deployment guide.


## Document and Records Management

The `records` app adds official document registration, category and status management, versioned file uploads, authenticated downloads, archival, centralized `records.*` permissions and PostgreSQL RLS. Full details and deployment notes are in `documentation/DOCUMENT-AND-RECORDS-MANAGEMENT.md`. Production media storage must remain private; direct public serving of `MEDIA_ROOT/private_records/` must be blocked.
