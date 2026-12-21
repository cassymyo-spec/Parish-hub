# Institutional Intelligence — Phase 1

**Status:** Foundation and institutional overview  
**Django application:** `institutional_intelligence`  
**Dashboard route:** `/intelligence/`  
**URL name:** `institutional_intelligence:dashboard`

## 1. Purpose

Institutional Intelligence is Parish Hub's read-only analytics and decision-support layer. It presents permission-scoped institutional and membership information across the existing organisational hierarchy:

1. Diocese
2. Deanery
3. Parish
4. Outstation

The application consumes records owned by existing Parish Hub applications. It must not create a second source of truth or duplicate transactional records. Changes to membership, finance, sacramental, governance or other source records must continue to be made in their respective applications.

Phase 1 establishes the application boundary, dashboard entry point, organisational filters, membership snapshot, demographic data-quality indicators and outstation distribution. It is not yet the complete institutional-performance, financial or executive-insights suite.

## 2. Access control and organisational scope

- The dashboard requires an authenticated user.
- The user must have the `reports.view` permission.
- The overview service obtains the user's accessible parishes through `access_control.policies.accessible_parishes(user)`.
- Diocese, deanery, parish and outstation choices are derived from that accessible parish set.
- Submitted filter identifiers are checked against the corresponding accessible queryset before being applied. Invalid or out-of-scope identifiers are discarded rather than used to broaden access.
- The dashboard is a read-only reporting surface. It does not grant source-application write permissions.

All future analytics endpoints, exports, background jobs and insight detail views must apply the same organisational access policy. Do not trust organisation IDs supplied by a browser, query string, export request or queued task. Re-resolve scope from the requesting user's authorised organisational memberships.

## 3. Dashboard filters

The dashboard accepts the following optional query parameters:

| Parameter | Meaning |
|---|---|
| `start` | Inclusive start date in ISO format (`YYYY-MM-DD`) |
| `end` | Inclusive end date in ISO format (`YYYY-MM-DD`) |
| `diocese` | Diocese identifier |
| `deanery` | Deanery identifier |
| `parish` | Parish identifier |
| `outstation` | Outstation identifier |

The default reporting period starts on 1 January of the current local year and ends on the current local date. If the supplied start date is after the end date, the service swaps the dates. Invalid date strings fall back to the defaults. Date windows are bounded to a maximum of 3,660 days to keep historical scans predictable.

Organisational filters are hierarchical. A selected diocese constrains deaneries, parishes and outstations; a selected deanery constrains parishes and outstations; a selected parish constrains outstations and membership. An outstation filter further narrows the membership population.

Filter options remain within the user's accessible organisational hierarchy. The displayed scope counts describe the currently selected parish scope.

## 4. Phase 1 indicators

### 4.1 Organisational coverage

The overview reports counts for:

- Accessible dioceses represented in the selected parish scope.
- Active deaneries represented in the selected parish scope.
- Parishes in the selected scope.
- Active outstations in the selected scope.

These are coverage counts, not a qualitative rating of institutional performance.

### 4.2 Membership snapshot

Membership is sourced from `people.models.Congregant` and includes:

- Registered congregants.
- Active congregants (`status="active"`).
- Congregants marked as moved (`status="moved"`).
- Congregants marked as deceased (`status="deceased"`).
- New registrations created during the selected reporting period.

Registered, active, moved and deceased counts are current-state snapshots. The current implementation does not reconstruct historical membership status as it stood at a past date. `new_in_period` is based on the record's `created_at` date and the selected inclusive date range.

Do not describe the current-state counts as historical period-end totals. Historical membership reporting requires status-history or dated membership-event data and is a later capability.

### 4.3 Demographic coverage

The current snapshot includes:

- Recorded male count (`gender="M"`).
- Recorded female count (`gender="F"`).
- Unspecified/missing gender count (`gender=""`).
- Members with a recorded gender.
- Gender coverage percentage.
- Members with no date of birth.
- Missing-date-of-birth percentage.

The current percentage denominator is the registered membership count in the selected scope. A zero-member scope produces zero percentages. Gender coverage currently counts the explicit `M` and `F` values as recorded; if the source model later supports additional gender values, update the aggregation and its documentation so those values are not misclassified as missing.

### 4.4 Outstation distribution

The overview groups congregants by parish and outstation and reports the number of congregants in each group. Congregants without an assigned outstation are counted separately as `unassigned_outstation_members`.

The distribution is currently limited to the first 100 grouped rows, ordered by parish and outstation name. If the product needs complete large-scale distributions, implement pagination or a dedicated export rather than silently increasing an unbounded query.

### 4.5 Data-quality indicators

The current data-quality section exposes:

- Missing birth dates.
- Missing/unspecified gender.
- Members not assigned to an outstation.

These are record-completeness indicators. They should not be presented as evidence that a congregant is inactive or that an institution is non-compliant.

## 5. Implementation map

| Path | Responsibility |
|---|---|
| `institutional_intelligence/apps.py` | Django application configuration |
| `institutional_intelligence/urls.py` | Dashboard URL registration |
| `institutional_intelligence/views.py` | Authentication, `reports.view` check and dashboard rendering |
| `institutional_intelligence/services/overview.py` | Permission-scoped filters and overview aggregations |
| `institutional_intelligence/tests/test_overview.py` | Dashboard access, aggregation and isolation tests |
| `templates/institutional_intelligence/dashboard.html` | Dashboard presentation |
| `config/settings.py` | Application registration |
| `config/urls.py` | Root URL inclusion |

