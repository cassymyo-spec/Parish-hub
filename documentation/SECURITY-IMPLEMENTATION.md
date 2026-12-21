# Parish Hub — Security and Access-Control Implementation

**Document type:** Engineering implementation record  
**Project:** Parish Hub  
**Scope:** Hierarchical access control, tenant isolation, data-integrity enforcement, PostgreSQL Row-Level Security (RLS), and security regression coverage  
**Status:** Implemented in code; runtime and PostgreSQL verification still required before production deployment

---

## 1. Purpose

This document records the security work added to Parish Hub to support a multi-diocese, multi-deanery, multi-parish environment. Its purpose is to explain the design, the main code changes, how access is evaluated, how tenant boundaries are protected, and what must be verified during deployment.

The security model is intended to ensure that a user can access only the organisational records and parish data covered by their active membership and permission grants. It also aims to prevent users from gaining access by changing a URL, submitting another tenant's identifier, or creating relationships between records belonging to different parishes.

## 2. Organisational hierarchy

Parish Hub uses the following hierarchy:

```text
Diocese
  └── Deanery
        └── Parish
              └── Outstation
```

- A diocese can contain multiple deaneries.
- Each deanery belongs to one diocese.
- A parish belongs to one deanery. The existing parish diocese relationship is retained for compatibility and must remain consistent with the deanery.
- Each outstation belongs to one parish.

A deanery-level grant is limited to parishes in that deanery. It does not grant access to sibling deaneries. A diocese-level grant is limited to parishes in that diocese.

## 3. Centralised access-control policy

### 3.1 Policy location

`access_control/policies.py` is the central application policy layer. Views, templates and other application code should use these policy functions rather than independently interpreting role names or trusting a submitted tenant identifier.

The principal functions are:

| Function | Responsibility |
|---|---|
| `accessible_parishes(user)` | Returns active parishes covered by the user's active direct or organisational grants. |
| `can_access_parish(user, parish)` | Checks whether a user can access a parish. |
| `can_access_deanery(user, deanery)` | Checks whether a user has access to a deanery through an accessible parish. |
| `can_access_diocese(user, diocese)` | Checks whether a user has access to a diocese through an accessible parish or legacy diocesan assignment. |
| `can_access_outstation(user, outstation)` | Checks outstation access through its owning parish. |
| `permission_codes_for(user, parish)` | Resolves the effective permission codes for a specific parish. |
| `has_permission(user, code)` | Checks authentication, active status, current parish scope and the requested permission. |
| `scope_queryset(user, queryset, parish_field)` | Restricts a parish-owned queryset to the user's accessible parishes. |

`accounts.permissions.require()` delegates to the central policy so permission checks have one authoritative implementation.

### 3.2 Membership types

**Direct parish membership (`ParishMembership`)**

- Grants access to the specified parish when active.
- Resolves the parish role and its permission codes.
- Is required for operational write access.
- Does not grant access to other parishes merely because they share a deanery or diocese.

**Organisational membership (`OrganizationMembership`)**

- Can be scoped to a diocese or a deanery.
- Grants access only to the matching organisational scope and its descendant parishes.
- Is read-only for parish operational data.
- Can grant only explicitly selected oversight permission codes from the oversight allow-list.
- Cannot be used to grant operational write permissions.

Legacy diocesan overseer assignments remain supported by the policy layer for compatibility.

### 3.3 Permission evaluation

For a normal protected operation, the application must establish all of the following:

1. The user is authenticated.
2. The user account is active.
3. The target parish is within the user's active access scope.
4. The user has the requested permission code in that parish context.

A superuser is treated as a platform administrator by the application policy. For ordinary users, a hierarchical organisational grant does not become a parish operational membership.

The active parish selector must not trust a parish ID supplied by the browser unless that ID is present in the user's accessible parish set.

## 4. Tenant data isolation

### 4.1 Query scoping

Tenant-owned object lookups must be restricted to the active or otherwise authorised parish before an object is returned. A UUID or database primary key is an identifier, not proof of authorisation.

The central `scope_queryset()` helper provides a reusable way to restrict querysets with a parish foreign key. Existing scoped helpers such as `visible_users()` and `Role.available(parish)` remain important for user and role lookups.

### 4.2 Cross-parish relationship validation

