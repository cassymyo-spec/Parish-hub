# Leadership and Governance

## Purpose

The Leadership and Governance module records committees and appointments at all four Parish Hub organisational levels: Diocese, Deanery, Parish and Outstation.

## Committee structure

Each committee can appoint:

- Chairman (one)
- Vice Chairman (one)
- Secretary (one)
- Vice Secretary (one)
- Treasurer (one)
- Committee Members (multiple)

A congregant may hold only one appointment in a given committee. The same person may hold a role in another committee at a different organisational level, subject to the scope validation rules.

## Tenure policy

The default tenure is four years. The policy is configured in Settings → Governance and is stored as a single governance policy record. Allowed values are 1–12 years.

The policy is copied onto each newly created committee. The committee stores its own `tenure_years`, `term_start` and calculated `term_end`, so changing the global policy does not rewrite historical or existing terms. Leap-day start dates resolve to the last day of February in the end year.

## Appointment rules

Appointments reference existing active congregant records. A congregant must belong to the selected committee's organisational scope:

- Diocese committee: congregant's parish belongs to that diocese.
- Deanery committee: congregant's parish belongs to that deanery.
- Parish committee: congregant belongs to that parish.
- Outstation committee: congregant belongs to that outstation.

Appointments cannot be dated before or after the committee term, and cannot be added to completed committees.

## Lifecycle

Only one active committee can exist for each organisational scope. When a term ends, an authorized user marks the committee as completed. The actual completion date is recorded separately from the planned term end date. This preserves the old committee and its appointments while allowing a successor committee to be created. Completed committee records remain visible as history and cannot be edited, receive new appointments, or have historical appointments deleted.

## Permissions and isolation

Governance uses the central Parish Hub permission codes:

- `governance.view`
- `governance.create`
- `governance.edit`
- `governance.delete`

Parish-level users can manage committees only for their currently selected parish and its outstations, subject to their assigned role permissions. Diocese and Deanery committees are managed by platform administrators under the current read-only hierarchical oversight policy. Visibility is filtered by the user's effective `governance.view` permission in each covered parish. PostgreSQL RLS is applied to committee, appointment and governance-settings tables by the governance RLS migration.

Leadership appointment is a governance record, not an application login or software role. Appointments do not automatically grant access to financial, congregant, user-management or other application features.

## Deployment

Apply migrations and run the application test suite in the target environment:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test governance access_control
```

The current build environment did not have Django or a PostgreSQL server available, so runtime checks and PostgreSQL RLS execution must be verified in the deployment environment using the non-owner runtime database role described in `SECURITY-IMPLEMENTATION.md`.