The service layer is the preferred home for reusable analytics queries. Keep views thin: validate access, call a service, and render or return the result. Do not place business aggregations in templates.

## 6. Running and verifying Phase 1

From the project root, activate the project's configured virtual environment and install its declared dependencies. Then run:

```bash
python manage.py check
python manage.py test institutional_intelligence
```

If the project uses a configured PostgreSQL database and migrations are pending, apply them using the project's normal deployment procedure:

```bash
python manage.py migrate
```

The Phase 1 application does not introduce a new analytics data model or migration; it reads existing organisational and congregant records.

The tests cover:

- An authorised hierarchical user can open the dashboard.
- Membership totals and selected status counts are aggregated.
- Members without an outstation are counted.
- A user cannot see an unrelated parish through the dashboard.
- A user without `reports.view` receives a forbidden response.

Run the complete project test suite and validate PostgreSQL row-level security behaviour in the deployment-like environment before release. A passing isolated test module is not a substitute for full integration and production-database verification.

## 7. Performance and reliability rules

- Aggregate at database level; do not load all congregants into Python to calculate totals.
- Keep every query bounded by the authorised organisational scope before aggregation.
- Use `select_related`/`prefetch_related` where related objects are rendered or traversed.
- Add indexes only after checking actual query plans and access patterns.
- Avoid caching sensitive aggregates across users or organisational scopes. Any cache key must include the effective authorised scope and all report filters.
- Future large exports should be generated asynchronously, with permission revalidation when the task starts and before the file is made available.
- Exports must show the selected organisational scope, date range, generation timestamp and any relevant data limitations.
- Missing or unavailable source data must be distinguishable from a true numeric zero.

## 8. Catholic sacramental and pastoral-statistics classification

Parish Hub must distinguish the seven sacraments from pastoral rites and statistical milestones.

The seven sacraments are Baptism, Confirmation, Eucharist, Penance and Reconciliation, Anointing of the Sick, Holy Orders and Matrimony.

For parish-level statistics, the following event categories are useful:

| Reporting category | Classification and guidance |
|---|---|
| Baptism | Sacrament of Baptism |
| First Communion | First reception of the Eucharist; a milestone within Eucharistic life, not an eighth sacrament |
| Confirmation | Sacrament of Confirmation |
| Matrimony | Sacrament of Matrimony / marriage celebration |
| Ordination | Celebration of Holy Orders; record the degree: diaconate, presbyterate (priesthood) or episcopate (bishop) |
| Reconciliation | Sacrament of Penance and Reconciliation, where records are maintained and reporting is pastorally appropriate |
| Anointing of the Sick | Sacrament of Anointing of the Sick, where records are maintained and reporting is pastorally appropriate |

Ordination records should identify the ordained person, date, ordaining bishop, place/diocese and degree of Holy Orders. If the application reports specifically on priests ordained, filter the degree to presbyterate rather than combining it with deacon or bishop ordinations.

**Funerals are not a sacrament.** They must be reported separately under **Funeral and Pastoral Rites**. Funeral statistics may include the funeral rite date, parish/outstation, and relevant pastoral record details, subject to the application's privacy and access rules.

This classification is intended for future sacramental and pastoral analytics. Phase 1 does not yet implement sacramental or funeral aggregations.

## 9. Phase 1 exclusions and known limitations

The following are not implemented by this phase:

- Financial intelligence, expected contributions, outstanding balances or financial comparisons.
- Historical membership snapshots or membership retention cohorts.
- Sacramental and funeral analytics.
- Leadership tenure, vacancies or succession alerts.
- Meeting attendance, resolution and action analytics.
- Document submission compliance and expiry monitoring.
- Communication delivery and recipient-reach analytics.
- PDF/Excel export generation.
- Executive insight rules, alerts or recommendations.
- Cross-diocese comparison for users who are not authorised to access those dioceses.

These are roadmap capabilities, not currently available Phase 1 features.

## 10. Next phases

Recommended implementation order after the foundation:

1. Institutional comparison views across authorised dioceses, deaneries, parishes and outstations (implemented in Phase 2; see `INSTITUTIONAL-INTELLIGENCE-PHASE-2.md`).
2. Financial intelligence, including a distinct expected-contribution/obligation model and reconciliation against actual receipts.
3. Membership history and growth/retention analytics.
4. Sacramental and funeral/pastoral statistics using the classification above.
5. Leadership and governance indicators.
6. Document compliance and submission tracking.
7. Communications reach and provider-confirmed delivery analytics.
8. PDF/Excel reporting and deterministic executive insight rules.

Each phase should define its source models, metric definitions, time semantics, permissions, data-quality behaviour, query strategy and tests before its dashboard is implemented.

## 11. Reference

- Holy See, *Catechism of the Catholic Church*, Part Two, Section Two: the seven sacraments: <https://www.vatican.va/content/catechism/en/part_two/section_two.index.html>.
- Holy See, *Catechism of the Catholic Church*, Holy Orders and its three degrees: <https://www.vatican.va/content/catechism/en/part_two/section_two/chapter_three/article_6/iii_the_three_degrees_of_the_sacrament_of_holy_orders.html>.
- Holy See, *Catechism of the Catholic Church*, Christian funeral rites: <https://www.vatican.va/content/catechism/en/part_two/section_two/chapter_four/article_2/ii_the_celebration_of_funerals.html>.