`core/models.py` extends the shared `SyncModel.save()` flow with tenant-link validation. Where a related object has a `parish_id`, the relationship is checked against the owning record's parish. A mismatch is rejected rather than silently creating a cross-parish relationship.

User foreign keys are intentionally exempt from this generic check. A user may have memberships in more than one parish, and the user's current/default `parish_id` does not represent every valid membership.

Additional many-to-many validation is applied to:

- User-to-outstation assignments.
- Parish-membership-to-outstation assignments.
- Guild-advisor-to-congregant assignments.

These checks reject relationships that cross parish boundaries.

### 4.3 Operations that bypass model validation

Django `bulk_create()` and `QuerySet.update()` do not call each model instance's `save()` method. They can therefore bypass the shared tenant-link validation described above.

Do not use these operations to create or change tenant foreign-key relationships unless equivalent validation is explicitly performed first. Database constraints and PostgreSQL RLS are additional safeguards, not a reason to omit application validation.

## 5. PostgreSQL Row-Level Security

### 5.1 Migrations

The access-control migrations include:

- `access_control/migrations/0001_postgresql_rls.py` — initial RLS policies for parish-owned operational tables.
- `access_control/migrations/0002_membership_bootstrap_policy.py` — allows the authenticated user to read their own parish-membership rows while the request's allowed parish context is being established.
- `access_control/migrations/0003_hierarchical_rls.py` — adds restrictive operational write guards, hierarchy-aware policies for diocese/deanery/parish metadata, organisation-membership policies, and protection for the diocesan overseer relationship table.

The operational table policies limit reads to the user's accessible parish set or a platform-administrator context. Restrictive write policies require a selected parish and a direct active parish membership context. Higher-level organisational oversight is therefore read-only at the database policy layer.

### 5.2 Request context and middleware order

`RLSContextMiddleware` establishes transaction-local PostgreSQL settings for the request. It must be placed:

1. After Django `AuthenticationMiddleware`.
2. Before `ActiveParishMiddleware`.

The RLS middleware reads the authenticated session identity, establishes a restricted bootstrap context, resolves the user's accessible parish IDs, and sets the allowed parish context. The active-parish middleware then resolves the selected parish and write eligibility.

The middleware uses transaction-local settings so request context does not persist into a later database transaction. It also restores prior local settings when possible, which is relevant to nested transactions used by Django tests.

Authentication and password-reset flows may resolve or authenticate a user after the middleware has already processed an anonymous request. `activate_request_context()` refreshes the RLS context for those flows before login signals and audit writes.

### 5.3 Tables not protected by RLS

The user and role tables are intentionally kept under central application-level scoping rather than the new tenant RLS policies. Authentication and password-reset flows need to resolve an account before an authenticated tenant context exists.

This means application-level scoping remains mandatory:

- Use `visible_users()` for user lists and lookups.
- Use `Role.available(parish)` for role selection and role queries.
- Do not expose unrestricted user or role querysets from views, APIs, exports or background jobs.

### 5.4 Runtime database role requirements

The normal application database role must:

- Not be a PostgreSQL superuser.
- Not own the tenant tables.
- Not have the `BYPASSRLS` attribute.

Use a separate migration/table-owner role for schema changes. If the application connects as a superuser, table owner without `FORCE ROW LEVEL SECURITY`, or a role with `BYPASSRLS`, the intended RLS protection may be bypassed.

## 6. Background jobs and management commands

Code that accesses protected tenant tables outside a web request must establish an explicit context using `access_control.context.tenant_context(...)`.

Use an explicit parish context for parish work, for example:

```python
from access_control.context import tenant_context

with tenant_context(parish_id=parish_id):
    # Perform work for this parish only.
    ...
```

For trusted platform-wide maintenance, use the platform-administrator context only where the job genuinely requires it:

```python
with tenant_context(platform_admin=True):
    # Perform explicitly authorised platform maintenance.
    ...
```

Never rely on a context left behind by a previous request or task. Keep platform-wide jobs narrowly scoped, audited and inaccessible to ordinary users.

## 7. Diocesan overview and information disclosure

The diocesan overview checks effective permission codes for each accessible parish before retrieving or displaying sensitive metrics.

- Finance totals require `finance.view`.
- Congregant totals require `congregants.view`.
- Sacrament totals require `sacraments.view`.
- Finance navigation links are shown only where `finance.view` is available.

