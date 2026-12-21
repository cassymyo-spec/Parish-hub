# Parish Hub security model

## Identity, permission and scope

Every protected operation must pass three checks:

1. The user is authenticated and active.
2. The user has the required permission code.
3. The user has an active organisational grant for the target parish.

`access_control.policies` is the central policy engine. Views and templates should not independently infer access from role names, UI visibility or a submitted parish ID.

- `ParishMembership` is the direct parish-level membership and the source of operational write access.
- `OrganizationMembership` is a read-only grant at diocese or deanery level. It may grant only codes in the oversight allow-list.
- A deanery grant covers only parishes assigned to that deanery. A diocese grant covers only parishes assigned to that diocese.
- The active parish selector is populated from `accessible_parishes()`. A session-supplied parish ID is accepted only if it is in that set.
- Every resource detail/edit/delete path must scope its object lookup to the active parish. UUIDs are identifiers, not authorisation.

## Data integrity

- Shared `SyncModel` validation rejects foreign-key relationships where both records have different `parish_id` values.
- M2M signals reject cross-parish outstation assignments and guild advisor assignments.
- Forms must continue to restrict foreign-key querysets to the active parish and the user's allowed outstations.
- Do not use unvalidated `bulk_create()` or `QuerySet.update()` to change tenant foreign keys. Those operations bypass model `save()` validation.

## PostgreSQL RLS

The `access_control` migrations install PostgreSQL row-level policies on operational parish tables and hierarchy metadata.

- Operational SELECT policies allow only the user's accessible parish UUID set (or a platform administrator context).
- Restrictive INSERT/UPDATE/DELETE policies require the selected parish and a direct active parish membership context. Higher-level oversight is read-only.
- Diocese, deanery and parish metadata are filtered by the user's hierarchy grants.
- Organisation membership rows are visible to the member and platform administrators; only platform administrators may change them.
- User and role tables remain protected by the central application policy because login and password-reset flows need pre-authentication account lookup. `visible_users()` and `Role.available(parish)` remain the required scoped access paths.

`RLSContextMiddleware` must run immediately after Django `AuthenticationMiddleware`, before `ActiveParishMiddleware`. It seeds the authenticated session user ID before Django resolves the lazy user, discovers the allowed parish set, and uses transaction-local PostgreSQL settings. `ActiveParishMiddleware` then sets the selected parish and write flag. Transaction-local settings are cleared automatically when the request transaction ends.

For login and password-reset requests that authenticate or resolve a user after middleware has run, `activate_request_context()` refreshes the transaction-local RLS context before login signals and audit writes.

### Production database requirements

1. Use PostgreSQL in production.
2. The runtime database role must not be a PostgreSQL superuser, must not own tenant tables and must not have `BYPASSRLS`. Use a separate migration/table-owner role.
3. Apply all migrations before enabling application traffic.
4. Run PostgreSQL integration tests using the same runtime role. SQLite does not enforce RLS.
5. Review active policies after deployment with `pg_policies`.
6. Background jobs and management commands that access protected tables must use `access_control.context.tenant_context(...)` with an explicit parish or `platform_admin=True`. Never reuse a prior request's context.

## Verification

The suite includes:

- Cross-parish UUID route isolation across the application URL set.
- Foreign IDs in forms and lookup endpoints.
- Deanery-only access, sibling-deanery and other-diocese denial.
- Inactive membership revocation.
- Read-only oversight permission enforcement.
- Cross-parish model-link rejection in people, finance, sacraments and guilds.
- Cross-parish M2M rejection and multi-parish membership regression coverage.
- Diocesan overview metric permission checks.

Run:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py test
```

The build environment used to prepare this patch did not have Django installed and could not access package indexes. Python syntax compilation succeeded, but the Django test suite and PostgreSQL migration execution have not yet been run. Treat those as required pre-deployment verification, not as completed checks.

## Existing follow-up security work

- `Congregant.national_id` remains plain text and searchable; evaluate encryption and exact-match search.
- Confirm forwarded client IP handling in `accounts/throttle.py` trusts only the configured reverse proxy.
- Confirm the service worker does not cache authenticated HTML or HTMX responses.
- Review `/admin/` exposure and restrict it to trusted operators.
- Keep encrypted off-server backups and review access to certificate uploads.
