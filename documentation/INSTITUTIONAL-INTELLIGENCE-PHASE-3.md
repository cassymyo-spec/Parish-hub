# Institutional Intelligence — Phase 3: Membership History and Growth Analytics

## Objective

Phase 3 introduces an event-led membership history so Parish Hub can report registrations, changes in membership status, reactivations and active-member snapshots over time. The implementation extends the existing `people` app and consumes its history from the read-only `institutional_intelligence` analytics layer.

## What is implemented

- `people.MembershipEvent` is an append-only event record linked to a parish and a stable congregant UUID snapshot. It deliberately has no cascading congregant foreign key, so member deletion does not require editing past events.
- Congregant creation records a `registered` event.
- Changes to `status` record a `status_changed` event with the previous and new status.
- Changes to outstation assignment record a `location_changed` event.
- The event keeps a member-name and independent congregant-UUID snapshot so historical entries remain readable and active-member snapshots remain correct if the congregant row is later removed.
- Existing congregants receive a backfilled registration event using their original `created_at` date and a status baseline event dated at migration time.
- A parish-level baseline marker establishes the tracking start even when a parish has no congregants at migration time.
- PostgreSQL row-level security restricts event reads to accessible parishes and permits inserts only in the selected writable parish (or for platform administrators). No update/delete policy is provided for the history table.
- Institutional Intelligence displays period registrations, moved-away transitions, deceased transitions, reactivations, net active-member movement, monthly activity and opening/closing active-member snapshots where reliable.

## Event definitions

| Event | Meaning |
|---|---|
| `registered` | A congregant record was created. |
| `status_changed` | A congregant's membership status changed; previous and new values are retained. |
| `status_baseline` | A migration-time snapshot of the status of an existing congregant, or a parish tracking-start marker. |
| `location_changed` | A congregant was assigned to a different outstation or moved to the main-church/unassigned location. |
| `removed` | A congregant record was deleted; the independent congregant UUID and member-name snapshot remain in the history. |

## Metric definitions

- **Registrations:** number of `registered` events in the selected period.
- **Moved away:** status changes into `moved` during the selected period.
- **Deceased:** status changes into `deceased` during the selected period.
- **Reactivated:** status changes from `moved` or `deceased` to `active`.
- **Removed records:** congregant records deleted during the selected period. Deleting an active member also counts as an active departure for net-change calculations.
- **Net active change:** active registrations minus transitions from active to a non-active status, plus reactivations. A move from `moved` to `deceased` does not reduce active membership a second time.
- **Active-member snapshot:** for each currently retained congregant, the latest recorded status event on or before the snapshot date determines whether the member was active. The latest recorded location event determines historical outstation placement.

## Historical data limitations

The application cannot infer past status changes from the current `Congregant.status` value. The migration therefore:

1. Preserves original registration dates from `Congregant.created_at`.
2. Records the current status as a baseline effective on the migration date.
3. Does not fabricate status changes before that baseline.

Opening and closing active-member snapshots are displayed only when the selected period begins after the tracking baseline. If an institution needs a trustworthy status history before migration, that information must be imported from an independently verified historical source.

The normal Django model-save path records events. Direct `QuerySet.update()`, raw SQL, and bulk operations bypass model signals; do not use them for membership status/location changes unless the operation also explicitly writes the corresponding event. This phase does not provide a general bulk-import service. The append-only table is protected against ordinary update/delete operations by PostgreSQL RLS policies.

## Security and tenancy

- Event records are parish-scoped.
- Analytics receives only the `accessible_parishes(user)` queryset already used by Institutional Intelligence.
- PostgreSQL RLS independently constrains event visibility to `parish_hub.parish_ids`.
- Event inserts require the selected parish write context or platform-admin context.
- Historical events retain a parish reference (`PROTECT`) so the audit trail cannot be silently removed by deleting the parish.

## Files changed

- `people/models.py`
- `people/apps.py`
- `people/signals.py`
- `people/migrations/0002_membershipevent.py`
- `access_control/migrations/0007_membership_history_rls.py`
- `institutional_intelligence/services/membership_history.py`
- `institutional_intelligence/services/overview.py`
- `templates/institutional_intelligence/dashboard.html`
- `institutional_intelligence/tests/test_membership_history.py`

## Deployment

Apply migrations:

```bash
python manage.py migrate
python manage.py check
python manage.py test institutional_intelligence people
```

The migration creates the event table, backfills registration and baseline events, and then enables PostgreSQL row-level security. Backfill is batched to avoid loading all congregants into memory at once.

## Not included in this phase

- Verified import of external historical membership registers.
- Cross-parish transfer workflows and paired transfer-out/transfer-in events.
- Reconciliation tools for historical event corrections.
- Forecasting, cohort retention, or predictive membership analytics.
- Scheduled PDF/Excel exports.
