# Institutional Intelligence — Phase 2: Performance Comparisons

**Status:** Implemented in the Phase 2 application layer; integration verification remains required.  
**Django application:** `institutional_intelligence`  
**Dashboard route:** `/intelligence/`

## 1. Objective

Phase 2 adds a peer-comparison view to the Phase 1 institutional overview. It compares membership indicators at the most useful organisational level for the current filter context. It reads existing `core` and `people` records and does not introduce a second membership store or new database tables.

## 2. Comparison level selection

The comparison level follows the selected hierarchy. With no parent filter, the service selects the highest useful peer level represented in the user's accessible parish scope: multiple dioceses first, then multiple deaneries, then parishes.

| Current filter context | Comparison level | Peer organisations |
|---|---|---|
| Diocese selected, no deanery or parish selected | Deanery | Active deaneries represented by accessible parishes in the selected diocese |
| Deanery selected | Parish | Accessible parishes in the selected deanery |
| Parish selected | Outstation | Active outstations in the selected parish |
| No parent organisation selected | Highest useful level available: Diocese if multiple accessible dioceses exist; otherwise Deanery if multiple accessible deaneries exist; otherwise Parish | Accessible organisations at that level |

When a parish is selected, selecting one outstation narrows the overview membership snapshot but does not remove the other outstations from that parish's comparison list. This preserves a useful peer comparison while the overview itself is focused on one station.

All peer querysets are constrained by the accessible parish scope established by Phase 1. The browser does not supply an independent list of organisations to aggregate.

## 3. Indicators

Each peer row reports:

- **Registered:** current congregant records associated with the organisation.
- **Active:** current congregant records whose status is `active`.
- **Active percentage:** active records divided by registered records; zero when no records exist.
- **New registrations:** records created within the selected inclusive date range.
- **Gender coverage:** percentage of registered records with an explicit `M` or `F` value.

The comparison is descriptive. It is not a league table, quality score or judgement of pastoral effectiveness. The dashboard orders rows by registered membership, descending, then organisation name.

## 4. Time semantics and limitations

Registered and active values describe current records. The date range applies to new registrations only. The application does not yet maintain dated status transitions or historical period-end snapshots, so it cannot calculate a true net membership growth rate, retention, churn or historical active-member change. New registrations are a growth-activity indicator, not a net-growth figure.

Gender coverage reflects the current source model's explicit `M` and `F` values. Missing or unspecified values are not inferred. Percentages should be interpreted carefully where membership totals are small or records are incomplete.

Each comparison list is capped at 100 organisations. If 100 rows are returned, the interface explains that the list may be truncated. A later scale-up should add pagination or a dedicated export rather than loading an unbounded result set.

## 5. Implementation map

| Path | Responsibility |
|---|---|
| `institutional_intelligence/services/comparisons.py` | Peer-level selection and database-side membership aggregation |
| `institutional_intelligence/services/overview.py` | Passes the already validated organisational scope and reporting dates to the comparison service |
| `templates/institutional_intelligence/dashboard.html` | Displays the comparison table and interpretation caveats |
| `institutional_intelligence/tests/test_overview.py` | Covers deanery-to-parish comparisons and parish-to-outstation peer retention |

The comparison service is intentionally read-only. Source records continue to be created and maintained in the `people` and `core` applications.

## 6. Verification

Run the following from the project root in the configured application environment:

```bash
python manage.py check
python manage.py test institutional_intelligence
```

The added tests verify multi-diocese comparisons, deanery-to-parish comparisons, parish-to-outstation peer retention, and isolation from unrelated parishes. Existing Phase 1 tests continue to cover access denial and unrelated-parish isolation.

The code has been syntax-compiled in the current build workspace. Django is not installed in that workspace, so the Django test module and application checks have not been executed here. Run them in the project's configured virtual environment and validate the queries against the deployment PostgreSQL/RLS configuration before release.

## 7. Next milestone

The next recommended milestone is membership history and growth analytics. That work should first define dated membership events or status history so historical totals, net growth, retention and movement can be calculated accurately. Do not infer historical states from the current `Congregant.status` field.