A user with permission to see parish names does not automatically receive finance, congregant or sacrament totals. Hidden metrics are rendered as unavailable rather than exposing the underlying values.

## 8. Regression and security tests

Security regression coverage has been added in `access_control/tests.py`, alongside the existing application isolation tests.

The added coverage includes:

- Deanery-only scope and denial of sibling-deanery and foreign-diocese access.
- Revocation when a membership becomes inactive.
- Read-only organisational oversight.
- Rejection of cross-parish links in people, finance, sacrament and guild records.
- Rejection of cross-parish many-to-many assignments.
- Confirmation that one user can hold valid memberships in multiple parishes.
- Denial of foreign-parish records through People, Sacraments, Guilds and Finance query paths.
- Permission-gated diocesan overview metrics.

The existing isolation tests also cover foreign UUID routes, submitted foreign IDs and cross-parish access patterns. These tests are intended to prevent regressions as new modules and endpoints are added.

## 9. Deployment and verification procedure

Back up the production database and confirm that a tested restore is available before applying migrations.

Install the project's dependencies in the deployment environment, then run:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py migrate
python manage.py test
```

Run the RLS integration suite against PostgreSQL using the same non-owner, non-superuser application role that will be used in production. SQLite does not enforce PostgreSQL RLS and cannot validate the database isolation layer.

After migration, inspect the active policies:

```sql
SELECT tablename, policyname, permissive, roles, cmd, qual, with_check
FROM pg_policies
WHERE schemaname = current_schema()
ORDER BY tablename, policyname;
```

Before enabling production traffic, verify at minimum:

- All migrations applied successfully.
- The application database role has the required restricted attributes.
- A direct parish member can access only their authorised parish data.
- A deanery member can read only authorised descendant parishes and cannot write operational records.
- A diocese member cannot access another diocese.
- Changing a UUID or submitting a foreign parish ID does not reveal or modify another parish's data.
- Background jobs establish and clear explicit tenant context.

## 10. Known limitations and follow-up work

The following items are not represented as completed by this implementation and should be addressed or explicitly accepted before production:

1. **Runtime verification:** Django checks, migrations and tests must be executed in an environment with the project's dependencies and PostgreSQL available. Python syntax compilation alone does not prove that migrations or policy SQL execute correctly.
2. **National ID protection:** `Congregant.national_id` remains plain text and searchable. Evaluate encryption, access restrictions, retention and exact-match search requirements.
3. **Forwarded IP trust:** Confirm that `accounts/throttle.py` accepts forwarded client IP headers only from the trusted reverse proxy.
4. **Service-worker caching:** Verify that authenticated HTML, HTMX responses and other private content are never cached by the service worker.
5. **Django admin:** Review `/admin/` exposure and restrict it to trusted operators or a separate administrative route.
6. **Backups and uploads:** Maintain encrypted off-server backups and review access controls and retention for certificates and uploaded documents.
7. **Bulk operations:** Review all uses of `bulk_create()` and `QuerySet.update()` that may change tenant relationships and ensure they cannot bypass tenant-link validation.

## 11. Files changed or introduced

The security phase primarily affects the following areas:

- `access_control/policies.py` — central permission and hierarchy policy functions.
- `access_control/context.py` — explicit tenant context for trusted non-request work and request-context activation.
- `access_control/middleware.py` — request-scoped PostgreSQL RLS context.
- `access_control/migrations/0002_membership_bootstrap_policy.py` — membership bootstrap policy.
- `access_control/migrations/0003_hierarchical_rls.py` — hierarchy-aware RLS and restrictive write policies.
- `access_control/tests.py` — hierarchy, permission, integrity and isolation regression tests.
- `accounts/permissions.py` and `accounts/models.py` — central permission delegation and membership relationship validation.
- `core/models.py` — shared tenant foreign-key validation.
- `core/views.py` and `templates/diocese.html` — permission-gated diocesan overview metrics.
- Related views, templates and navigation — central policy integration and scoped access checks.
- `IMPLEMENTATION-NOTES.md` and `SECURITY-NOTES.md` — concise operational and security notes.

This document is the detailed implementation record. The two root-level notes remain quick-reference summaries.

---

**Verification status:** The source was syntax-checked during preparation, but Django runtime checks, the test suite and PostgreSQL migration execution were not run in the build environment. Complete those checks in the target environment before treating the security phase as production-verified.
